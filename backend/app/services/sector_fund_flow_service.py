from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.data_sources.eastmoney_sector_fund_client import EastmoneySectorFundClient, SHANGHAI_TZ
from app.models.sector_fund import SectorFundFlowBatch, SectorFundFlowItem

SECTOR_TYPES = ("industry", "concept")
WINDOWS = ("today", "5d", "10d")


def collect_intraday_snapshots(now: datetime | None = None) -> dict:
    local_now = _local_now(now)
    if not is_collection_time(local_now):
        return {"status": "skipped", "reason": "outside trading session", "captured_at": local_now}

    slot = floor_to_five_minutes(local_now).replace(tzinfo=None)
    client = EastmoneySectorFundClient()
    results = {}
    for sector_type in SECTOR_TYPES:
        results[sector_type] = collect_snapshot(
            sector_type, "today", slot, expected_date=local_now.date(), client=client
        )
    return {"status": "completed", "captured_at": slot, "results": results}


def collect_closing_rank_snapshots(now: datetime | None = None) -> dict:
    local_now = _local_now(now)
    captured_at = local_now.replace(second=0, microsecond=0, tzinfo=None)
    client = EastmoneySectorFundClient()
    results = {}
    for sector_type in SECTOR_TYPES:
        for window in ("5d", "10d"):
            results[f"{sector_type}:{window}"] = collect_snapshot(
                sector_type, window, captured_at, expected_date=local_now.date(), client=client
            )
    return {"status": "completed", "captured_at": captured_at, "results": results}


def collect_snapshot(
    sector_type: str,
    window: str,
    captured_at: datetime,
    expected_date: date | None = None,
    client: EastmoneySectorFundClient | None = None,
) -> dict:
    if sector_type not in SECTOR_TYPES:
        raise ValueError(f"unsupported sector type: {sector_type}")
    if window not in WINDOWS:
        raise ValueError(f"unsupported window: {window}")

    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        existing = db.scalar(
            select(SectorFundFlowBatch).where(
                SectorFundFlowBatch.sector_type == sector_type,
                SectorFundFlowBatch.window == window,
                SectorFundFlowBatch.trade_date == (expected_date or captured_at.date()),
                SectorFundFlowBatch.captured_at == captured_at,
            )
        )
        if existing is not None:
            return {"status": "exists", "batch_id": existing.id, "rows": existing.row_count}

        rows, source_time = (client or EastmoneySectorFundClient()).get_rank(sector_type, window)
        trade_date = source_time.astimezone(SHANGHAI_TZ).date()
        if expected_date is not None and trade_date != expected_date:
            return {
                "status": "skipped",
                "reason": f"stale source date: {trade_date}",
                "source_time": source_time,
            }

        batch = SectorFundFlowBatch(
            sector_type=sector_type,
            window=window,
            trade_date=trade_date,
            captured_at=captured_at,
            source="eastmoney",
            row_count=len(rows),
        )
        db.add(batch)
        db.flush()
        db.bulk_insert_mappings(
            SectorFundFlowItem,
            [{"batch_id": batch.id, **row} for row in rows],
        )
        db.commit()
        return {"status": "saved", "batch_id": batch.id, "rows": len(rows), "source_time": source_time}
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(SectorFundFlowBatch).where(
                SectorFundFlowBatch.sector_type == sector_type,
                SectorFundFlowBatch.window == window,
                SectorFundFlowBatch.trade_date == (expected_date or captured_at.date()),
                SectorFundFlowBatch.captured_at == captured_at,
            )
        )
        if existing is not None:
            return {"status": "exists", "batch_id": existing.id, "rows": existing.row_count}
        raise
    finally:
        db.close()


def latest_rank(
    db: Session,
    sector_type: str,
    window: str,
    trade_date: date | None,
    limit: int,
) -> dict:
    _validate_query(sector_type, window)
    statement = select(SectorFundFlowBatch).where(
        SectorFundFlowBatch.sector_type == sector_type,
        SectorFundFlowBatch.window == window,
    )
    if trade_date is not None:
        statement = statement.where(SectorFundFlowBatch.trade_date == trade_date)
    batch = db.scalar(
        statement.order_by(desc(SectorFundFlowBatch.trade_date), desc(SectorFundFlowBatch.captured_at)).limit(1)
    )
    if batch is None:
        return {
            "sector_type": sector_type,
            "window": window,
            "trade_date": None,
            "captured_at": None,
            "source": None,
            "rows": [],
        }
    items = db.scalars(
        select(SectorFundFlowItem)
        .where(SectorFundFlowItem.batch_id == batch.id)
        .order_by(SectorFundFlowItem.rank)
        .limit(limit)
    ).all()
    return {
        "sector_type": sector_type,
        "window": window,
        "trade_date": batch.trade_date,
        "captured_at": batch.captured_at,
        "source": batch.source,
        "rows": [_item_dict(item) for item in items],
    }


def available_dates(db: Session, sector_type: str) -> list[date]:
    if sector_type not in SECTOR_TYPES:
        raise ValueError(f"unsupported sector type: {sector_type}")
    return list(
        db.scalars(
            select(SectorFundFlowBatch.trade_date)
            .where(
                SectorFundFlowBatch.sector_type == sector_type,
                SectorFundFlowBatch.window == "today",
            )
            .distinct()
            .order_by(desc(SectorFundFlowBatch.trade_date))
        ).all()
    )


