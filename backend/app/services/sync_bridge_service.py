from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
import json

from sqlalchemy import bindparam, func, select, text
from sqlalchemy.orm import Session

from app.models.domain import Asset, FactorValue, MarketBar
from app.models.sync_log import SyncTaskLog
from app.core.constants import DEFAULT_ADJUST, FACTOR_SET, FACTOR_VERSION
from app.core.database import SessionLocal
from app.core.runtime_state import SyncCancelledError, clear_stop_request, is_stop_requested
from app.core.ws_logs import publish_sync_log
from app.factors.calculator import calculate_factors
from app.services.bar_service import DERIVED_PERIODS, BarService
from app.services.sync_service import SyncService
from app.services.fast_pipeline_service import (
    FACTOR_LOOKBACK,
    clear_factor_analysis_cache,
    generate_signals_fast,
    recompute_scores_fast,
    run_fast_pipeline,
)

MAX_COMPUTE_WORKERS = 4


def _refresh_universe_if_needed(service: SyncService, db: Session) -> bool:
    has_assets = db.scalar(select(func.count()).select_from(Asset)) > 0
    if has_assets:
        return False
    service.refresh_stock_basic()
    return True


def _effective_trade_date(today: date) -> date:
    if today.weekday() < 5:
        return today
    return today - timedelta(days=today.weekday() - 4)


def _commit_and_publish(db: Session, log: SyncTaskLog) -> None:
    db.commit()
    db.refresh(log)
    publish_sync_log(log)


def run_sync_task(db: Session, log_id: int, limit: int) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    clear_stop_request()
    try:
        service = SyncService(db)
        target_end = _effective_trade_date(date.today())

        log.progress_total = max(limit + 8, 1)
        log.progress_done = 0
        log.progress_message = "syncing stock universe"
        _commit_and_publish(db, log)

        stock_basic_error = None
        try:
            if _refresh_universe_if_needed(service, db):
                log.progress_message = "stock universe refreshed"
            else:
                log.progress_message = "stock universe already up to date"
        except Exception as exc:
            stock_basic_error = exc
            log.progress_message = f"stock universe sync failed, falling back to local symbols: {exc}"
        _commit_and_publish(db, log)
        log.progress_done = 1
        log.progress_message = "syncing latest daily bars"
        _commit_and_publish(db, log)

        try:
            symbols = _fetch_top_amount_symbols(service, db, limit, log, end_date=target_end)
        except SyncCancelledError:
            raise
        except Exception as exc:
            symbols = _local_top_symbols(db, limit)
            if not symbols:
                raise
            log.progress_message = f"top amount sync failed, retrying {len(symbols)} local symbols: {exc}"
            _commit_and_publish(db, log)
        all_symbols = sorted(set(symbols))
        log.progress_total = max(len(all_symbols) + 8, 1)
        log.progress_done = 0
        log.progress_message = f"checking {len(all_symbols)} symbols"
        _commit_and_publish(db, log)
        sync_result = service._sync_daily_for_symbols(all_symbols, end_date=target_end, progress_log=log)
        changed = sync_result.changed_symbols
        revised = sync_result.revised_symbols
        trade_dates = sync_result.changed_dates

        if sync_result.total_rows == 0 and not revised:
            log.status = "success"
            log.end_time = datetime.utcnow()
            log.progress_done = log.progress_total
            log.progress_message = "无新增行情数据,跳过重算"
            _commit_and_publish(db, log)
            return

        _raise_if_stopped()
        log.progress_message = "aggregating and computing factors (parallel)"
        _commit_and_publish(db, log)
        _run_compute_pipeline(db, changed, revised, trade_dates=trade_dates, source=service.data_client.source, log=log)
        _raise_if_stopped()
        all_dates = trade_dates
        if revised:
            revised_dates = _symbol_dates(db, revised)
            all_dates = sorted(set(trade_dates) | set(revised_dates))
        recompute_scores_fast(db, trade_dates=all_dates)
        _raise_if_stopped()
        generate_signals_fast(db, trade_dates=all_dates)
        db.commit()
        clear_factor_analysis_cache()

        log.status = "success"
        log.end_time = datetime.utcnow()
        log.progress_done = log.progress_total
        suffix = f"; stock_basic_error={stock_basic_error}" if stock_basic_error else ""
        log.progress_message = f"done: bars={sync_result.total_rows}, revised={len(revised)}{suffix}"
        _commit_and_publish(db, log)
    except SyncCancelledError:
        log.status = "cancelled"
        log.end_time = datetime.utcnow()
        log.progress_message = "stopped by user"
        clear_stop_request()
        _commit_and_publish(db, log)
    except Exception as exc:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.error_message = str(exc)
        log.progress_message = "sync failed"
        _commit_and_publish(db, log)


