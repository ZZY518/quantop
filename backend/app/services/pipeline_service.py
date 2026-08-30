import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.constants import FACTOR_SET, FACTOR_VERSION, SCORE_VERSION
from app.models.domain import BacktestEquity, BacktestPosition, BacktestRun, FactorValue, MarketBar, ScoreSnapshot, StrategySignal


def recompute_factors(db: Session, period: str = "1d") -> int:
    bars_by_symbol: dict[str, list[MarketBar]] = defaultdict(list)
    for bar in db.scalars(select(MarketBar).where(MarketBar.period == period).order_by(MarketBar.symbol, MarketBar.trade_date)).all():
        bars_by_symbol[bar.symbol].append(bar)

    count = 0
    for symbol, bars in bars_by_symbol.items():
        closes = [Decimal(bar.close) for bar in bars]
        amounts = [Decimal(bar.amount) for bar in bars]
        for idx, bar in enumerate(bars):
            values = {
                "return_1d": _return(closes, idx, 1),
                "return_5d": _return(closes, idx, 5),
                "return_20d": _return(closes, idx, 20),
                "ma5": _mean(closes, idx, 5),
                "ma20": _mean(closes, idx, 20),
                "amount_ma20": _mean(amounts, idx, 20),
                "amount_ratio_20d": _ratio(amounts[idx], _mean_decimal(amounts, idx, 20)),
            }
            key = {
                "symbol": symbol,
                "period": period,
                "trade_date": bar.trade_date,
                "factor_set": FACTOR_SET,
                "factor_version": FACTOR_VERSION,
            }
            row = db.get(FactorValue, key)
            if row is None:
                row = FactorValue(**key, created_at=datetime.utcnow(), updated_at=datetime.utcnow(), values_json="{}")
                db.add(row)
            row.values_json = json.dumps(values, ensure_ascii=False)
            row.updated_at = datetime.utcnow()
            count += 1
    db.commit()
    return count


def recompute_scores(db: Session, period: str = "1d") -> int:
    rows = db.scalars(
        select(FactorValue)
        .where(FactorValue.period == period, FactorValue.factor_set == FACTOR_SET, FactorValue.factor_version == FACTOR_VERSION)
        .order_by(FactorValue.trade_date, FactorValue.symbol)
    ).all()
    grouped: dict = defaultdict(list)
    for row in rows:
        grouped[row.trade_date].append(row)

    count = 0
    for trade_date, factors in grouped.items():
        metrics = [(row, json.loads(row.values_json)) for row in factors]
        ret20 = _rank_map(metrics, "return_20d")
        ret5 = _rank_map(metrics, "return_5d")
        liquidity = _rank_map(metrics, "amount_ratio_20d")
        risk = _rank_map(metrics, "return_1d", reverse=False)
        scored = []
        for row, values in metrics:
            score_trend = ret20.get(row.symbol)
            score_momentum = ret5.get(row.symbol)
            score_liquidity = liquidity.get(row.symbol)
            score_risk = risk.get(row.symbol)
            total = _weighted_total(score_trend, score_momentum, score_liquidity, score_risk)
            scored.append((row, score_trend, score_momentum, score_liquidity, score_risk, total))
        scored.sort(key=lambda item: (item[5] is None, -(item[5] or 0), item[0].symbol))
        for rank, (row, score_trend, score_momentum, score_liquidity, score_risk, total) in enumerate(scored, start=1):
            key = {"symbol": row.symbol, "period": period, "trade_date": trade_date, "score_version": SCORE_VERSION}
            score = db.get(ScoreSnapshot, key)
            if score is None:
                score = ScoreSnapshot(**key, created_at=datetime.utcnow(), updated_at=datetime.utcnow())
                db.add(score)
            score.factor_set = FACTOR_SET
            score.score_trend = _decimal_or_none(score_trend)
            score.score_momentum = _decimal_or_none(score_momentum)
            score.score_liquidity = _decimal_or_none(score_liquidity)
            score.score_risk = _decimal_or_none(score_risk)
            score.total_score = _decimal_or_none(total)
            score.rank_total = rank if total is not None else None
            score.updated_at = datetime.utcnow()
            count += 1
    db.commit()
    return count


