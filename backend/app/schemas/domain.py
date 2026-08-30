from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str
    market: str
    exchange: str
    industry: str | None
    list_date: date | None
    status: str
    created_at: datetime
    updated_at: datetime


class MarketBarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    period: str
    trade_date: date
    adjust: str
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    pre_close: Decimal | None
    change_amount: Decimal | None
    pct_chg: Decimal | None
    volume: Decimal
    amount: Decimal
    source: str
    data_status: str
    name: str | None = None


class FactorValueRead(BaseModel):
    symbol: str
    period: str
    trade_date: date
    factor_set: str
    factor_version: str
    values: dict[str, Any]


class ScoreRankRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    name: str | None = None
    period: str
    trade_date: date
    score_version: str
    factor_set: str
    score_trend: Decimal | None
    score_momentum: Decimal | None
    score_liquidity: Decimal | None
    score_risk: Decimal | None
    total_score: Decimal | None
    rank_total: int | None


class StrategySignalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy: str
    symbol: str
    name: str | None = None
    period: str
    trade_date: date
    signal: str
    weight: Decimal | None
    reason: str | None
    score_version: str
    created_at: datetime


class BacktestEquityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    trade_date: date
    equity: Decimal
    daily_return: Decimal | None


class BacktestPositionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    trade_date: date
    weight: Decimal


class BacktestRunRead(BaseModel):
    id: int
    strategy: str
    period: str
    start_date: date | None
    end_date: date | None
    status: str
    metrics: dict[str, Any]
    created_at: datetime
    equity: list[BacktestEquityRead] = []
    positions: list[BacktestPositionRead] = []


class JobCreate(BaseModel):
    type: str
    payload: dict[str, Any] = {}


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    status: str
    progress_total: int
    progress_done: int
    progress_message: str | None
    error_message: str | None
    attempts: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    updated_at: datetime
