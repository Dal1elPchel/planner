from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from backend.api.schemas.common import InputModel, PatchModel
from backend.core.models import HabitPeriod


class HabitCreateRequest(InputModel):
    title: str = Field(min_length=1, max_length=100)
    target: int = Field(strict=True, ge=1, le=366)
    period: HabitPeriod
    color: str = Field(default="#6C63FF", pattern=r"^#[0-9A-Fa-f]{6}$")


class HabitUpdateRequest(PatchModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    target: int | None = Field(default=None, strict=True, ge=1, le=366)
    period: HabitPeriod | None = None
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    archived: bool | None = Field(default=None, strict=True)


class HabitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    target: int
    period: HabitPeriod
    color: str
    archived: bool


class HabitWithChecks(BaseModel):
    habit: HabitResponse
    window_start: date
    window_end: date
    checks: list[date]
    month_checks: list[date]


class HabitListResponse(BaseModel):
    items: list[HabitWithChecks]


class HabitCheckResponse(BaseModel):
    habit_id: int
    checked_on: date
    checked: bool
