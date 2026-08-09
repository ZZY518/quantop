from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SectorFundFlowBatch(Base):
    __tablename__ = "sector_fund_flow_batch"
    __table_args__ = (
        UniqueConstraint(
            "sector_type",
            "window",
            "trade_date",
            "captured_at",
            name="uq_sector_fund_flow_batch_slot",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sector_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    window: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="eastmoney")
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)


class SectorFundFlowItem(Base):
    __tablename__ = "sector_fund_flow_item"
    __table_args__ = (
        UniqueConstraint("batch_id", "sector_code", name="uq_sector_fund_flow_item_batch_sector"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("sector_fund_flow_batch.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    sector_code: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    sector_name: Mapped[str] = mapped_column(String(128), nullable=False)
    pct_change: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    main_net_inflow: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), index=True)
    main_net_ratio: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    top_stock_name: Mapped[str | None] = mapped_column(String(128))
    top_stock_code: Mapped[str | None] = mapped_column(String(32))
