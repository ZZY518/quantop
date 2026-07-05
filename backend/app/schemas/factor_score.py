from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class FactorScoreBarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    period: str
    trade_date: date
    score_version: str
    score_trend: Decimal | None
    score_momentum: Decimal | None
    score_liquidity: Decimal | None
    score_risk: Decimal | None
    total_score: Decimal | None
    rank_total: int | None
    created_at: datetime
    updated_at: datetime


class FactorScoreRankRead(FactorScoreBarRead):
    name: str | None = None
