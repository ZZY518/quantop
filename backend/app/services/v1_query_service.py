import json
from datetime import date

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.v1 import (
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


def list_bars(db: Session, symbol: str, period: str, limit: int, adjust: str = "qfq") -> list[MarketBar]:
    rows = db.scalars(
        select(MarketBar)
        .where(MarketBar.symbol == symbol, MarketBar.period == period, MarketBar.adjust == adjust)
        .order_by(MarketBar.trade_date.desc())
        .limit(limit)
    ).all()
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
