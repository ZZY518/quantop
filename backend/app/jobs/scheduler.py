import json
from datetime import date, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.database import SessionLocal
from app.models.scheduler_config import SchedulerConfig
from app.services.sync_bridge_service import run_rebuild_task, run_sync_task
from app.models.sync_log import SyncTaskLog


def create_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    return scheduler


scheduler_holder: BackgroundScheduler | None = None


def load_scheduler_jobs(scheduler: BackgroundScheduler) -> None:
    db = SessionLocal()
    try:
        configs = db.query(SchedulerConfig).order_by(SchedulerConfig.id).all()
        for config in configs:
            _add_job(scheduler, config)
    finally:
        db.close()


def reload_scheduler_jobs(scheduler: BackgroundScheduler) -> None:
    if scheduler is None:
        return
    for job in scheduler.get_jobs():
        if job.id.startswith("scheduled_"):
            job.remove()
    load_scheduler_jobs(scheduler)


def _add_job(scheduler: BackgroundScheduler, config: SchedulerConfig) -> None:
    job_id = f"scheduled_{config.id}"
    trigger = CronTrigger.from_crontab(config.cron, timezone="Asia/Shanghai")
    scheduler.add_job(
        _run_task,
        trigger,
        args=[config.id, config.task_type, config.payload_json],
        id=job_id,
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    if not config.enabled:
        scheduler.pause_job(job_id)


def _run_task(config_id: int, task_type: str, payload_json: str, force: bool = False) -> None:
    db = SessionLocal()
    try:
        config = db.get(SchedulerConfig, config_id)
        if config is None or (not config.enabled and not force):
            return
        log = SyncTaskLog(
            task_name=task_type,
            source="scheduler",
            biz_date=date.today(),
            status="running",
            start_time=datetime.utcnow(),
            progress_total=1,
            progress_done=0,
            progress_message=f"queued by scheduler ({config.name})",
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        config.last_run_at = datetime.utcnow()
        db.commit()

        payload = json.loads(payload_json) if isinstance(payload_json, str) else (payload_json or {})
        if task_type == "sync":
            run_sync_task(db, log.id, int(payload.get("limit") or 100))
        elif task_type == "rebuild_factors":
            run_rebuild_task(db, log.id)
        elif task_type == "inst_video":
            from app.services.institution_video_service import run_institution_video_task

            run_institution_video_task(db, log.id, payload)
        elif task_type == "new_high_video":
            from app.services.new_high_video_service import run_new_high_video_task

            run_new_high_video_task(db, log.id, payload)
        else:
            log.status = "failed"
            log.progress_message = f"unsupported task type: {task_type}"
            db.commit()
    finally:
        db.close()
