import json
from datetime import datetime

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from app.core.constants import FACTOR_SET, FACTOR_VERSION, SCORE_VERSION
from app.core.runtime_state import SyncCancelledError, is_stop_requested
from app.factors.calculator import calculate_factors
from app.models.domain import FactorValue, MarketBar
from app.services.factor_cache_service import clear_factor_analysis_cache

FACTOR_PERIODS = ("1d", "1w", "1m")


def _raise_if_stopped() -> None:
    if is_stop_requested():
        raise SyncCancelledError("stopped by user")


def _date_chunks(dates: list, size: int = 400):
    for index in range(0, len(dates), size):
        yield dates[index : index + size]


FACTOR_LOOKBACK = 140


def run_fast_pipeline(db: Session, symbols: list[str] | None = None, trade_dates: list | None = None) -> dict:
    factors = recompute_factors_fast(db, symbols=symbols, trade_dates=trade_dates)
    _raise_if_stopped()
    scores = recompute_scores_fast(db, trade_dates=trade_dates)
    _raise_if_stopped()
    signals = generate_signals_fast(db, trade_dates=trade_dates)
    db.commit()
    clear_factor_analysis_cache()
    return {"factors": factors, "scores": scores, "signals": signals}


def recompute_factors_fast(db: Session, symbols: list[str] | None = None, trade_dates: list | None = None) -> int:
    if trade_dates is not None and not trade_dates:
        return 0
    tail = trade_dates is not None
    dates_set = set(trade_dates) if tail else None
    if symbols:
        symbols = list(dict.fromkeys(symbol for symbol in symbols if symbol))
        if tail:
            db.execute(
                text(
                    "DELETE FROM factor_value WHERE factor_set = :factor_set AND factor_version = :factor_version "
                    "AND symbol IN :symbols AND trade_date IN :dates"
                ).bindparams(bindparam("symbols", expanding=True), bindparam("dates", expanding=True)),
                {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "symbols": symbols, "dates": trade_dates},
            )
        else:
            db.execute(
                text(
                    "DELETE FROM factor_value WHERE factor_set = :factor_set AND factor_version = :factor_version "
                    "AND symbol IN :symbols"
                ).bindparams(bindparam("symbols", expanding=True)),
                {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "symbols": symbols},
            )
        pairs = [(symbol, period) for symbol in symbols for period in FACTOR_PERIODS]
    else:
        if tail:
            db.execute(
                text(
                    "DELETE FROM factor_value WHERE factor_set = :factor_set AND factor_version = :factor_version "
                    "AND trade_date IN :dates"
                ).bindparams(bindparam("dates", expanding=True)),
                {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "dates": trade_dates},
            )
        else:
            db.execute(
                text("DELETE FROM factor_value WHERE factor_set = :factor_set AND factor_version = :factor_version"),
                {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION},
            )
        pairs = db.execute(
            text(
                """
                SELECT DISTINCT symbol, period
                FROM market_bar
                WHERE period IN ('1d', '1w', '1m') AND adjust = 'qfq'
                ORDER BY period, symbol
                """
            )
        ).all()
    limit = len(dates_set) + FACTOR_LOOKBACK if tail else None
    total = 0
    now = datetime.utcnow()
    for symbol, period in pairs:
        if is_stop_requested():
            raise SyncCancelledError("stopped by user")
        query = (
            db.query(MarketBar)
            .filter(
                MarketBar.symbol == symbol,
                MarketBar.period == period,
                MarketBar.adjust == "qfq",
            )
            .order_by(MarketBar.trade_date.desc())
        )
        if limit:
            query = query.limit(limit)
        bars = list(reversed(query.all()))
        rows = [
            {
                "symbol": bar.symbol,
                "trade_date": bar.trade_date,
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "amount": bar.amount,
            }
            for bar in bars
        ]
        mappings = []
        for factor in calculate_factors(rows):
            if dates_set is not None and factor["trade_date"] not in dates_set:
                continue
            values = {
                key: value
                for key, value in factor.items()
                if key not in {"symbol", "trade_date", "factor_version"}
            }
            mappings.append(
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
        if mappings:
            db.bulk_insert_mappings(FactorValue, mappings)
            total += len(mappings)
    return total


def recompute_scores_fast(db: Session, trade_dates: list | None = None) -> int:
    if trade_dates is not None:
        if not trade_dates:
            return 0
        trade_dates = sorted(set(trade_dates))
    batches = list(_date_chunks(trade_dates)) if trade_dates is not None else [None]
    for batch in batches:
        if batch is None:
            db.execute(
                text("DELETE FROM score_snapshot WHERE score_version = :score_version"),
                {"score_version": SCORE_VERSION},
            )
        else:
            db.execute(
                text(
                    "DELETE FROM score_snapshot WHERE score_version = :score_version AND trade_date IN :dates"
                ).bindparams(bindparam("dates", expanding=True)),
                {"score_version": SCORE_VERSION, "dates": batch},
            )
    total = 0
    now = datetime.utcnow()
    for batch in batches:
        _raise_if_stopped()
        date_filter = "AND trade_date IN :dates" if batch is not None else ""
        params = {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "score_version": SCORE_VERSION}
        if batch is not None:
            params["dates"] = batch
        stmt = text(
            """
            INSERT INTO score_snapshot (
                symbol, period, trade_date, score_version, factor_set,
                score_trend, score_momentum, score_liquidity, score_risk,
                total_score, rank_total, created_at, updated_at
            )
            WITH f AS (
                SELECT
                    symbol,
                    period,
                    trade_date,
                    json_extract(values_json, '$.return_20d') AS return_20d,
                    json_extract(values_json, '$.return_5d') AS return_5d,
                    json_extract(values_json, '$.amount_ratio_20d') AS amount_ratio_20d,
                    json_extract(values_json, '$.return_1d') AS return_1d
                FROM factor_value
                WHERE factor_set = :factor_set AND factor_version = :factor_version
                  {date_filter}
            ),
            s AS (
                SELECT
                    *,
                    100 * (1 - percent_rank() OVER (PARTITION BY period, trade_date ORDER BY return_20d DESC)) AS score_trend,
                    100 * (1 - percent_rank() OVER (PARTITION BY period, trade_date ORDER BY return_5d DESC)) AS score_momentum,
                    100 * (1 - percent_rank() OVER (PARTITION BY period, trade_date ORDER BY amount_ratio_20d DESC)) AS score_liquidity,
                    100 * (1 - percent_rank() OVER (PARTITION BY period, trade_date ORDER BY return_1d ASC)) AS score_risk
                FROM f
                WHERE return_20d IS NOT NULL
                  AND return_5d IS NOT NULL
                  AND amount_ratio_20d IS NOT NULL
                  AND return_1d IS NOT NULL
            ),
            ranked AS (
                SELECT
                    *,
                    score_trend * 0.4 + score_momentum * 0.3 + score_liquidity * 0.2 + score_risk * 0.1 AS total_score
                FROM s
            )
            SELECT
                symbol,
                period,
                trade_date,
                :score_version,
                :factor_set,
                score_trend,
                score_momentum,
                score_liquidity,
                score_risk,
                total_score,
                row_number() OVER (PARTITION BY period, trade_date ORDER BY total_score DESC, symbol),
                :created_at,
                :created_at
            FROM ranked
            """.format(date_filter=date_filter)
        )
        if batch is not None:
            stmt = stmt.bindparams(bindparam("dates", expanding=True))
        result = db.execute(stmt, {**params, "created_at": now})
        total += result.rowcount or 0
    return total


def generate_signals_fast(db: Session, trade_dates: list | None = None) -> int:
    if trade_dates is not None:
        if not trade_dates:
            return 0
        trade_dates = sorted(set(trade_dates))
    if trade_dates is None:
        db.execute(text("DELETE FROM strategy_signal WHERE strategy = 'top_score' AND period = '1d'"))
        batches = [None]
    else:
        for batch in _date_chunks(trade_dates):
            db.execute(
                text(
                    "DELETE FROM strategy_signal WHERE strategy = 'top_score' AND period = '1d' AND trade_date IN :dates"
                ).bindparams(bindparam("dates", expanding=True)),
                {"dates": batch},
            )
        batches = list(_date_chunks(trade_dates))
    sql = """
        INSERT INTO strategy_signal (
            strategy, symbol, period, trade_date, signal, weight, reason, score_version, created_at
        )
        SELECT
            'top_score',
            symbol,
            period,
            trade_date,
            'buy',
            0.05,
            'rank_total=' || rank_total,
            score_version,
            CURRENT_TIMESTAMP
        FROM score_snapshot
        WHERE period = '1d' AND score_version = :score_version AND rank_total <= 20
          {date_filter}
        """
    total = 0
    for batch in batches:
        _raise_if_stopped()
        if batch is None:
            date_filter = ""
            stmt = text(sql.format(date_filter=date_filter))
            params = {"score_version": SCORE_VERSION}
        else:
            date_filter = "AND trade_date IN :dates"
            stmt = text(sql.format(date_filter=date_filter)).bindparams(bindparam("dates", expanding=True))
            params = {"score_version": SCORE_VERSION, "dates": batch}
        result = db.execute(stmt, params)
        total += result.rowcount or 0
    return total