def intraday_series(db: Session, sector_type: str, trade_date: date | None) -> dict:
    if sector_type not in SECTOR_TYPES:
        raise ValueError(f"unsupported sector type: {sector_type}")
    if trade_date is None:
        trade_date = db.scalar(
            select(SectorFundFlowBatch.trade_date)
            .where(
                SectorFundFlowBatch.sector_type == sector_type,
                SectorFundFlowBatch.window == "today",
            )
            .order_by(desc(SectorFundFlowBatch.trade_date))
            .limit(1)
        )
    slots = trading_slots()
    if trade_date is None:
        return _empty_intraday(sector_type, slots)

    batches = db.scalars(
        select(SectorFundFlowBatch)
        .where(
            SectorFundFlowBatch.sector_type == sector_type,
            SectorFundFlowBatch.window == "today",
            SectorFundFlowBatch.trade_date == trade_date,
        )
        .order_by(SectorFundFlowBatch.captured_at)
    ).all()
    if not batches:
        return _empty_intraday(sector_type, slots, trade_date)

    latest_batch = batches[-1]
    top_items = db.scalars(
        select(SectorFundFlowItem)
        .where(SectorFundFlowItem.batch_id == latest_batch.id)
        .order_by(desc(SectorFundFlowItem.main_net_inflow), SectorFundFlowItem.rank)
        .limit(10)
    ).all()
    top_codes = [item.sector_code for item in top_items]
    batch_ids = [batch.id for batch in batches]
    all_items = db.scalars(
        select(SectorFundFlowItem).where(
            SectorFundFlowItem.batch_id.in_(batch_ids),
            SectorFundFlowItem.sector_code.in_(top_codes),
        )
    ).all()
    items_by_key = {(item.batch_id, item.sector_code): item for item in all_items}
    batch_by_slot = {batch.captured_at.strftime("%H:%M"): batch for batch in batches}
    series = []
    for top_item in top_items:
        points = []
        for slot in slots:
            batch = batch_by_slot.get(slot)
            item = items_by_key.get((batch.id, top_item.sector_code)) if batch else None
            points.append(
                {
                    "time": slot,
                    "main_net_inflow": item.main_net_inflow if item else None,
                    "pct_change": item.pct_change if item else None,
                }
            )
        series.append(
            {
                "sector_code": top_item.sector_code,
                "sector_name": top_item.sector_name,
                "latest_main_net_inflow": top_item.main_net_inflow,
                "latest_pct_change": top_item.pct_change,
                "points": points,
            }
        )
    return {
        "sector_type": sector_type,
        "trade_date": trade_date,
        "captured_at": latest_batch.captured_at,
        "slots": slots,
        "series": series,
        "collected_slots": len(batch_by_slot),
    }


def trading_slots() -> list[str]:
    return _time_range(time(9, 30), time(11, 30)) + _time_range(time(13, 0), time(15, 0))


def is_collection_time(value: datetime) -> bool:
    if value.weekday() >= 5 or value.minute % 5 != 0:
        return False
    current = value.time().replace(second=0, microsecond=0)
    return time(9, 30) <= current <= time(11, 30) or time(13, 0) <= current <= time(15, 0)


def floor_to_five_minutes(value: datetime) -> datetime:
    return value.replace(minute=(value.minute // 5) * 5, second=0, microsecond=0)


def _time_range(start: time, end: time) -> list[str]:
    current = datetime.combine(date.today(), start)
    end_at = datetime.combine(date.today(), end)
    values = []
    while current <= end_at:
        values.append(current.strftime("%H:%M"))
        current += timedelta(minutes=5)
    return values


def _local_now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(SHANGHAI_TZ)
    if value.tzinfo is None:
        return value.replace(tzinfo=SHANGHAI_TZ)
    return value.astimezone(SHANGHAI_TZ)


def _validate_query(sector_type: str, window: str) -> None:
    if sector_type not in SECTOR_TYPES:
        raise ValueError(f"unsupported sector type: {sector_type}")
    if window not in WINDOWS:
        raise ValueError(f"unsupported window: {window}")


def _item_dict(item: SectorFundFlowItem) -> dict:
    return {
        "rank": item.rank,
        "sector_code": item.sector_code,
        "sector_name": item.sector_name,
        "pct_change": item.pct_change,
        "main_net_inflow": item.main_net_inflow,
        "main_net_ratio": item.main_net_ratio,
        "top_stock_name": item.top_stock_name,
        "top_stock_code": item.top_stock_code,
    }


def _empty_intraday(sector_type: str, slots: list[str], trade_date: date | None = None) -> dict:
    return {
        "sector_type": sector_type,
        "trade_date": trade_date,
        "captured_at": None,
        "slots": slots,
        "series": [],
        "collected_slots": 0,
    }


def backfill_latest() -> dict:
    """Backfill the latest available data from Eastmoney, bypassing time/date checks.
    Useful when the scheduler starts outside trading hours, so data from the most
    recent trading day is still collected."""
    client = EastmoneySectorFundClient()
    now = datetime.now(SHANGHAI_TZ)
    captured_at = now.replace(second=0, microsecond=0, tzinfo=None)
    results = {}
    for sector_type in SECTOR_TYPES:
        for window in WINDOWS:
            result = collect_snapshot(sector_type, window, captured_at, expected_date=None, client=client)
            results[f"{sector_type}:{window}"] = result
    return {"status": "completed", "captured_at": captured_at, "results": results}
