import json
from datetime import date

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.constants import FACTOR_SET, FACTOR_VERSION, SCORE_VERSION
from app.services.factor_cache_service import (
    get_hot_trend_candidates_cache,
    get_hot_trend_scored_candidates_cache,
    get_ma5_pullback_backtest_cache,
    set_hot_trend_candidates_cache,
    set_hot_trend_scored_candidates_cache,
    set_ma5_pullback_backtest_cache,
)
from app.services.hot_rank_service import hot_rank
from app.models.domain import (
    Asset,
    BacktestEquity,
    BacktestPosition,
    BacktestRun,
    FactorValue,
    Job,
    MarketBar,
    ScoreSnapshot,
    StrategySignal,
)


def list_assets(db: Session) -> list[Asset]:
    return db.scalars(select(Asset).order_by(Asset.symbol)).all()


def get_asset(db: Session, symbol: str) -> Asset | None:
    return db.get(Asset, symbol)


def list_bars(
    db: Session,
    symbol: str,
    period: str,
    limit: int,
    adjust: str = "qfq",
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[MarketBar]:
    query = select(MarketBar).where(
        MarketBar.symbol == symbol,
        MarketBar.period == period,
        MarketBar.adjust == adjust,
    )
    if start_date is not None:
        query = query.where(MarketBar.trade_date >= start_date)
    if end_date is not None:
        query = query.where(MarketBar.trade_date <= end_date)
    rows = db.scalars(query.order_by(MarketBar.trade_date.desc()).limit(limit)).all()
    return list(reversed(rows))


def list_quotes(db: Session, trade_date: date | None, period: str, limit: int, adjust: str = "qfq") -> list[dict]:
    if trade_date is None:
        trade_date = db.scalar(select(func.max(MarketBar.trade_date)).where(MarketBar.period == period, MarketBar.adjust == adjust))
    if trade_date is None:
        return []
    rows = db.execute(
        select(MarketBar, Asset.name)
        .join(Asset, Asset.symbol == MarketBar.symbol, isouter=True)
        .where(MarketBar.trade_date == trade_date, MarketBar.period == period, MarketBar.adjust == adjust)
        .order_by(desc(MarketBar.amount), MarketBar.symbol)
        .limit(limit)
    ).all()
    return [{**_model_dict(bar), "name": name} for bar, name in rows]


def list_factor_series(
    db: Session,
    symbol: str,
    period: str,
    factor_set: str,
    factor_version: str,
    limit: int,
) -> list[dict]:
    rows = db.scalars(
        select(FactorValue)
        .where(
            FactorValue.symbol == symbol,
            FactorValue.period == period,
            FactorValue.factor_set == factor_set,
            FactorValue.factor_version == factor_version,
        )
        .order_by(FactorValue.trade_date.desc())
        .limit(limit)
    ).all()
    return [
        {
            "symbol": row.symbol,
            "period": row.period,
            "trade_date": row.trade_date,
            "factor_set": row.factor_set,
            "factor_version": row.factor_version,
            "values": json.loads(row.values_json),
        }
        for row in reversed(rows)
    ]


def list_score_rank(
    db: Session,
    period: str,
    trade_date: date | None,
    score_version: str,
    limit: int,
) -> list[dict]:
    if trade_date is None:
        trade_date = db.scalar(
            select(func.max(ScoreSnapshot.trade_date))
            .where(ScoreSnapshot.period == period, ScoreSnapshot.score_version == score_version)
        )
    if trade_date is None:
        return []
    rows = db.execute(
        select(ScoreSnapshot, Asset.name)
        .join(Asset, Asset.symbol == ScoreSnapshot.symbol, isouter=True)
        .where(
            ScoreSnapshot.period == period,
            ScoreSnapshot.trade_date == trade_date,
            ScoreSnapshot.score_version == score_version,
        )
        .order_by(ScoreSnapshot.rank_total.asc(), desc(ScoreSnapshot.total_score), ScoreSnapshot.symbol)
        .limit(limit)
    ).all()
    return [{**_model_dict(score), "name": name} for score, name in rows]


def list_hot_trend_candidates(db: Session, amount_limit: int = 100, hot_limit: int = 100) -> list[dict]:
    cached = get_hot_trend_candidates_cache(amount_limit, hot_limit)
    if cached is not None:
        return cached

    trade_date = db.scalar(select(func.max(MarketBar.trade_date)).where(MarketBar.period == "1d", MarketBar.adjust == "qfq"))
    if trade_date is None:
        return set_hot_trend_candidates_cache(amount_limit, hot_limit, [])

    amount_rows = db.execute(
        select(MarketBar, Asset.name)
        .join(Asset, Asset.symbol == MarketBar.symbol, isouter=True)
        .where(MarketBar.trade_date == trade_date, MarketBar.period == "1d", MarketBar.adjust == "qfq")
        .order_by(desc(MarketBar.amount), MarketBar.symbol)
        .limit(amount_limit)
    ).all()
    if not amount_rows:
        return set_hot_trend_candidates_cache(amount_limit, hot_limit, [])

    amount_rank = {bar.symbol: index for index, (bar, _) in enumerate(amount_rows, start=1)}
    amount_by_symbol = {bar.symbol: (bar, name) for bar, name in amount_rows}
    hot_rows = hot_rank(hot_limit, db=db)
    hot_by_symbol = {row["symbol"]: row for row in hot_rows}
    symbols = [symbol for symbol in amount_rank if symbol in hot_by_symbol]
    if not symbols:
        return set_hot_trend_candidates_cache(amount_limit, hot_limit, [])

    factor_rows = db.scalars(
        select(FactorValue).where(
            FactorValue.symbol.in_(symbols),
            FactorValue.period == "1d",
            FactorValue.trade_date == trade_date,
            FactorValue.factor_set == FACTOR_SET,
            FactorValue.factor_version == FACTOR_VERSION,
        )
    ).all()
    factors_by_symbol = {row.symbol: json.loads(row.values_json) for row in factor_rows}
    scores = db.scalars(
        select(ScoreSnapshot).where(
            ScoreSnapshot.symbol.in_(symbols),
            ScoreSnapshot.period == "1d",
            ScoreSnapshot.trade_date == trade_date,
            ScoreSnapshot.score_version == SCORE_VERSION,
        )
    ).all()
    scores_by_symbol = {row.symbol: row for row in scores}

    result = []
    for symbol in symbols:
        bar, name = amount_by_symbol[symbol]
        values = factors_by_symbol.get(symbol, {})
        ma5 = values.get("ma5")
        ma10 = values.get("ma10")
        ma20 = values.get("ma20")
        ma60 = values.get("ma60")
        ma20_slope = values.get("ma20_slope")
        ma60_slope = values.get("ma60_slope")
        if None in (ma5, ma10, ma20, ma60, ma20_slope, ma60_slope):
            continue
        ma5_spread = float(ma5) / float(ma20) - 1 if float(ma20) else None
        ma20_spread = float(ma20) / float(ma60) - 1 if float(ma60) else None
        if ma5_spread is None or ma20_spread is None:
            continue
        if not (
            float(bar.close) > float(ma20)
            and float(ma5) > float(ma20)
            and float(ma10) > float(ma20)
            and float(ma20) > float(ma60)
            and float(ma20_slope) > 0
            and float(ma60_slope) >= -0.005
            and ma5_spread > 0.01
            and ma20_spread > 0.02
        ):
            continue

        hot = hot_by_symbol[symbol]
        score = scores_by_symbol.get(symbol)
        result.append(
            {
                "symbol": symbol,
                "name": name or hot.get("name"),
                "trade_date": trade_date,
                "amount_rank": amount_rank[symbol],
                "hot_rank": hot.get("rank"),
                "close": bar.close,
                "pct_chg": bar.pct_chg,
                "amount": bar.amount,
                "ma5": ma5,
                "ma10": ma10,
                "ma20": ma20,
                "ma60": ma60,
                "ma20_slope": ma20_slope,
                "ma60_slope": ma60_slope,
                "ma5_spread": ma5_spread,
                "ma20_spread": ma20_spread,
                "return_20d": values.get("return_20d"),
                "score_trend": score.score_trend if score else None,
                "total_score": score.total_score if score else None,
                "rank_total": score.rank_total if score else None,
            }
        )
    result.sort(key=lambda row: (row["hot_rank"] or 9999, row["amount_rank"], row["symbol"]))
    return set_hot_trend_candidates_cache(amount_limit, hot_limit, result)


def list_hot_trend_scored_candidates(
    db: Session,
    amount_limit: int = 100,
    hot_limit: int = 100,
    limit: int = 30,
) -> list[dict]:
    cached = get_hot_trend_scored_candidates_cache(amount_limit, hot_limit, limit)
    if cached is not None:
        return cached

    trade_date = db.scalar(select(func.max(MarketBar.trade_date)).where(MarketBar.period == "1d", MarketBar.adjust == "qfq"))
    if trade_date is None:
        return set_hot_trend_scored_candidates_cache(amount_limit, hot_limit, limit, [])

    amount_rows = db.execute(
        select(MarketBar, Asset.name)
        .join(Asset, Asset.symbol == MarketBar.symbol, isouter=True)
        .where(MarketBar.trade_date == trade_date, MarketBar.period == "1d", MarketBar.adjust == "qfq")
        .order_by(desc(MarketBar.amount), MarketBar.symbol)
        .limit(amount_limit)
    ).all()
    if not amount_rows:
        return set_hot_trend_scored_candidates_cache(amount_limit, hot_limit, limit, [])

    amount_rank = {bar.symbol: index for index, (bar, _) in enumerate(amount_rows, start=1)}
    amount_by_symbol = {bar.symbol: (bar, name) for bar, name in amount_rows}
    hot_rows = hot_rank(hot_limit, db=db)
    hot_by_symbol = {row["symbol"]: row for row in hot_rows}
    symbols = [symbol for symbol in amount_rank if symbol in hot_by_symbol]
    if not symbols:
        return set_hot_trend_scored_candidates_cache(amount_limit, hot_limit, limit, [])

    factor_rows = db.scalars(
        select(FactorValue).where(
            FactorValue.symbol.in_(symbols),
            FactorValue.period == "1d",
            FactorValue.trade_date == trade_date,
            FactorValue.factor_set == FACTOR_SET,
            FactorValue.factor_version == FACTOR_VERSION,
        )
    ).all()
    factors_by_symbol = {row.symbol: json.loads(row.values_json) for row in factor_rows}
    scores = db.scalars(
        select(ScoreSnapshot).where(
            ScoreSnapshot.symbol.in_(symbols),
            ScoreSnapshot.period == "1d",
            ScoreSnapshot.trade_date == trade_date,
            ScoreSnapshot.score_version == SCORE_VERSION,
        )
    ).all()
    scores_by_symbol = {row.symbol: row for row in scores}

    result = []
    for symbol in symbols:
        bar, name = amount_by_symbol[symbol]
        values = factors_by_symbol.get(symbol, {})
        ma5 = _float_or_none(values.get("ma5"))
        ma10 = _float_or_none(values.get("ma10"))
        ma20 = _float_or_none(values.get("ma20"))
        ma60 = _float_or_none(values.get("ma60"))
        ma20_slope = _float_or_none(values.get("ma20_slope"))
        ma60_slope = _float_or_none(values.get("ma60_slope"))
        if None in (ma5, ma10, ma20, ma60, ma20_slope, ma60_slope) or ma20 == 0 or ma60 == 0:
            continue
        if not (float(bar.close) > ma20 and ma20 > ma60 and ma20_slope > 0):
            continue

        ma5_spread = ma5 / ma20 - 1
        ma10_spread = ma10 / ma20 - 1
        ma20_spread = ma20 / ma60 - 1
        price_ma20_spread = float(bar.close) / ma20 - 1
        high_60d_dist = _float_or_none(values.get("high_60d_dist"))
        amount_ratio_20d = _float_or_none(values.get("amount_ratio_20d"))
        trend_score = (
            _range_score(ma5_spread, low=-0.02, high=0.04) * 0.15
            + _range_score(ma10_spread, low=-0.02, high=0.04) * 0.10
            + _range_score(ma20_spread, low=0.0, high=0.08) * 0.20
            + _range_score(ma20_slope, low=0.0, high=0.05) * 0.20
            + _range_score(ma60_slope, low=-0.01, high=0.03) * 0.10
            + _range_score(high_60d_dist, low=-0.20, high=0.0) * 0.10
            + _range_score(amount_ratio_20d, low=0.8, high=2.0) * 0.10
            - _range_score(price_ma20_spread, low=0.12, high=0.25) * 0.05
        )
        score = scores_by_symbol.get(symbol)
        hot = hot_by_symbol[symbol]
        result.append(
            {
                "symbol": symbol,
                "name": name or hot.get("name"),
                "trade_date": trade_date,
                "amount_rank": amount_rank[symbol],
                "hot_rank": hot.get("rank"),
                "close": bar.close,
                "pct_chg": bar.pct_chg,
                "amount": bar.amount,
                "ma5": ma5,
                "ma10": ma10,
                "ma20": ma20,
                "ma60": ma60,
                "ma20_slope": ma20_slope,
                "ma60_slope": ma60_slope,
                "ma5_spread": ma5_spread,
                "ma10_spread": ma10_spread,
                "ma20_spread": ma20_spread,
                "price_ma20_spread": price_ma20_spread,
                "high_60d_dist": high_60d_dist,
                "amount_ratio_20d": amount_ratio_20d,
                "return_20d": values.get("return_20d"),
                "trend_score": round(max(0, min(100, trend_score)), 6),
                "score_trend": score.score_trend if score else None,
                "total_score": score.total_score if score else None,
                "rank_total": score.rank_total if score else None,
            }
        )

    result.sort(key=lambda row: (-float(row["trend_score"] or 0), row["hot_rank"] or 9999, row["amount_rank"], row["symbol"]))
    return set_hot_trend_scored_candidates_cache(amount_limit, hot_limit, limit, result[:limit])


def ma5_pullback_backtest(
    db: Session,
    amount_limit: int = 100,
    hot_limit: int = 100,
    hold_days: int = 5,
    recent_limit: int = 50,
    lookback_days: int = 500,
) -> dict:
    cached = get_ma5_pullback_backtest_cache(amount_limit, hot_limit, hold_days, recent_limit, lookback_days)
    if cached is not None:
        return cached

    candidate_symbols = {row["symbol"] for row in list_hot_trend_candidates(db, amount_limit=amount_limit, hot_limit=hot_limit)}
    if not candidate_symbols:
        result = _empty_ma5_backtest(amount_limit, hot_limit, hold_days, lookback_days)
        return set_ma5_pullback_backtest_cache(amount_limit, hot_limit, hold_days, recent_limit, lookback_days, result)

    trade_dates = list(
        reversed(
            db.scalars(
                select(MarketBar.trade_date)
                .where(MarketBar.period == "1d", MarketBar.adjust == "qfq")
                .distinct()
                .order_by(MarketBar.trade_date.desc())
                .limit(lookback_days + hold_days)
            ).all()
        )
    )
    if not trade_dates:
        result = _empty_ma5_backtest(amount_limit, hot_limit, hold_days, lookback_days)
        return set_ma5_pullback_backtest_cache(amount_limit, hot_limit, hold_days, recent_limit, lookback_days, result)

    rows = db.execute(
        select(MarketBar, Asset.name)
        .join(Asset, Asset.symbol == MarketBar.symbol, isouter=True)
        .where(
            MarketBar.symbol.in_(candidate_symbols),
            MarketBar.period == "1d",
            MarketBar.adjust == "qfq",
            MarketBar.trade_date.in_(trade_dates),
        )
        .order_by(MarketBar.symbol, MarketBar.trade_date)
    ).all()
    if not rows:
        result = _empty_ma5_backtest(amount_limit, hot_limit, hold_days, lookback_days)
        return set_ma5_pullback_backtest_cache(amount_limit, hot_limit, hold_days, recent_limit, lookback_days, result)

    factors = db.scalars(
        select(FactorValue).where(
            FactorValue.period == "1d",
            FactorValue.factor_set == FACTOR_SET,
            FactorValue.factor_version == FACTOR_VERSION,
            FactorValue.symbol.in_(candidate_symbols),
            FactorValue.trade_date.in_(trade_dates),
        )
    ).all()
    factor_by_key = {(row.symbol, row.trade_date): json.loads(row.values_json) for row in factors}

    bars_by_symbol: dict[str, list[tuple[MarketBar, str | None]]] = {}
    bars_by_date: dict[date, list[MarketBar]] = {}
    for bar, name in rows:
        bars_by_symbol.setdefault(bar.symbol, []).append((bar, name))
        bars_by_date.setdefault(bar.trade_date, []).append(bar)

    amount_rank: dict[tuple[str, date], int] = {}
    for trade_date, bars in bars_by_date.items():
        ranked = sorted(bars, key=lambda bar: (float(bar.amount or 0), bar.symbol), reverse=True)
        for rank, bar in enumerate(ranked, start=1):
            amount_rank[(bar.symbol, trade_date)] = rank

    trades = []
    for symbol, symbol_rows in bars_by_symbol.items():
        for index in range(0, len(symbol_rows) - hold_days):
            bar, name = symbol_rows[index]
            rank = amount_rank.get((symbol, bar.trade_date))
            if rank is None or rank > amount_limit:
                continue
            values = factor_by_key.get((symbol, bar.trade_date), {})
            if not _is_loose_uptrend(bar, values):
                continue
            ma5 = _float_or_none(values.get("ma5"))
            if ma5 is None or not (float(bar.low) <= ma5 <= float(bar.high)):
                continue
            exit_bar = symbol_rows[index + hold_days][0]
            return_5d = float(exit_bar.close) / ma5 - 1
            trades.append(
                {
                    "symbol": symbol,
                    "name": name,
                    "trade_date": bar.trade_date,
                    "exit_date": exit_bar.trade_date,
                    "amount_rank": rank,
                    "buy_price": ma5,
                    "exit_price": float(exit_bar.close),
                    "return_5d": return_5d,
                    "close": float(bar.close),
                    "ma5": ma5,
                    "ma20": values.get("ma20"),
                    "ma20_slope": values.get("ma20_slope"),
                }
            )

    if not trades:
        result = _empty_ma5_backtest(amount_limit, hot_limit, hold_days, lookback_days)
        return set_ma5_pullback_backtest_cache(amount_limit, hot_limit, hold_days, recent_limit, lookback_days, result)

    returns = [trade["return_5d"] for trade in trades]
    recent_trades = sorted(trades, key=lambda row: (row["trade_date"], row["symbol"]), reverse=True)[:recent_limit]
    result = {
        "hold_days": hold_days,
        "amount_limit": amount_limit,
        "hot_limit": hot_limit,
        "lookback_days": lookback_days,
        "candidate_count": len(candidate_symbols),
        "trade_count": len(trades),
        "win_rate": sum(1 for value in returns if value > 0) / len(returns),
        "avg_return_5d": sum(returns) / len(returns),
        "best_return_5d": max(returns),
        "worst_return_5d": min(returns),
        "latest_trade_date": max(trade["trade_date"] for trade in trades),
        "recent_trades": recent_trades,
    }
    return set_ma5_pullback_backtest_cache(amount_limit, hot_limit, hold_days, recent_limit, lookback_days, result)


def list_signals(db: Session, strategy: str, trade_date: date | None, limit: int) -> list[dict]:
    stmt = select(StrategySignal, Asset.name).join(Asset, Asset.symbol == StrategySignal.symbol, isouter=True)
    if strategy:
        stmt = stmt.where(StrategySignal.strategy == strategy)
    if trade_date is not None:
        stmt = stmt.where(StrategySignal.trade_date == trade_date)
    stmt = stmt.order_by(StrategySignal.trade_date.desc(), StrategySignal.id.desc()).limit(limit)
    return [{**_model_dict(signal), "name": name} for signal, name in db.execute(stmt).all()]


def get_backtest(db: Session, run_id: int) -> dict | None:
    run = db.get(BacktestRun, run_id)
    if run is None:
        return None
    equity = db.scalars(select(BacktestEquity).where(BacktestEquity.run_id == run_id).order_by(BacktestEquity.trade_date)).all()
    positions = db.scalars(
        select(BacktestPosition).where(BacktestPosition.run_id == run_id).order_by(BacktestPosition.trade_date, BacktestPosition.symbol)
    ).all()
    return {
        **_model_dict(run),
        "metrics": json.loads(run.metrics_json or "{}"),
        "equity": equity,
        "positions": positions,
    }


def list_jobs(db: Session, limit: int) -> list[Job]:
    return db.scalars(select(Job).order_by(Job.created_at.desc()).limit(limit)).all()


def _model_dict(obj) -> dict:
    return {column.name: getattr(obj, column.name) for column in obj.__table__.columns}


def _is_loose_uptrend(bar: MarketBar, values: dict) -> bool:
    ma5 = _float_or_none(values.get("ma5"))
    ma10 = _float_or_none(values.get("ma10"))
    ma20 = _float_or_none(values.get("ma20"))
    ma60 = _float_or_none(values.get("ma60"))
    ma20_slope = _float_or_none(values.get("ma20_slope"))
    ma60_slope = _float_or_none(values.get("ma60_slope"))
    if None in (ma5, ma10, ma20, ma60, ma20_slope, ma60_slope):
        return False
    if ma20 == 0 or ma60 == 0:
        return False
    return (
        float(bar.close) > ma20
        and ma5 > ma20
        and ma10 > ma20
        and ma20 > ma60
        and ma20_slope > 0
        and ma60_slope >= -0.005
        and ma5 / ma20 - 1 > 0.01
        and ma20 / ma60 - 1 > 0.02
    )


def _float_or_none(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _range_score(value, low: float, high: float) -> float:
    numeric = _float_or_none(value)
    if numeric is None:
        return 50.0
    if high == low:
        return 50.0
    return max(0.0, min(100.0, (numeric - low) / (high - low) * 100))


def _empty_ma5_backtest(amount_limit: int, hot_limit: int, hold_days: int, lookback_days: int) -> dict:
    return {
        "hold_days": hold_days,
        "amount_limit": amount_limit,
        "hot_limit": hot_limit,
        "lookback_days": lookback_days,
        "candidate_count": 0,
        "trade_count": 0,
        "win_rate": None,
        "avg_return_5d": None,
        "best_return_5d": None,
        "worst_return_5d": None,
        "latest_trade_date": None,
        "recent_trades": [],
    }
