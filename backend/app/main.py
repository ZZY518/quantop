import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logger import setup_logging
from app.models.sync_log import SyncTaskLog
from app.models.domain import Job
from app.jobs.scheduler import create_scheduler, get_scheduler, load_scheduler_jobs, set_scheduler

setup_logging()
logger = logging.getLogger(__name__)

settings = get_settings()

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
    seed_daily_reviews()
    if settings.scheduler_enabled:
        start_scheduler()


@app.on_event("shutdown")
def on_shutdown() -> None:
    scheduler = get_scheduler()
    if scheduler is not None:
        scheduler.shutdown(wait=False)
        set_scheduler(None)


def start_scheduler() -> None:
    if get_scheduler() is not None:
        return
    scheduler = create_scheduler()
    load_scheduler_jobs(scheduler)
    scheduler.start()
    set_scheduler(scheduler)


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


def seed_daily_reviews() -> None:
    """代码仓库自带复盘数据；新环境数据库为空时自动恢复。"""
    from app.services.daily_review_service import seed_daily_reviews_if_empty

    db = SessionLocal()
    try:
        seeded = seed_daily_reviews_if_empty(db)
        if seeded:
            logger.info("restored daily reviews from seed: %s days", seeded)
    except Exception:
        db.rollback()
        logger.exception("could not restore daily reviews from seed")
    finally:
        db.close()
