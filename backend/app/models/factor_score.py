from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCORE_VERSION
from app.core.database import Base


class FactorScoreBar(Base):
    __tablename__ = "factor_score_bar"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    period: Mapped[str] = mapped_column(String(16), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    score_version: Mapped[str] = mapped_column(String(32), primary_key=True, default=SCORE_VERSION)
    score_trend: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    score_momentum: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    score_liquidity: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    score_risk: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    total_score: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), index=True)
    rank_total: Mapped[int | None] = mapped_column(Integer, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
