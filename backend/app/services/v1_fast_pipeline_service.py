import json
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.constants import FACTOR_SET, FACTOR_VERSION, SCORE_VERSION
from app.factors.calculator import calculate_factors
from app.models.v1 import FactorValue, MarketBar
from app.services.factor_cache_service import clear_factor_analysis_cache

FACTOR_PERIODS = ("1d", "1w", "1m")


def run_fast_pipeline(db: Session) -> dict:
    factors = recompute_factors_fast(db)
    scores = recompute_scores_fast(db)
    signals = generate_signals_fast(db)
    db.commit()
    clear_factor_analysis_cache()
    return {"factors": factors, "scores": scores, "signals": signals}


def recompute_factors_fast(db: Session) -> int:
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
    total = 0
    now = datetime.utcnow()
    for symbol, period in pairs:
        bars = db.query(MarketBar).filter(
            MarketBar.symbol == symbol,
            MarketBar.period == period,
            MarketBar.adjust == "qfq",
        ).order_by(MarketBar.trade_date).all()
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


def recompute_scores_fast(db: Session) -> int:
    db.execute(
        text("DELETE FROM score_snapshot WHERE score_version = :score_version"),
        {"score_version": SCORE_VERSION},
    )
    result = db.execute(
        text(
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
                CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP
            FROM ranked
            """
        ),
        {"factor_set": FACTOR_SET, "factor_version": FACTOR_VERSION, "score_version": SCORE_VERSION},
    )
    return result.rowcount or 0


def generate_signals_fast(db: Session) -> int:
    db.execute(text("DELETE FROM strategy_signal WHERE strategy = 'top_score' AND period = '1d'"))
    result = db.execute(
        text(
            """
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
            """
        ),
        {"score_version": SCORE_VERSION},
    )
    return result.rowcount or 0
