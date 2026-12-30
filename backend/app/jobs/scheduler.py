import json
import logging
import os
from datetime import date, datetime

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.database import SessionLocal
from app.models.scheduler_config import SchedulerConfig
from app.services.sync_bridge_service import run_rebuild_task, run_sync_task
from app.models.sync_log import SyncTaskLog

logger = logging.getLogger(__name__)


def create_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    return scheduler


scheduler_holder: BackgroundScheduler | None = None


def get_scheduler() -> BackgroundScheduler | None:
    """Return the scheduler owned by this process (single source of truth)."""
    return scheduler_holder


def set_scheduler(scheduler: BackgroundScheduler | None) -> None:
    global scheduler_holder
    scheduler_holder = scheduler


def load_scheduler_jobs(scheduler: BackgroundScheduler) -> None:
    db = SessionLocal()
    try:
        configs = db.query(SchedulerConfig).order_by(SchedulerConfig.id).all()
        for config in configs:
            try:
                _add_job(scheduler, config)
            except Exception:
                # One bad persisted cron must not prevent the API (and all other jobs) from starting.
                logger.exception("skip invalid scheduler config id=%s name=%s", config.id, config.name)
    finally:
        db.close()
    register_sector_fund_jobs(scheduler)


def register_sector_fund_jobs(scheduler: BackgroundScheduler) -> None:
    """板块资金流：腾讯接口一次给「当天 09:30→当前」完整分钟序列，所以只需关键时点抓。

    - 11:31 抓一次 → 覆盖 09:30–11:30，供午盘视频用
    - 15:01 抓一次 → 覆盖全天，供收盘视频用（失败会自动重试）
    - 想回到高频轮询：设 QUANTOP_SECTOR_FUND_POLL=true（可选再配 _INTERVAL_SECONDS）
    """
    poll_mode = os.getenv("QUANTOP_SECTOR_FUND_POLL", "false").strip().lower() in {"1", "true", "yes", "on"}
    if poll_mode:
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
    else:
        # 关键时点：午盘 + 收盘（失败会重试）
        for job_id, hour, minute in (("sector_fund_am", 11, 31), ("sector_fund_close", 15, 1)):
            scheduler.add_job(
                _collect_sector_fund_forced,
                CronTrigger(day_of_week="mon-fri", hour=hour, minute=minute, timezone="Asia/Shanghai"),
                id=job_id,
                replace_existing=True,
                coalesce=True,
                max_instances=1,
                misfire_grace_time=900,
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
    for job_id, hour, minute, session in (
        ("sector_fund_card_am", 11, 36, "am"),
        ("sector_fund_card_pm", 15, 8, "pm"),
    ):
        scheduler.add_job(
            _render_sector_fund_cards,
            CronTrigger(day_of_week="mon-fri", hour=hour, minute=minute, timezone="Asia/Shanghai"),
            args=[session],
            id=job_id,
            replace_existing=True,
            coalesce=True,
            max_instances=1,
            misfire_grace_time=900,
        )
    for job_id, hour, minute, session in (
        ("sector_fund_push_am", 11, 41, "am"),
        ("sector_fund_push_pm", 15, 13, "pm"),
    ):
        scheduler.add_job(
            _push_sector_fund_video,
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


def _collect_sector_fund_forced(attempts: int = 3, wait_seconds: int = 45) -> None:
    """关键时点采集：接口一次返回当天全部分钟序列，失败重试几次。"""
    import time as _time

    from app.services.sector_fund_flow_service import collect_intraday

    logger = logging.getLogger(__name__)
    for index in range(1, attempts + 1):
        try:
            result = collect_intraday(force=True)
            logger.info("sector fund collect (try %s/%s): %s", index, attempts, result)
            if result.get("status") == "collected":
                return
        except Exception:
            logger.exception("sector fund collect crashed (try %s/%s)", index, attempts)
        if index < attempts:
            _time.sleep(wait_seconds)


def _push_sector_fund_video(session: str) -> None:
    """11:41 / 15:13 把成片 + 封面图 + 文案一起推到微信。"""
    import subprocess
    import sys
    from pathlib import Path

    logger = logging.getLogger(__name__)
    if os.getenv("QUANTOP_SECTOR_FUND_PUSH", "false").strip().lower() not in {"1", "true", "yes", "on"}:
        return
    theme = os.getenv("QUANTOP_SECTOR_FUND_PUSH_THEME", "light").strip() or "light"
    script = Path(__file__).resolve().parents[3] / "scripts" / "push_sector_fund_video.py"
    try:
        result = subprocess.run(
            [sys.executable, str(script), "--session", session, "--theme", theme],
            capture_output=True, text=True, timeout=600,
        )
        if result.returncode != 0:
            logger.error("sector fund push failed: %s", (result.stderr or "")[-800:])
        else:
            logger.info("sector fund push ok: %s", (result.stdout or "").strip().splitlines()[:2])
    except Exception:
        logger.exception("sector fund push job failed")


def _render_sector_fund_cards(session: str) -> None:
    """11:36 / 15:08 生成「主力资金流向」竖版图文卡 + 文案，并推给自己（openclaw message send）。"""
    import subprocess
    import sys
    from pathlib import Path

    logger = logging.getLogger(__name__)
    script = Path(__file__).resolve().parents[3] / "scripts" / "sector_fund_card.py"
    cmd = [sys.executable, str(script), "--session", session]
    if os.getenv("QUANTOP_CARD_PUSH", "false").strip().lower() in {"1", "true", "yes", "on"}:
        cmd.append("--push")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if result.returncode != 0:
            logger.error("sector fund card failed: %s", (result.stderr or "")[-800:])
        else:
            logger.info("sector fund card ok: %s", (result.stdout or "").strip().splitlines()[:1])
    except Exception:
        logger.exception("sector fund card job failed")


def _render_sector_fund_videos(session: str) -> None:
    """11:30 / 15:00 后为每个主题生成一支板块资金视频。"""
    from app.services.job_service import create_job
    from app.services.sector_fund_flow_service import local_now
    from app.models.sector_fund import SectorFundMinute

    logger = logging.getLogger(__name__)
    themes = [item.strip() for item in os.getenv("QUANTOP_SECTOR_FUND_THEMES", "light").split(",") if item.strip()]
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
