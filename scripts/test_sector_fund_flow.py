from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.database import Base  # noqa: E402
from app.data_sources.tencent_board_fund_client import (  # noqa: E402
    SHANGHAI_TZ,
    TencentBoardFundClient,
    current_session_minute,
)
from app.models.sector_fund import SectorFundBoard, SectorFundMinute  # noqa: E402
from app.services import sector_fund_flow_service as service  # noqa: E402


class TencentBoardFundClientTest(unittest.TestCase):
    def test_parse_quotes_from_qt_line(self) -> None:
        line = (
            'v_pt01801780="2~银行~01801780~4403.48~4433.35~4417.24~50022600.0000' + "~0" * 24 + '~~20261214150006~-29.87~-0.67~4430.11~4365.84";'
        )
        boards = TencentBoardFundClient._parse_quotes(line, "industry")
        self.assertEqual(len(boards), 1)
        self.assertEqual(boards[0]["board_code"], "01801780")
        self.assertEqual(boards[0]["board_name"], "银行")
        self.assertEqual(boards[0]["board_type"], "industry")
        self.assertEqual(boards[0]["pre_close"], Decimal("4433.35"))

    def test_get_board_series_parses_minutes(self) -> None:
        client = TencentBoardFundClient()
        client._fetch_fund = lambda _code: {  # type: ignore[assignment]
            "todayFundTrend": {
                "minList": [
                    {
                        "time": "202612140930",
                        "Price": "2988.94",
                        "MainNetInflow": "1035942850",
                        "SuperNetInflow": "1196534960",
                        "BigNetInflow": "-160592110",
                        "NormalNetInflow": "-634382252",
                        "SmallNetInflow": "-401560598",
                        "MainInflow": "14723978562",
                        "MainOutflow": "13688035712",
                    },
                    {
                        "time": "202612140931",
                        "Price": "2991.14",
                        "MainNetInflow": "1425176427",
                        "SuperNetInflow": "1617277796",
                        "BigNetInflow": "-192105823",
                        "NormalNetInflow": "-902857944",
                        "SmallNetInflow": "-522314028",
                        "MainInflow": "20524497384",
                        "MainOutflow": "19099325412",
                    },
                ]
            }
        }

        payload = client.get_board_series("01801780")
        self.assertIsNotNone(payload)
        assert payload is not None
        self.assertEqual(payload["board_code"], "01801780")
        self.assertEqual(payload["trade_date"], date(2026, 12, 14))
        self.assertEqual(len(payload["points"]), 2)
        self.assertEqual(payload["points"][0]["minute"], time(9, 30))
        self.assertEqual(payload["points"][0]["main_net"], Decimal("1035942850"))
        self.assertEqual(payload["points"][1]["super_net"], Decimal("1617277796"))


class SessionTimeTest(unittest.TestCase):
    def test_boundaries(self) -> None:
        monday = date(2026, 12, 14)
        at = lambda value: datetime.combine(  # noqa: E731
            monday, datetime.strptime(value, "%H:%M").time(), SHANGHAI_TZ
        )
        self.assertIsNotNone(current_session_minute(at("09:30")))
        self.assertIsNotNone(current_session_minute(at("11:30")))
        self.assertIsNone(current_session_minute(at("11:35")))
        self.assertIsNotNone(current_session_minute(at("13:00")))
        self.assertIsNotNone(current_session_minute(at("15:00")))
        self.assertIsNone(current_session_minute(at("15:05")))
        saturday = datetime(2026, 12, 12, 10, 0, tzinfo=SHANGHAI_TZ)
        self.assertIsNone(current_session_minute(saturday))


class FakeClient:
    """最小的腾讯客户端替身：两个板块、每个板块 3 个分钟点。"""

    source = "tencent"

    def scan_boards(self) -> list[dict]:
        return [
            {"board_code": "01801780", "board_name": "银行", "board_type": "industry"},
            {"board_code": "02003596", "board_name": "融资融券", "board_type": "concept"},
        ]

    def get_quotes(self, codes: list[str]) -> dict[str, dict]:
        return {
            "01801780": {"board_name": "银行", "pre_close": Decimal("4400"), "price": Decimal("4433"), "pct_change": Decimal("0.75")},
            "02003596": {"board_name": "融资融券", "pre_close": Decimal("2900"), "price": Decimal("2986"), "pct_change": Decimal("2.97")},
        }

    def get_boards_series(self, codes: list[str]) -> dict[str, dict]:
        trade_date = date(2026, 12, 14)
        minutes = [time(9, 30), time(9, 31), time(9, 32)]
        result: dict[str, dict] = {}
        for code, base in (("01801780", 100), ("02003596", -50)):
            result[code] = {
                "board_code": code,
                "trade_date": trade_date,
                "points": [
                    {
                        "minute": minute,
                        "price": Decimal("4400") + index,
                        "main_net": Decimal(str(base + index * 10)),
                        "super_net": Decimal(str(base)),
                        "big_net": Decimal(str(index)),
                        "normal_net": Decimal("0"),
                        "small_net": Decimal("0"),
                        "main_in": Decimal("1000"),
                        "main_out": Decimal("900"),
                    }
                    for index, minute in enumerate(minutes)
                ],
            }
        return result


class SectorFundServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self._session_local = service.SessionLocal if hasattr(service, "SessionLocal") else None

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_rank_and_video_payload(self) -> None:
        trade_date = date(2026, 12, 14)
        rows = [
            ("01801780", "银行", "industry", time(9, 30), Decimal("100")),
            ("01801780", "银行", "industry", time(11, 30), Decimal("160")),
            ("01801780", "银行", "industry", time(15, 0), Decimal("200")),
            ("02003596", "融资融券", "concept", time(9, 30), Decimal("-50")),
            ("02003596", "融资融券", "concept", time(11, 30), Decimal("-70")),
            ("02003596", "融资融券", "concept", time(15, 0), Decimal("-90")),
        ]
        for code, name, board_type, minute, main_net in rows:
            self.db.add(
                SectorFundMinute(
                    board_code=code,
                    board_name=name,
                    board_type=board_type,
                    trade_date=trade_date,
                    minute=minute,
                    main_net=main_net,
                    pct_change=Decimal("1.5"),
                    price=Decimal("3000"),
                )
            )
        self.db.commit()

        rank = service.latest_rank(self.db, trade_date, None, None, 5)
        self.assertEqual(rank["minute"], "15:00")
        self.assertEqual(rank["inflow"][0]["board_name"], "银行")
        self.assertEqual(rank["outflow"][0]["board_name"], "融资融券")

        # 午盘：刻度固定全天 242 个槽位，但 11:30 之后的点为 None，动画从 09:30 开始
        morning = service.video_payload(self.db, trade_date, "am", 5)
        self.assertEqual(morning["minute"], "11:30")
        self.assertEqual(len(morning["slots"]), 242)
        self.assertEqual(morning["slots"][0], "09:30")
        self.assertEqual(morning["slots"][120], "11:30")
        self.assertEqual(morning["slots"][-1], "15:00")
        self.assertEqual(morning["animate_from"], "09:30")
        self.assertEqual(morning["inflow"][0]["points"][0], 100.0)
        self.assertEqual(morning["inflow"][0]["points"][120], 160.0)
        self.assertIsNone(morning["inflow"][0]["points"][121])
        self.assertIsNone(morning["inflow"][0]["points"][-1])
        self.assertEqual(sum(point is not None for point in morning["inflow"][0]["points"]), 2)
        self.assertEqual(morning["hot"], [])

        # 收盘：全天数据，动画从 09:30 开始画（20s）
        full = service.video_payload(self.db, trade_date, "pm", 5)
        self.assertEqual(full["minute"], "15:00")
        self.assertEqual(full["animate_from"], "09:30")
        self.assertEqual(full["outflow"][0]["points"][0], -50.0)
        self.assertEqual(full["outflow"][0]["points"][120], -70.0)
        self.assertEqual(full["outflow"][0]["points"][-1], -90.0)

        # board_type 必须贯穿视频数据，而不是只过滤排名表。
        industry = service.video_payload(self.db, trade_date, "pm", 5, board_type="industry")
        concept = service.video_payload(self.db, trade_date, "pm", 5, board_type="concept")
        self.assertEqual(industry["board_type"], "industry")
        self.assertEqual([item["board_code"] for item in industry["inflow"]], ["01801780"])
        self.assertEqual(industry["outflow"], [])
        self.assertEqual([item["board_code"] for item in concept["outflow"]], ["02003596"])
        self.assertEqual(concept["inflow"], [])

        filtered = service.intraday_series(self.db, trade_date, "industry", None, None, 5)
        self.assertEqual([item["board_code"] for item in filtered["series"]], ["01801780"])

        self.assertEqual(service.available_dates(self.db), [trade_date])

    def test_recent_date_options_cover_today_and_previous_week(self) -> None:
        today = date(2026, 12, 24)
        self.assertEqual(
            service.recent_date_options(today=today),
            [
                date(2026, 12, 24),
                date(2026, 12, 23),
                date(2026, 12, 22),
                date(2026, 12, 21),
                date(2026, 12, 20),
                date(2026, 12, 19),
                date(2026, 12, 18),
                date(2026, 12, 17),
            ],
        )
        with self.assertRaises(ValueError):
            service.recent_date_options(days_back=-1, today=today)


if __name__ == "__main__":
    unittest.main()