def run_rebuild_task(db: Session, log_id: int) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    clear_stop_request()
    try:
        log.progress_total = 3
        log.progress_done = 1
        log.progress_message = "recomputing v1 factors and scores"
        _commit_and_publish(db, log)
        computed = run_fast_pipeline(db)
        log.status = "success"
        log.end_time = datetime.utcnow()
        log.progress_done = 3
        log.progress_message = f"done: computed={computed}"
        _commit_and_publish(db, log)
    except SyncCancelledError:
        log.status = "cancelled"
        log.end_time = datetime.utcnow()
        log.progress_message = "stopped by user"
        clear_stop_request()
        _commit_and_publish(db, log)
    except Exception as exc:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.error_message = str(exc)
        log.progress_message = "rebuild failed"
        _commit_and_publish(db, log)


def run_listing_history_task(db: Session, log_id: int) -> None:
    log = db.get(SyncTaskLog, log_id)
    if log is None:
        return
    clear_stop_request()
    try:
        service = SyncService(db)
        existing_symbols = sorted(symbol for (symbol,) in db.query(Asset.symbol).all())
        log.progress_total = max(len(existing_symbols) + 5, 1)
        log.progress_done = 0
        log.progress_message = f"backfilling listing history for {len(existing_symbols)} symbols"
        _commit_and_publish(db, log)

        stock_basic_error = None
        try:
            if _refresh_universe_if_needed(service, db):
                log.progress_message = "stock universe refreshed"
                _commit_and_publish(db, log)
        except Exception as exc:
            stock_basic_error = exc
            log.progress_message = f"stock universe refresh failed, using local symbols: {exc}"
            _commit_and_publish(db, log)

        sync_result = service._sync_daily_for_symbols(existing_symbols, progress_log=log)
        changed = sync_result.changed_symbols
        revised = sync_result.revised_symbols
        trade_dates = sync_result.changed_dates

        if sync_result.total_rows == 0 and not revised:
            log.status = "success"
            log.end_time = datetime.utcnow()
            log.progress_done = log.progress_total
            log.progress_message = "无新增行情数据,跳过重算"
            _commit_and_publish(db, log)
            return

        _raise_if_stopped()
        log.progress_message = "aggregating and computing factors (parallel)"
        _commit_and_publish(db, log)
        _run_compute_pipeline(db, changed, revised, trade_dates=trade_dates, source=service.data_client.source, log=log)
        _raise_if_stopped()
        all_dates = trade_dates
        if revised:
            revised_dates = _symbol_dates(db, revised)
            all_dates = sorted(set(trade_dates) | set(revised_dates))
        recompute_scores_fast(db, trade_dates=all_dates)
        _raise_if_stopped()
        generate_signals_fast(db, trade_dates=all_dates)
        db.commit()
        clear_factor_analysis_cache()

        log.status = "success"
        log.end_time = datetime.utcnow()
        log.progress_done = log.progress_total
        suffix = f"; stock_basic_error={stock_basic_error}" if stock_basic_error else ""
        log.progress_message = f"done: bars={sync_result.total_rows}, revised={len(revised)}{suffix}"
        _commit_and_publish(db, log)
    except SyncCancelledError:
        log.status = "cancelled"
        log.end_time = datetime.utcnow()
        log.progress_message = "stopped by user"
        clear_stop_request()
        _commit_and_publish(db, log)
    except Exception as exc:
        log.status = "failed"
        log.end_time = datetime.utcnow()
        log.error_message = str(exc)
        log.progress_message = "listing history backfill failed"
        _commit_and_publish(db, log)


def _symbol_dates(db: Session, symbols: list[str]) -> list:
    rows = db.execute(
        text(
            "SELECT DISTINCT trade_date FROM market_bar "
            "WHERE symbol IN :symbols AND period = '1d' AND adjust = :adjust"
        ).bindparams(bindparam("symbols", expanding=True)),
        {"symbols": symbols, "adjust": DEFAULT_ADJUST},
    ).scalars().all()
    return rows


def _raise_if_stopped() -> None:
    if is_stop_requested():
        raise SyncCancelledError("stopped by user")


