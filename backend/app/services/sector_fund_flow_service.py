from __future__ import annotations

import logging
import os
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.data_sources.tencent_board_fund_client import (
    SHANGHAI_TZ,
    TencentBoardFundClient,
    current_session_minute,
)
from app.models.sector_fund import SectorFundBoard, SectorFundMinute

logger = logging.getLogger(__name__)

BOARD_TYPES = ("industry", "concept", "area")
BOARD_TYPE_LABELS = {"industry": "行业", "concept": "概念", "area": "地区"}

SESSION_CUTOFFS = {"am": time(11, 30), "pm": time(15, 0)}
BOARD_DICT_TTL_DAYS = 7


def keep_days() -> int:
    try:
        return max(1, int(os.getenv("QUANTOP_SECTOR_FUND_KEEP_DAYS", "30")))
    except ValueError:
        return 30


def collect_workers() -> int:
    """并发抓取线程数（保守默认 8，避免对腾讯造成压力；可用 env 调）。"""
    try:
        return max(1, min(32, int(os.getenv("QUANTOP_SECTOR_FUND_WORKERS", "8"))))
    except ValueError:
        return 8


def local_now(now: datetime | None = None) -> datetime:
    return (now or datetime.now(SHANGHAI_TZ)).astimezone(SHANGHAI_TZ)


def is_collection_time(now: datetime | None = None) -> bool:
    return current_session_minute(now) is not None


# --------------------------------------------------------------------- 采集


def ensure_board_dictionary(
    db: Session, client: TencentBoardFundClient, force: bool = False
) -> dict[str, SectorFundBoard]:
    """板块字典：为空或过期时全量扫描一次腾讯 pt 代码区段。"""
    boards = {board.board_code: board for board in db.scalars(select(SectorFundBoard)).all()}
    stale = True
    if boards:
        newest = max(board.updated_at for board in boards.values() if board.updated_at)
        stale = (datetime.utcnow() - newest) > timedelta(days=BOARD_DICT_TTL_DAYS)
    if boards and not force and not stale:
        return boards

    scanned = client.scan_boards()
    if not scanned:
        logger.warning("board dictionary scan returned nothing; keeping existing %s boards", len(boards))
        return boards

    created = 0
    for item in scanned:
        code = item["board_code"]
        board = boards.get(code)
        if board is None:
            board = SectorFundBoard(
                board_code=code,
                board_name=item["board_name"],
                board_type=item["board_type"],
                source=client.source,
                active=True,
            )
            db.add(board)
            boards[code] = board
            created += 1
        else:
            if item["board_name"] and board.board_name != item["board_name"]:
                board.board_name = item["board_name"]
            if item["board_type"] and board.board_type != item["board_type"]:
                board.board_type = item["board_type"]
            board.active = True
    db.commit()
    logger.info("board dictionary refreshed: %s boards (%s new)", len(scanned), created)
    return boards


