import logging

from apscheduler.schedulers.background import BackgroundScheduler

from app.services.sector_fund_flow_service import collect_closing_rank_snapshots, collect_intraday_snapshots
from app.services.sector_fund_flow_service import backfill_latest

logger = logging.getLogger(__name__)


def create_sector_fund_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(
        _startup_backfill,
        "date",
        id="sector_fund_startup_backfill",
        replace_existing=True,
        misfire_grace_time=60,
    )
    scheduler.add_job(
        _collect_intraday,
        "cron",
        day_of_week="mon-fri",
        minute="*/5",
        id="sector_fund_intraday",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=90,
    )
    scheduler.add_job(
        _collect_closing_ranks,
        "cron",
        day_of_week="mon-fri",
        hour=15,
        minute=5,
        id="sector_fund_closing_ranks",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    return scheduler


def _collect_intraday() -> None:
    try:
        collect_intraday_snapshots()
    except Exception:
        logger.exception("sector fund intraday collection failed")


def _collect_closing_ranks() -> None:
    try:
        collect_closing_rank_snapshots()
    except Exception:
        logger.exception("sector fund closing rank collection failed")
def _startup_backfill() -> None:
    try:
        result = backfill_latest()
        logger.info("sector fund startup backfill: %s", result.get("status"))
    except Exception:
        logger.exception("sector fund startup backfill failed")

    try:
        collect_intraday_snapshots()
    except Exception:
        logger.exception("sector fund intraday collection failed")