def generate_signals(db: Session, strategy: str = "top_score", period: str = "1d", top_n: int = 20) -> int:
    db.execute(delete(StrategySignal).where(StrategySignal.strategy == strategy, StrategySignal.period == period))
    dates = db.scalars(select(ScoreSnapshot.trade_date).where(ScoreSnapshot.period == period).distinct().order_by(ScoreSnapshot.trade_date)).all()
    count = 0
    for trade_date in dates:
        rows = db.scalars(
            select(ScoreSnapshot)
            .where(ScoreSnapshot.period == period, ScoreSnapshot.trade_date == trade_date, ScoreSnapshot.score_version == SCORE_VERSION)
            .order_by(ScoreSnapshot.rank_total.asc())
            .limit(top_n)
        ).all()
        weight = Decimal("1") / Decimal(len(rows)) if rows else None
        for row in rows:
            db.add(
                StrategySignal(
                    strategy=strategy,
                    symbol=row.symbol,
                    period=period,
                    trade_date=trade_date,
                    signal="buy",
                    weight=weight,
                    reason=f"rank_total={row.rank_total}",
                    score_version=SCORE_VERSION,
                    created_at=datetime.utcnow(),
                )
            )
            count += 1
    db.commit()
    return count


def run_backtest(db: Session, strategy: str = "top_score", period: str = "1d") -> int:
    signals = db.scalars(
        select(StrategySignal).where(StrategySignal.strategy == strategy, StrategySignal.period == period).order_by(StrategySignal.trade_date)
    ).all()
    if not signals:
        run = BacktestRun(strategy=strategy, period=period, status="failed", metrics_json='{"error":"no signals"}', created_at=datetime.utcnow())
        db.add(run)
        db.commit()
        return run.id

    dates = sorted({signal.trade_date for signal in signals})
    equity = Decimal("1")
    run = BacktestRun(
        strategy=strategy,
        period=period,
        start_date=dates[0],
        end_date=dates[-1],
        status="succeeded",
        metrics_json="{}",
        created_at=datetime.utcnow(),
    )
    db.add(run)
    db.flush()

    signal_by_date = defaultdict(list)
    for signal in signals:
        signal_by_date[signal.trade_date].append(signal)

    for trade_date in dates:
        day_return = Decimal("0")
        selected = signal_by_date[trade_date]
        for signal in selected:
            bar = db.get(MarketBar, {"symbol": signal.symbol, "period": period, "trade_date": trade_date, "adjust": "qfq"})
            if bar and bar.pct_chg is not None:
                day_return += Decimal(bar.pct_chg) / Decimal("100") * Decimal(signal.weight or 0)
            db.add(BacktestPosition(run_id=run.id, symbol=signal.symbol, trade_date=trade_date, weight=Decimal(signal.weight or 0)))
        equity = equity * (Decimal("1") + day_return)
        db.add(BacktestEquity(run_id=run.id, trade_date=trade_date, equity=equity, daily_return=day_return))

    run.metrics_json = json.dumps({"total_return": float(equity - Decimal("1")), "bars": len(dates)}, ensure_ascii=False)
    db.commit()
    return run.id


def run_research_pipeline(db: Session) -> dict:
    factors = recompute_factors(db)
    scores = recompute_scores(db)
    signals = generate_signals(db)
    backtest_id = run_backtest(db)
    return {"factors": factors, "scores": scores, "signals": signals, "backtest_id": backtest_id}


def _return(values: list[Decimal], idx: int, window: int) -> float | None:
    if idx < window or values[idx - window] == 0:
        return None
    return float((values[idx] / values[idx - window] - Decimal("1")) * Decimal("100"))


def _mean(values: list[Decimal], idx: int, window: int) -> float | None:
    value = _mean_decimal(values, idx, window)
    return float(value) if value is not None else None


def _mean_decimal(values: list[Decimal], idx: int, window: int) -> Decimal | None:
    start = idx - window + 1
    if start < 0:
        return None
    return sum(values[start : idx + 1]) / Decimal(window)


def _ratio(value: Decimal, base: Decimal | None) -> float | None:
    if base is None or base == 0:
        return None
    return float(value / base)


def _rank_map(metrics: list[tuple[FactorValue, dict]], name: str, reverse: bool = True) -> dict[str, float]:
    values = [(row.symbol, values.get(name)) for row, values in metrics if values.get(name) is not None]
    values.sort(key=lambda item: item[1], reverse=reverse)
    if not values:
        return {}
    size = max(1, len(values) - 1)
    return {symbol: 100 * (1 - idx / size) for idx, (symbol, _) in enumerate(values)}


def _weighted_total(*scores: float | None) -> float | None:
    if any(score is None for score in scores):
        return None
    trend, momentum, liquidity, risk = scores
    return trend * 0.4 + momentum * 0.3 + liquidity * 0.2 + risk * 0.1


def _decimal_or_none(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(round(value, 4)))