def collect_intraday(
    now: datetime | None = None,
    force: bool = False,
    client: TencentBoardFundClient | None = None,
) -> dict:
    """抓取全部板块的当日分钟级资金流（接口自带分钟序列，落库去重）。"""
    local = local_now(now)
    slot = current_session_minute(local)
    if slot is None and not force:
        return {"status": "skipped", "reason": "outside trading session", "at": local.isoformat()}

    from app.core.database import SessionLocal

    client = client or TencentBoardFundClient(workers=collect_workers())
    db = SessionLocal()
    try:
        boards = ensure_board_dictionary(db, client)
        if not boards:
            return {"status": "failed", "reason": "empty board dictionary"}

        codes = [board.board_code for board in boards.values() if board.active]
        quotes = client.get_quotes(codes)
        pre_closes = {
            code: item["pre_close"] for code, item in quotes.items() if item.get("pre_close")
        }
        name_map = {
            code: item["board_name"] for code, item in quotes.items() if item.get("board_name")
        }

        series_map = client.get_boards_series(codes)
        if not series_map:
            return {"status": "failed", "reason": "no board series returned"}

        trade_date = max(item["trade_date"] for item in series_map.values())
        existing = {
            (row[0], row[1])
            for row in db.execute(
                select(SectorFundMinute.board_code, SectorFundMinute.minute).where(
                    SectorFundMinute.trade_date == trade_date
                )
            ).all()
        }

        rows: list[dict] = []
        for code, payload in series_map.items():
            board = boards.get(code)
            if board is None:
                continue
            pre_close = pre_closes.get(code)
            for point in payload["points"]:
                if slot is not None and point["minute"] > slot:
                    continue
                if (code, point["minute"]) in existing:
                    continue
                price = point.get("price")
                pct_change = None
                if price is not None and pre_close:
                    pct_change = (price / pre_close - 1) * 100
                rows.append(
                    {
                        "board_code": code,
                        "board_name": name_map.get(code) or board.board_name,
                        "board_type": board.board_type,
                        "trade_date": trade_date,
                        "minute": point["minute"],
                        "price": price,
                        "pct_change": pct_change,
                        "main_net": point.get("main_net"),
                        "super_net": point.get("super_net"),
                        "big_net": point.get("big_net"),
                        "normal_net": point.get("normal_net"),
                        "small_net": point.get("small_net"),
                        "main_in": point.get("main_in"),
                        "main_out": point.get("main_out"),
                        "created_at": datetime.utcnow(),
                    }
                )

        if rows:
            decimal_rows = [
                {key: (Decimal(str(value)) if isinstance(value, float) else value) for key, value in row.items()}
                for row in rows
            ]
            for start in range(0, len(decimal_rows), 2000):
                db.bulk_insert_mappings(SectorFundMinute, decimal_rows[start : start + 2000])
            db.commit()

        return {
            "status": "collected",
            "at": local.isoformat(),
            "trade_date": trade_date.isoformat(),
            "boards": len(series_map),
            "inserted": len(rows),
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.exception("sector fund intraday collection failed")
        return {"status": "failed", "reason": f"{type(exc).__name__}: {exc}"}
    finally:
        db.close()


def purge_old_data(db: Session | None = None, days: int | None = None) -> dict:
    """清理超过保留期的分钟数据。"""
    owned = db is None
    if db is None:
        from app.core.database import SessionLocal

        db = SessionLocal()
    try:
        cutoff = date.today() - timedelta(days=days if days is not None else keep_days())
        result = db.execute(delete(SectorFundMinute).where(SectorFundMinute.trade_date < cutoff))
        db.commit()
        return {"status": "purged", "before": cutoff.isoformat(), "deleted": result.rowcount or 0}
    finally:
        if owned:
            db.close()


# --------------------------------------------------------------------- 查询


def available_dates(db: Session, limit: int = 20) -> list[date]:
    rows = db.scalars(
        select(SectorFundMinute.trade_date)
        .distinct()
        .order_by(SectorFundMinute.trade_date.desc())
        .limit(limit)
    ).all()
    return list(rows)


def _latest_minute(db: Session, trade_date: date, board_type: str | None, cutoff: time | None) -> time | None:
    stmt = select(func.max(SectorFundMinute.minute)).where(SectorFundMinute.trade_date == trade_date)
    if board_type:
        stmt = stmt.where(SectorFundMinute.board_type == board_type)
    if cutoff is not None:
        stmt = stmt.where(SectorFundMinute.minute <= cutoff)
    return db.scalar(stmt)


def latest_rank(
    db: Session,
    trade_date: date | None = None,
    board_type: str | None = None,
    cutoff: time | None = None,
    limit: int = 10,
) -> dict:
    """某一分钟的主力净额排行（默认取最新一分钟）。"""
    if trade_date is None:
        trade_date = db.scalar(select(func.max(SectorFundMinute.trade_date)))
    if trade_date is None:
        return {"trade_date": None, "minute": None, "inflow": [], "outflow": []}

    minute = _latest_minute(db, trade_date, board_type, cutoff)
    if minute is None:
        return {"trade_date": trade_date.isoformat(), "minute": None, "inflow": [], "outflow": []}

    stmt = select(SectorFundMinute).where(
        SectorFundMinute.trade_date == trade_date, SectorFundMinute.minute == minute
    )
    if board_type:
        stmt = stmt.where(SectorFundMinute.board_type == board_type)
    rows = db.scalars(stmt).all()
    rows.sort(key=lambda row: row.main_net if row.main_net is not None else Decimal(0), reverse=True)

    def serialize(row: SectorFundMinute) -> dict:
        return {
            "board_code": row.board_code,
            "board_name": row.board_name,
            "board_type": row.board_type,
            "minute": row.minute.strftime("%H:%M"),
            "pct_change": float(row.pct_change) if row.pct_change is not None else None,
            "main_net": float(row.main_net) if row.main_net is not None else None,
            "super_net": float(row.super_net) if row.super_net is not None else None,
            "big_net": float(row.big_net) if row.big_net is not None else None,
            "normal_net": float(row.normal_net) if row.normal_net is not None else None,
            "small_net": float(row.small_net) if row.small_net is not None else None,
        }

    inflow = [serialize(row) for row in rows[:limit]]
    outflow = [serialize(row) for row in rows[-limit:][::-1]]
    return {
        "trade_date": trade_date.isoformat(),
        "minute": minute.strftime("%H:%M"),
        "inflow": inflow,
        "outflow": outflow,
    }


def _board_slots(db: Session, trade_date: date, cutoff: time | None) -> list[time]:
    stmt = select(SectorFundMinute.minute).where(SectorFundMinute.trade_date == trade_date).distinct()
    if cutoff is not None:
        stmt = stmt.where(SectorFundMinute.minute <= cutoff)
    return sorted(db.scalars(stmt).all())


def intraday_series(
    db: Session,
    trade_date: date | None = None,
    board_type: str | None = None,
    codes: list[str] | None = None,
    cutoff: time | None = None,
    limit: int = 10,
) -> dict:
    """日内资金曲线：默认取最新一分钟净额 Top N（流入 + 流出）。"""
    if trade_date is None:
        trade_date = db.scalar(select(func.max(SectorFundMinute.trade_date)))
    if trade_date is None:
        return {"trade_date": None, "minute": None, "slots": [], "series": [], "rank": None}

    rank = latest_rank(db, trade_date, board_type, cutoff, limit)
    selected = [row["board_code"] for row in rank["inflow"] + rank["outflow"]]
    if codes:
        selected = list(dict.fromkeys([*codes, *selected]))
    selected = selected[: limit * 2] if codes else selected

    slots = _board_slots(db, trade_date, cutoff)
    slot_labels = [slot.strftime("%H:%M") for slot in slots]
    index_of = {slot: idx for idx, slot in enumerate(slots)}

    stmt = select(SectorFundMinute).where(
        SectorFundMinute.trade_date == trade_date, SectorFundMinute.board_code.in_(selected)
    )
    if cutoff is not None:
        stmt = stmt.where(SectorFundMinute.minute <= cutoff)
    rows = db.scalars(stmt).all()

    grouped: dict[str, dict] = {}
    for row in rows:
        bucket = grouped.setdefault(
            row.board_code,
            {
                "board_code": row.board_code,
                "board_name": row.board_name,
                "board_type": row.board_type,
                "points": [None] * len(slots),
            },
        )
        position = index_of.get(row.minute)
        if position is None:
            continue
        bucket["points"][position] = {
            "main_net": float(row.main_net) if row.main_net is not None else None,
            "super_net": float(row.super_net) if row.super_net is not None else None,
            "big_net": float(row.big_net) if row.big_net is not None else None,
            "price": float(row.price) if row.price is not None else None,
            "pct_change": float(row.pct_change) if row.pct_change is not None else None,
        }

    inflow_codes = [row["board_code"] for row in rank["inflow"]]
    outflow_codes = [row["board_code"] for row in rank["outflow"]]
    ordered = [code for code in [*inflow_codes, *outflow_codes, *selected] if code in grouped]
    series = []
    for code in dict.fromkeys(ordered):
        bucket = grouped[code]
        bucket["direction"] = "inflow" if code in inflow_codes else "outflow"
        series.append(bucket)

    return {
        "trade_date": trade_date.isoformat(),
        "minute": rank["minute"],
        "slots": slot_labels,
        "series": series,
        "rank": rank,
    }


def video_payload(db: Session, trade_date: date | None, session: str = "pm", top: int = 10) -> dict:
    """给渲染页用的数据：上半场（11:30）/ 全天（15:00）的 Top 流入流出曲线。"""
    cutoff = SESSION_CUTOFFS.get(session, SESSION_CUTOFFS["pm"])
    if trade_date is None:
        trade_date = db.scalar(select(func.max(SectorFundMinute.trade_date)))
    empty = {
        "trade_date": trade_date.isoformat() if trade_date else None,
        "session": session,
        "minute": None,
        "slots": [],
        "inflow": [],
        "outflow": [],
    }
    if trade_date is None:
        return empty

    data = intraday_series(db, trade_date, board_type=None, cutoff=cutoff, limit=top)
    if not data["series"]:
        return empty

    def pack(item: dict, rank_row: dict) -> dict:
        points = [point["main_net"] if point else None for point in item["points"]]
        return {
            "board_code": item["board_code"],
            "board_name": item["board_name"],
            "board_type": item["board_type"],
            "pct_change": rank_row.get("pct_change"),
            "main_net": rank_row.get("main_net"),
            "points": points,
        }

    series_by_code = {item["board_code"]: item for item in data["series"]}
    inflow = [
        pack(series_by_code[row["board_code"]], row)
        for row in data["rank"]["inflow"]
        if row["board_code"] in series_by_code
    ]
    outflow = [
        pack(series_by_code[row["board_code"]], row)
        for row in data["rank"]["outflow"]
        if row["board_code"] in series_by_code
    ]

    return {
        "trade_date": data["trade_date"],
        "session": session,
        "minute": data["minute"],
        "slots": data["slots"],
        "inflow": inflow,
        "outflow": outflow,
    }


def collect_and_report(now: datetime | None = None) -> dict:
    """调度入口：交易时段采集 + 收盘后清理。"""
    result = collect_intraday(now)
    local = local_now(now)
    if local.hour == 15 and local.minute >= 5:
        result["purge"] = purge_old_data()
    return result
