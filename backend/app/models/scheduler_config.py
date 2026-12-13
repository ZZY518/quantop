from datetime import datetime
from typing import Literal

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class SchedulerConfig(Base):
    __tablename__ = "scheduler_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cron: Mapped[str] = mapped_column(String(64), nullable=False, default="0 18 * * 1-5")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    description: Mapped[str | None] = mapped_column(String(255))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )


SUPPORTED_TASK_TYPES: dict[str, Literal["sync", "rebuild_factors", "new_high_video", "inst_video"]] = {
    "sync": "sync",
    "rebuild_factors": "rebuild_factors",
    "new_high_video": "new_high_video",
    "inst_video": "inst_video",
}
