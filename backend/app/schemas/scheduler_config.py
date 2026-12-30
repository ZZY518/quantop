import json
from datetime import datetime

from apscheduler.triggers.cron import CronTrigger
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.scheduler_config import SUPPORTED_TASK_TYPES


def _validate_cron(value: str) -> str:
    """Validate at the API boundary, before a bad row can block a later restart."""
    expression = value.strip()
    try:
        CronTrigger.from_crontab(expression)
    except (TypeError, ValueError) as exc:
        raise ValueError("cron must be a valid 5-field expression, e.g. '0 18 * * 1-5'") from exc
    return expression


class SchedulerConfigCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    task_type: str
    cron: str = "0 18 * * 1-5"
    enabled: bool = True
    payload_json: dict = Field(default_factory=dict)
    description: str | None = None

    @field_validator("cron")
    @classmethod
    def _check_cron(cls, value: str) -> str:
        return _validate_cron(value)

    def validate_task_type(self) -> None:
        if self.task_type not in SUPPORTED_TASK_TYPES:
            raise ValueError(f"unsupported task_type: {self.task_type}")


class SchedulerConfigUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    cron: str | None = None
    enabled: bool | None = None
    payload_json: dict | None = None
    description: str | None = None

    @field_validator("cron")
    @classmethod
    def _check_cron(cls, value: str | None) -> str | None:
        return _validate_cron(value) if value is not None else None


class SchedulerConfigRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    task_type: str
    cron: str
    enabled: bool
    payload_json: dict | str
    description: str | None
    last_run_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_validator("payload_json", mode="before")
    @classmethod
    def _parse_payload(cls, value) -> dict:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (ValueError, TypeError):
                return {}
        return value or {}
