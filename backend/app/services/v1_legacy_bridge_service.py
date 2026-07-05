from datetime import date, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.stock import StockBasic
from app.models.sync_log import SyncTaskLog
from app.services.sync_service import SyncService
from app.services.v1_fast_pipeline_service import run_fast_pipeline


def migrate_legacy_to_v1(db: Session) -> dict:
    assets = db.execute(
        text(
            """
            INSERT OR REPLACE INTO asset (
                symbol, name, market, exchange, industry, list_date, status, created_at, updated_at
            )
            SELECT
                symbol, name, market, exchange, industry, list_date, status,
                COALESCE(created_at, CURRENT_TIMESTAMP),
                CURRENT_TIMESTAMP
            FROM stock_basic
            """
        )
    ).rowcount
    bars = db.execute(
        text(
            """
            INSERT OR REPLACE INTO market_bar (
                symbol, period, trade_date, adjust,
                open, high, low, close, pre_close, change_amount, pct_chg,
                volume, amount, source, data_status, created_at, updated_at
            )
            SELECT
                symbol,
                period,
                trade_date,
                COALESCE(NULLIF(adjust, ''), 'qfq'),
                open, high, low, close, pre_close, change_amount, pct_chg,
                volume, amount, source,
                COALESCE(NULLIF(data_status, ''), 'normal'),
                COALESCE(created_at, CURRENT_TIMESTAMP),
                CURRENT_TIMESTAMP
            FROM dwd_stock_bar
            WHERE period IN ('1d', '1w', '1m')
            """
        )
    ).rowcount
    db.commit()
    return {"assets": assets or 0, "market_bars": bars or 0}


def run_sync_to_v1(db: Session, log_id: int, limit: int) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    try:
        service = SyncService(db)
        log.progress_total = max(limit + 8, 1)
        log.progress_done = 0
        log.progress_message = "syncing stock universe"
        db.commit()

        stock_basic_error = None
        try:
            service.sync_stock_basic()
        except Exception as exc:
            stock_basic_error = exc
            log.progress_message = f"stock universe sync failed, falling back to local symbols: {exc}"
            db.commit()
        log.progress_done = 1
        log.progress_message = "syncing latest daily bars"
        db.commit()

        try:
            symbols = _sync_top_amount_daily_only(service, db, limit, log)
        except Exception as exc:
            symbols = _local_top_symbols(db, limit)
            if not symbols:
                raise
            log.progress_message = f"top amount sync failed, retrying {len(symbols)} local symbols: {exc}"
            db.commit()
            service._sync_daily_for_symbols(symbols, end_date=date.today(), progress_log=log)
        log.progress_message = "migrating legacy tables to v1"
        db.commit()
        migrated = migrate_legacy_to_v1(db)

        log.progress_message = "recomputing v1 factors and scores"
        db.commit()
        computed = run_fast_pipeline(db)

        log.status = "success"
        log.end_time = datetime.utcnow()
        log.progress_done = log.progress_total
        suffix = f"; stock_basic_error={stock_basic_error}" if stock_basic_error else ""
        log.progress_message = f"done: migrated={migrated}, computed={computed}{suffix}"
        db.commit()
    except Exception as exc:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.error_message = str(exc)
        log.progress_message = "sync failed"
        db.commit()


def run_rebuild_to_v1(db: Session, log_id: int) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    try:
        log.progress_total = 3
        log.progress_done = 1
        log.progress_message = "migrating legacy tables to v1"
        db.commit()
        migrated = migrate_legacy_to_v1(db)
        log.progress_done = 2
        log.progress_message = "recomputing v1 factors and scores"
        db.commit()
        computed = run_fast_pipeline(db)
        log.status = "success"
        log.end_time = datetime.utcnow()
        log.progress_done = 3
        log.progress_message = f"done: migrated={migrated}, computed={computed}"
        db.commit()
    except Exception as exc:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.error_message = str(exc)
        log.progress_message = "rebuild failed"
        db.commit()


def run_listing_history_to_v1(db: Session, log_id: int) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    try:
        service = SyncService(db)
        existing_symbols = sorted(symbol for (symbol,) in db.query(StockBasic.symbol).all())
        log.progress_total = max(len(existing_symbols) + 5, 1)
        log.progress_done = 0
        log.progress_message = f"backfilling listing history for {len(existing_symbols)} symbols"
        db.commit()

        stock_basic_error = None
        try:
            stock_basic_rows = service.data_client.get_stock_basic()
            existing = set(existing_symbols)
            for row in stock_basic_rows:
                if row["symbol"] in existing:
                    db.merge(StockBasic(**row))
            db.flush()
        except Exception as exc:
            stock_basic_error = exc
            log.progress_message = f"stock universe refresh failed, using local symbols: {exc}"
            db.commit()

        service._sync_daily_for_symbols(existing_symbols, progress_log=log)
        log.progress_message = "migrating legacy tables to research tables"
        db.commit()
        migrated = migrate_legacy_to_v1(db)

        log.progress_message = "recomputing factors and scores"
        db.commit()
        computed = run_fast_pipeline(db)

        log.status = "success"
        log.end_time = datetime.utcnow()
        log.progress_done = log.progress_total
        suffix = f"; stock_basic_error={stock_basic_error}" if stock_basic_error else ""
        log.progress_message = f"done: migrated={migrated}, computed={computed}{suffix}"
        db.commit()
    except Exception as exc:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.error_message = str(exc)
        log.progress_message = "listing history backfill failed"
        db.commit()


def _local_top_symbols(db: Session, limit: int) -> list[str]:
    rows = db.execute(
        text(
            """
            WITH latest AS (
                SELECT symbol, MAX(trade_date) AS trade_date
                FROM dwd_stock_bar
                WHERE period = '1d' AND adjust = 'qfq'
                GROUP BY symbol
            )
            SELECT b.symbol
            FROM dwd_stock_bar b
            JOIN latest l ON b.symbol = l.symbol AND b.trade_date = l.trade_date
            WHERE b.period = '1d' AND b.adjust = 'qfq'
            ORDER BY b.amount DESC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    ).all()
    return [row[0] for row in rows]


def _sync_top_amount_daily_only(service: SyncService, db: Session, limit: int, log: SyncTaskLog) -> list[str]:
    top_stocks = service.data_client.get_top_amount_stocks(limit=limit, trade_date=date.today())
    for stock in top_stocks:
        db.merge(StockBasic(**stock))
    db.flush()

    symbols = [stock["symbol"] for stock in top_stocks]
    log.progress_total = max(len(symbols) + 5, 1)
    log.progress_done = 0
    log.progress_message = f"selected {len(symbols)} symbols by amount"
    db.commit()
    service._sync_daily_for_symbols(symbols, end_date=date.today(), progress_log=log)
    return symbols
