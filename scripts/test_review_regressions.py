"""Regression checks for the first review-fix batch (in-memory/temp DB only)."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.api.routes import clear_sync_logs  # noqa: E402
from app.api import routes  # noqa: E402
from app.core.database import Base  # noqa: E402
from app.jobs import scheduler as scheduler_module  # noqa: E402
from app.models.domain import Asset, Job  # noqa: E402
from app.models.sync_log import SyncTaskLog  # noqa: E402
from app.schemas.scheduler_config import SchedulerConfigCreate, SchedulerConfigUpdate  # noqa: E402
from app.services.sync_service import DailySyncResult, SyncService  # noqa: E402
from app.services import sector_fund_flow_service as sector_service  # noqa: E402
from app.services import price_watch_service as watch_service  # noqa: E402


class ClearLogsRegressionTest(unittest.TestCase):
    def test_clearing_sync_logs_keeps_every_video_job(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            now = datetime.utcnow()
            db.add_all(
                [
                    SyncTaskLog(task_name="old", source="test", status="success", start_time=now),
                    SyncTaskLog(task_name="running", source="test", status="running", start_time=now),
                ]
            )
            db.add_all(
                [
                    Job(type="render_video", status=status, payload_json="{}")
                    for status in ("pending", "running", "succeeded", "failed")
                ]
            )
            db.commit()

            result = clear_sync_logs(db)

            self.assertEqual(result["deleted_count"], 1)
            self.assertEqual(len(db.scalars(select(Job)).all()), 4)
            self.assertEqual(db.scalars(select(SyncTaskLog.task_name)).all(), ["running"])
        engine.dispose()


class VideoSyncCommitRegressionTest(unittest.TestCase):
    def test_sync_daily_for_video_commits_new_rows_for_a_fresh_session(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "commit.sqlite3"
            engine = create_engine(f"sqlite:///{path.as_posix()}")
            Base.metadata.create_all(engine)
            with Session(engine) as db:
                service = SyncService(db, client=object())  # type: ignore[arg-type]

                def fake_sync(self, symbols, end_date=None, progress_log=None):
                    self.db.add(Asset(symbol="TEST", name="测试", market="CN", exchange="SZ"))
                    self.db.flush()
                    return DailySyncResult(
                        total_rows=1,
                        changed_symbols=list(symbols),
                        changed_dates=[date(2026, 12, 30)],
                        revised_symbols=[],
                    )

                service._sync_daily_for_symbols = types.MethodType(fake_sync, service)  # type: ignore[method-assign]
                result = service.sync_daily_for_video("TEST", end_date=date(2026, 12, 30))
                self.assertEqual(result["rows"], 1)

            with Session(engine) as fresh:
                self.assertIsNotNone(fresh.get(Asset, "TEST"))
            engine.dispose()


class SchedulerRegressionTest(unittest.TestCase):
    def test_cron_is_validated_before_persistence_models_are_accepted(self) -> None:
        with self.assertRaises(ValidationError):
            SchedulerConfigCreate(name="bad", task_type="sync", cron="0 18 * *")
        with self.assertRaises(ValidationError):
            SchedulerConfigUpdate(cron="not a cron")
        good = SchedulerConfigCreate(name="good", task_type="sync", cron=" 0 18 * * 1-5 ")
        self.assertEqual(good.cron, "0 18 * * 1-5")

    def test_scheduler_getter_setter_share_one_live_handle(self) -> None:
        token = object()
        scheduler_module.set_scheduler(token)  # type: ignore[arg-type]
        try:
            self.assertIs(scheduler_module.get_scheduler(), token)
        finally:
            scheduler_module.set_scheduler(None)


class SectorFundManualRefreshTest(unittest.TestCase):
    def test_manual_refresh_also_collects_hot_boards_for_today(self) -> None:
        now = datetime(2026, 12, 30, 15, 30)
        with (
            patch.object(sector_service, "collect_intraday", return_value={"status": "collected", "trade_date": "2026-12-30", "inserted": 2}),
            patch.object(sector_service, "local_now", return_value=now),
            patch.object(sector_service, "collect_hot_boards", return_value={"status": "collected", "boards": [{"rank": i} for i in range(1, 6)]}) as hot,
        ):
            result = routes.post_sector_fund_collect(True)
        hot.assert_called_once_with("pm", now=now)
        self.assertEqual(result["hot_status"], "collected")
        self.assertEqual(result["hot_count"], 5)

    def test_manual_refresh_never_writes_live_hot_boards_to_an_old_trade_date(self) -> None:
        now = datetime(2026, 12, 30, 15, 30)
        with (
            patch.object(sector_service, "collect_intraday", return_value={"status": "collected", "trade_date": "2026-12-29"}),
            patch.object(sector_service, "local_now", return_value=now),
            patch.object(sector_service, "collect_hot_boards") as hot,
        ):
            result = routes.post_sector_fund_collect(True)
        hot.assert_not_called()
        self.assertEqual(result["hot_status"], "skipped")
        self.assertEqual(result["hot_count"], 0)


class PriceWatchlistRegressionTest(unittest.TestCase):
    class FakeQuotes:
        def get_quotes(self, symbols):
            stamp = "2026-12-31 10:00:00"
            return {
                "000001.SZ": {"price": 105.0, "low": 102.0, "high": 106.0, "stamp": stamp, "pct_chg": 1.0},
                "000002.SZ": {"price": 102.0, "low": 99.0, "high": 105.0, "stamp": stamp, "pct_chg": 2.0},
                "000003.SZ": {"price": 85.0, "low": 84.0, "high": 88.0, "stamp": stamp, "pct_chg": -5.0},
                "000004.SZ": {"price": 98.0, "low": 97.0, "high": 99.0, "stamp": stamp, "pct_chg": -1.0},
                "000006.SZ": {"price": 100.0, "low": 99.0, "high": 101.0, "stamp": "2026-12-30 15:00:00", "pct_chg": 0.0},
            }

    def test_states_only_trigger_after_signal_date_and_respect_price_range(self) -> None:
        candidates = [
            {"symbol": f"00000{i}.SZ", "name": f"样本{i}", "trade_date": "2026-12-30", "ma5": 100.0, "ma20": 90.0}
            for i in range(1, 7)
        ]
        with patch.object(watch_service, "list_hot_trend_candidates", return_value=candidates):
            result = watch_service.build_price_watchlist(object(), quote_client=self.FakeQuotes())

        statuses = {item["symbol"]: item["status"] for item in result["items"]}
        self.assertEqual(
            statuses,
            {
                "000001.SZ": "waiting",
                "000002.SZ": "triggered",
                "000003.SZ": "invalidated",
                "000004.SZ": "below_watch",
                "000005.SZ": "no_quote",
                "000006.SZ": "pending",
            },
        )
        self.assertEqual(
            result["counts"],
            {"pending": 1, "stale_signal": 0, "waiting": 1, "triggered": 1, "invalidated": 1, "below_watch": 1, "no_quote": 1},
        )
        by_symbol = {item["symbol"]: item for item in result["items"]}
        self.assertAlmostEqual(by_symbol["000002.SZ"]["distance_pct"], 2.0)
        self.assertEqual(by_symbol["000002.SZ"]["trigger_price"], 100.0)
        self.assertEqual(by_symbol["000003.SZ"]["invalidate_price"], 90.0)
        self.assertEqual(result["signal_date"], "2026-12-30")
        self.assertEqual(result["candidate_count"], 6)

    def test_old_signal_pool_is_not_used_to_judge_a_later_session(self) -> None:
        candidate = {"symbol": "000002.SZ", "name": "样本2", "trade_date": "2026-12-29", "ma5": 100.0, "ma20": 90.0}
        with patch.object(watch_service, "list_hot_trend_candidates", return_value=[candidate]):
            result = watch_service.build_price_watchlist(object(), quote_client=self.FakeQuotes())
        self.assertEqual(result["items"][0]["status"], "stale_signal")
        self.assertEqual(result["counts"]["stale_signal"], 1)


if __name__ == "__main__":
    unittest.main()
