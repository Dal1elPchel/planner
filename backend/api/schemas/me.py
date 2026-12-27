from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.api.schemas.common import PatchModel


class MeUpdateRequest(PatchModel):
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    morning_time: time | None = None
    evening_time: time | None = None
    task_reminders_enabled: bool | None = Field(default=None, strict=True)
    morning_reminders_enabled: bool | None = Field(default=None, strict=True)
    evening_reminders_enabled: bool | None = Field(default=None, strict=True)

    @field_validator("morning_time", "evening_time")
    @classmethod
    def local_clock(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("Use local clock time")
        return value


class MeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    tg_id: int
    username: str | None
    first_name: str | None
    language_code: str | None
    timezone: str
    morning_time: time
    evening_time: time
    task_reminders_enabled: bool
    morning_reminders_enabled: bool
    evening_reminders_enabled: bool
    created_at: datetime
    updated_at: datetime
