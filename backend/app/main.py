import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.sync_log import SyncTaskLog
from app.models.v1 import Job
from app.jobs.sector_fund_scheduler import create_sector_fund_scheduler

logger = logging.getLogger(__name__)

settings = get_settings()
sector_fund_scheduler = None

app = FastAPI(title="quantop API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix=settings.api_prefix)


@app.on_event("startup")
def on_startup() -> None:
    mark_interrupted_tasks()
    start_sector_fund_scheduler()


@app.on_event("shutdown")
def on_shutdown() -> None:
    global sector_fund_scheduler
    if sector_fund_scheduler is not None:
        sector_fund_scheduler.shutdown(wait=False)
        sector_fund_scheduler = None


def start_sector_fund_scheduler() -> None:
    global sector_fund_scheduler
    if not settings.sector_fund_scheduler_enabled or sector_fund_scheduler is not None:
        return
    sector_fund_scheduler = create_sector_fund_scheduler()
    sector_fund_scheduler.start()


def mark_interrupted_tasks() -> None:
    db = SessionLocal()
    try:
        sync_logs = db.query(SyncTaskLog).filter(SyncTaskLog.status == "running").all()
        for row in sync_logs:
            row.status = "failed"
            row.end_time = row.end_time or row.start_time
            row.error_message = row.error_message or "backend restarted before task completed"
            row.progress_message = row.progress_message or "interrupted"

        jobs = db.query(Job).filter(Job.status == "running").all()
        for row in jobs:
            row.status = "failed"
            row.error_message = row.error_message or "backend restarted before job completed"

        if sync_logs or jobs:
            try:
                db.commit()
            except Exception:
                db.rollback()
                logger.warning("could not mark interrupted tasks because the database is busy")
    finally:
        db.close()
