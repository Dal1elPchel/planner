from datetime import datetime, time

from pydantic import BaseModel, ConfigDict, Field


class MeUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    morning_time: time | None = None
    evening_time: time | None = None
    task_reminders_enabled: bool | None = None
    morning_reminders_enabled: bool | None = None
    evening_reminders_enabled: bool | None = None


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
