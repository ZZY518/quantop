from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
import sys
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import Base  # noqa: E402
from app.data_sources.eastmoney_sector_fund_client import EastmoneySectorFundClient  # noqa: E402
from app.models.sector_fund import SectorFundFlowBatch, SectorFundFlowItem  # noqa: E402
from app.services.sector_fund_flow_service import intraday_series, is_collection_time, latest_rank  # noqa: E402


class EastmoneySectorFundClientTest(unittest.TestCase):
    def test_maps_today_fields(self) -> None:
        client = EastmoneySectorFundClient()
        client._request = lambda _params: {
            "data": {
                "diff": [
                    {
                        "f12": "BK1001",
                        "f14": "测试行业",
                        "f3": 2.5,
                        "f62": 123456789,
                        "f184": 8.4,
                        "f204": "代表股票",
                        "f205": "600001",
                        "f124": 1783656000,
                    }
                ]
            }
        }

        rows, source_time = client.get_rank("industry", "today")

        self.assertEqual(rows[0]["sector_code"], "BK1001")
        self.assertEqual(rows[0]["sector_name"], "测试行业")
        self.assertEqual(rows[0]["main_net_inflow"], Decimal("123456789"))
        self.assertEqual(rows[0]["top_stock_code"], "600001")
        self.assertIsNotNone(source_time.tzinfo)


class SectorFundFlowServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_collection_session_boundaries(self) -> None:
        tz = timezone(timedelta(hours=8))
        monday = date(2026, 7, 13)
        at = lambda value: datetime.combine(monday, datetime.strptime(value, "%H:%M").time(), tz)
        self.assertTrue(is_collection_time(at("09:30")))
        self.assertTrue(is_collection_time(at("11:30")))
        self.assertFalse(is_collection_time(at("11:35")))
        self.assertTrue(is_collection_time(at("15:00")))

    def test_intraday_uses_final_snapshot_top_five(self) -> None:
        trade_date = date(2026, 7, 10)
        times = [datetime(2026, 7, 10, 9, 30), datetime(2026, 7, 10, 9, 35), datetime(2026, 7, 10, 9, 40)]
        for batch_index, captured_at in enumerate(times):
            batch = SectorFundFlowBatch(
                sector_type="industry",
                window="today",
                trade_date=trade_date,
                captured_at=captured_at,
                source="test",
                row_count=6,
            )
            self.db.add(batch)
            self.db.flush()
            for sector_index in range(6):
                self.db.add(
                    SectorFundFlowItem(
                        batch_id=batch.id,
                        rank=sector_index + 1,
                        sector_code=f"BK{sector_index}",
                        sector_name=f"板块{sector_index}",
                        pct_change=Decimal(str(sector_index)),
                        main_net_inflow=Decimal(str((sector_index + 1) * 100 + batch_index)),
                        main_net_ratio=Decimal("1"),
                    )
                )
        self.db.commit()

        result = intraday_series(self.db, "industry", trade_date)

        self.assertEqual(result["collected_slots"], 3)
        self.assertEqual([row["sector_code"] for row in result["series"]], ["BK5", "BK4", "BK3", "BK2", "BK1"])
        first_series = result["series"][0]
        self.assertEqual(first_series["points"][0]["main_net_inflow"], Decimal("600"))
        self.assertEqual(first_series["points"][2]["main_net_inflow"], Decimal("602"))
        self.assertIsNone(first_series["points"][3]["main_net_inflow"])

        rank = latest_rank(self.db, "industry", "today", trade_date, 3)
        self.assertEqual(rank["captured_at"], times[-1])
        self.assertEqual(len(rank["rows"]), 3)


if __name__ == "__main__":
    unittest.main()
