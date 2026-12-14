from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Integer,
    Numeric,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SectorFundBoard(Base):
    """板块字典（腾讯 pt 代码空间：行业 / 概念 / 地区）。"""

    __tablename__ = "sector_fund_board"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    board_code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True, index=True)
    board_name: Mapped[str] = mapped_column(String(64), nullable=False)
    board_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="tencent")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )


class SectorFundMinute(Base):
    """板块分钟级资金流（主力 = 超大单 + 大单，单位：元）。"""

    __tablename__ = "sector_fund_minute"
    __table_args__ = (
        UniqueConstraint("board_code", "trade_date", "minute", name="uq_sector_fund_minute_slot"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    board_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    board_name: Mapped[str] = mapped_column(String(64), nullable=False)
    board_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    minute: Mapped[time] = mapped_column(Time, nullable=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    pct_change: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    main_net: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    super_net: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    big_net: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    normal_net: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    small_net: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    main_in: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    main_out: Mapped[Decimal | None] = mapped_column(Numeric(24, 4))
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="tencent")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    __mapper_args__ = {"eager_defaults": True}


class SectorFundHotBoard(Base):
    """当日人气板块快照：东财个股人气榜 Top100 聚合到腾讯板块（按命中家数排序）。"""

    __tablename__ = "sector_fund_hot_board"
    __table_args__ = (
        UniqueConstraint("trade_date", "session", "rank", name="uq_sector_fund_hot_board_slot"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    session: Mapped[str] = mapped_column(String(8), nullable=False, default="pm")
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    board_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    board_name: Mapped[str] = mapped_column(String(64), nullable=False)
    board_type: Mapped[str] = mapped_column(String(16), nullable=False, default="concept")
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
