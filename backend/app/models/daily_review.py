from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DailyReviewDay(Base):
    """一天一页的交易复盘：逻辑讲解原文 + 交割单/持仓/收益原图。"""

    __tablename__ = "daily_review_day"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    weekday: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    image_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logic_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    image_only_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )


class DailyReviewItem(Base):
    """按截图修改时间排序的一条内容：kind=logic 逻辑讲解文字；kind=image 直接贴原图。"""

    __tablename__ = "daily_review_item"
    __table_args__ = (UniqueConstraint("day_id", "position", name="uq_daily_review_item_pos"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    day_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("daily_review_day.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    order_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="logic")
    title: Mapped[str | None] = mapped_column(String(512))
    published_time: Mapped[str | None] = mapped_column(String(16))
    category: Mapped[str | None] = mapped_column(String(128))
    paragraphs_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    notes_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


class DailyReviewImage(Base):
    """当日源截图（按修改时间编号），文件在 data/reviews/images 下。"""

    __tablename__ = "daily_review_image"
    __table_args__ = (UniqueConstraint("day_id", "order_no", name="uq_daily_review_image_order"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    day_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("daily_review_day.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("daily_review_item.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_no: Mapped[int] = mapped_column(Integer, nullable=False)
    filename: Mapped[str] = mapped_column(String(256), nullable=False)
    original_name: Mapped[str] = mapped_column(String(128), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(128))
    times_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    source_mtime: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