def _compute_symbol_worker(
    symbol: str,
    source: str,
    dates_set: set | None,
    limit: int | None,
) -> dict:
    worker_db = SessionLocal()
    try:
        bar_service = BarService(worker_db, source)
        daily = bar_service.read_symbol_1d(symbol)
        derived: dict[str, list[dict]] = {}
        for period in DERIVED_PERIODS:
            derived[period] = bar_service._aggregate_rows(daily, period)
        factor_mappings: list[dict] = []
        now = datetime.utcnow()
        for period in ("1d", *DERIVED_PERIODS):
            rows = daily if period == "1d" else derived[period]
            if limit:
                rows = rows[-limit:]
            factor_rows = [
                {
                    "symbol": row["symbol"],
                    "trade_date": row["trade_date"],
                    "open": row["open"],
                    "high": row["high"],
                    "low": row["low"],
                    "close": row["close"],
                    "amount": row["amount"],
                }
                for row in rows
            ]
            for factor in calculate_factors(factor_rows):
                if dates_set is not None and factor["trade_date"] not in dates_set:
                    continue
                values = {
                    key: value
                    for key, value in factor.items()
                    if key not in {"symbol", "trade_date", "factor_version"}
                }
                factor_mappings.append(
                    {
                        "symbol": factor["symbol"],
                        "period": period,
                        "trade_date": factor["trade_date"],
                        "factor_set": FACTOR_SET,
                        "factor_version": FACTOR_VERSION,
                        "values_json": json.dumps(values, ensure_ascii=False),
                        "created_at": now,
                        "updated_at": now,
                    }
                )
        return {"symbol": symbol, "derived": derived, "factors": factor_mappings}
    finally:
        worker_db.close()


def _write_compute_result(
    db: Session,
    result: dict,
    dates_set: set | None,
    source: str,
) -> int:
    symbol = result["symbol"]
    if dates_set is not None:
        db.execute(
            text(
                "DELETE FROM factor_value WHERE factor_set = :factor_set AND factor_version = :factor_version "
                "AND symbol = :symbol AND trade_date IN :dates"
            ).bindparams(bindparam("dates", expanding=True)),
            {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "symbol": symbol, "dates": sorted(dates_set)},
        )
    else:
        db.execute(
            text(
                "DELETE FROM factor_value WHERE factor_set = :factor_set AND factor_version = :factor_version "
                "AND symbol = :symbol"
            ),
            {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "symbol": symbol},
        )
    for period, rows in result["derived"].items():
        for row in rows:
            db.merge(MarketBar(**row, period=period, source=source))
    if result["factors"]:
        db.bulk_insert_mappings(FactorValue, result["factors"])
        return len(result["factors"])
    return 0


def _symbol_label(db: Session, symbol: str) -> str:
    name = db.scalar(select(Asset.name).where(Asset.symbol == symbol))
    if name:
        return f"{symbol} {name}"
    return symbol


def _run_compute_pipeline(
    db: Session,
    changed: list[str],
    revised: list[str],
    trade_dates: list | None,
    source: str,
    log: SyncTaskLog | None = None,
) -> int:
    normal = [symbol for symbol in changed if symbol not in revised]
    dates_set = set(trade_dates) if trade_dates is not None else None
    limit = len(dates_set) + FACTOR_LOOKBACK if dates_set is not None else None

    total = 0
    done = 0
    total_symbols = len(normal) + len(revised)
    with ThreadPoolExecutor(max_workers=MAX_COMPUTE_WORKERS) as pool:
        futures = {}
        for symbol in normal:
            futures[pool.submit(_compute_symbol_worker, symbol, source, dates_set, limit)] = symbol
        for symbol in revised:
            futures[pool.submit(_compute_symbol_worker, symbol, source, None, None)] = symbol
        for future in as_completed(futures):
            result = future.result()
            symbol = futures[future]
            symbol_dates = dates_set if symbol not in revised else None
            total += _write_compute_result(db, result, symbol_dates, source)
            done += 1
            if log is not None:
                log.progress_done = min((log.progress_done or 0) + 1, log.progress_total or 0)
                log.progress_message = f"正在并行计算 {_symbol_label(db, symbol)} 的周月线聚合与因子 ({done}/{total_symbols})"
                _commit_and_publish(db, log)
    db.flush()
    return total


def _local_top_symbols(db: Session, limit: int) -> list[str]:
    rows = db.execute(
        text(
            """
            WITH latest AS (
                SELECT symbol, MAX(trade_date) AS trade_date
                FROM market_bar
                WHERE period = '1d' AND adjust = 'qfq'
                GROUP BY symbol
            )
            SELECT b.symbol
            FROM market_bar b
            JOIN latest l ON b.symbol = l.symbol AND b.trade_date = l.trade_date
            WHERE b.period = '1d' AND b.adjust = 'qfq'
            ORDER BY b.amount DESC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    ).all()
    return [row[0] for row in rows]


def _fetch_top_amount_symbols(service: SyncService, db: Session, limit: int, log: SyncTaskLog, end_date: date | None = None) -> list[str]:
    top_stocks = service.data_client.get_top_amount_stocks(limit=limit, trade_date=end_date or date.today())
    for stock in top_stocks:
        db.merge(Asset(**stock))
    db.flush()

    symbols = [stock["symbol"] for stock in top_stocks]
    log.progress_done = 1
    log.progress_message = f"selected {len(symbols)} symbols by amount"
    db.commit()
    return symbols
