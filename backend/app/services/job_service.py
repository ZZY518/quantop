import json
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.domain import Job, JobEvent

SUPPORTED_JOB_TYPES = {
    "sync_assets",
    "sync_bars",
    "recompute_factors",
    "recompute_scores",
    "generate_signals",
    "run_backtest",
    "render_video",
}


def create_job(db: Session, job_type: str, payload: dict) -> Job:
    if job_type not in SUPPORTED_JOB_TYPES:
        raise ValueError(f"unsupported job type: {job_type}")
    job = Job(type=job_type, status="pending", payload_json=json.dumps(payload, ensure_ascii=False), created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db.add(job)
    db.commit()
    db.refresh(job)
    add_event(db, job.id, "info", "job created")
    return job


def cancel_job(db: Session, job_id: int) -> Job | None:
    job = db.get(Job, job_id)
    if job is None:
        return None
    if job.status in {"pending", "running"}:
        job.status = "canceled"
        job.finished_at = datetime.utcnow()
        job.updated_at = datetime.utcnow()
        add_event(db, job.id, "info", "job canceled", commit=False)
        db.commit()
        db.refresh(job)
    return job


def claim_next_job(db: Session, job_type: str | None = None) -> Job | None:
    stmt = select(Job).where(Job.status == "pending")
    if job_type:
        stmt = stmt.where(Job.type == job_type)
    job = db.scalars(stmt.order_by(Job.created_at).limit(1)).first()
    if job is None:
        return None
    job.status = "running"
    job.started_at = datetime.utcnow()
    job.updated_at = datetime.utcnow()
    job.attempts += 1
    add_event(db, job.id, "info", "job running", commit=False)
    db.commit()
    db.refresh(job)
    return job


def add_event(db: Session, job_id: int, level: str, message: str, commit: bool = True) -> None:
    db.add(JobEvent(job_id=job_id, level=level, message=message, created_at=datetime.utcnow()))
    if commit:
        db.commit()
