import json
import os
from datetime import date, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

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
    register_sector_fund_jobs(scheduler)


def register_sector_fund_jobs(scheduler: BackgroundScheduler) -> None:
    """板块资金流：交易时段每 90s 采集落库，11:30 / 15:00 后出视频。"""
    interval_seconds = 90
    try:
        interval_seconds = max(1, min(3600, int(os.getenv("QUANTOP_SECTOR_FUND_INTERVAL_SECONDS", "90"))))
    except ValueError:
        interval_seconds = 90
    if interval_seconds % 60 == 0:
        trigger: object = CronTrigger(
            day_of_week="mon-fri",
            hour="9-11,13-15",
            minute=f"*/{interval_seconds // 60}",
            timezone="Asia/Shanghai",
        )
    else:
        # 非整分钟（如 90s）只能用 IntervalTrigger，交易时段由 is_collection_time 过滤
        trigger = IntervalTrigger(seconds=interval_seconds, timezone="Asia/Shanghai")
    scheduler.add_job(
        _collect_sector_fund,
        trigger,
        id="sector_fund_intraday",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=max(2, min(180, max(4, interval_seconds - 1))),
    )
    scheduler.add_job(
        _collect_sector_fund,
        CronTrigger(day_of_week="mon-fri", hour=15, minute=1, timezone="Asia/Shanghai"),
        id="sector_fund_close",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=600,
    )
    for job_id, hour, minute, session in (
        ("sector_fund_hot_am", 11, 31, "am"),
        ("sector_fund_hot_pm", 15, 2, "pm"),
    ):
        scheduler.add_job(
            _collect_sector_fund_hot,
            CronTrigger(day_of_week="mon-fri", hour=hour, minute=minute, timezone="Asia/Shanghai"),
            args=[session],
            id=job_id,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=600,
        )
    for job_id, hour, minute, session in (
        ("sector_fund_video_am", 11, 33, "am"),
        ("sector_fund_video_pm", 15, 4, "pm"),
    ):
        scheduler.add_job(
            _render_sector_fund_videos,
            CronTrigger(day_of_week="mon-fri", hour=hour, minute=minute, timezone="Asia/Shanghai"),
            args=[session],
            id=job_id,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=900,
        )
    scheduler.add_job(
        _purge_sector_fund,
        CronTrigger(day_of_week="mon-fri", hour=15, minute=40, timezone="Asia/Shanghai"),
        id="sector_fund_purge",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=1800,
    )


def _collect_sector_fund() -> None:
    from app.services.sector_fund_flow_service import collect_intraday

    logger = logging.getLogger(__name__)
    try:
        result = collect_intraday()
        if result.get("status") != "skipped":
            logger.info("sector fund collect: %s", result)
    except Exception:
        logger.exception("sector fund collect crashed")


def _collect_sector_fund_hot(session: str) -> None:
    """11:31 / 15:02 抓当日人气板块前五（东财个股人气榜聚合）。"""
    from app.services.sector_fund_flow_service import collect_hot_boards

    logger = logging.getLogger(__name__)
    try:
        logger.info("sector fund hot boards: %s", collect_hot_boards(session))
    except Exception:
        logger.exception("sector fund hot board collection crashed")


def _render_sector_fund_videos(session: str) -> None:
    """11:30 / 15:00 后为每个主题生成一支板块资金视频。"""
    from app.services.job_service import create_job
    from app.services.sector_fund_flow_service import local_now
    from app.models.sector_fund import SectorFundMinute

    logger = logging.getLogger(__name__)
    themes = [item.strip() for item in os.getenv("QUANTOP_SECTOR_FUND_THEMES", "dark,light").split(",") if item.strip()]
    top = int(os.getenv("QUANTOP_SECTOR_FUND_TOP", "10"))
    # 午盘 10 秒、收盘 20 秒
    default_seconds = "10" if session == "am" else "20"
    seconds = int(os.getenv(f"QUANTOP_SECTOR_FUND_VIDEO_SECONDS_{session.upper()}", default_seconds))
    trade_date = local_now().date()

    db = SessionLocal()
    try:
        if db.query(SectorFundMinute).filter(SectorFundMinute.trade_date == trade_date).first() is None:
            logger.warning("sector fund video skipped: no minute data for %s", trade_date)
            return
        for theme in themes:
            job = create_job(
                db,
                "render_video",
                {
                    "kind": "sectorfund",
                    "trade_date": trade_date.isoformat(),
                    "session": session,
                    "theme": theme,
                    "top": top,
                    "video_seconds": seconds,
                    "quality": "1080",
                },
            )
            logger.info("sector fund video job created: job=%s theme=%s session=%s", job.id, theme, session)
    except Exception:
        logger.exception("sector fund video job creation failed")
    finally:
        db.close()


def _purge_sector_fund() -> None:
    from app.services.sector_fund_flow_service import purge_inactive_boards, purge_old_data

    logger = logging.getLogger(__name__)
    try:
        logger.info("sector fund purge: %s | %s", purge_old_data(), purge_inactive_boards())
    except Exception:
        logger.exception("sector fund purge failed")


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
