from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.api.schemas.common import InputModel, PatchModel
from backend.core.models import ReflectionKind


class ReflectionCreate(InputModel):
    kind: ReflectionKind
    topic: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=5000)
    mood: int | None = Field(default=None, strict=True, ge=1, le=5)
    entry_date: date | None = None


class ReflectionUpdate(PatchModel):
    clearable = frozenset(["topic", "mood"])
    kind: ReflectionKind | None = None
    topic: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=5000)
    mood: int | None = Field(default=None, strict=True, ge=1, le=5)
    entry_date: date | None = None


class ReflectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: ReflectionKind
    topic: str | None
    body: str
    mood: int | None
    entry_date: date
    created_at: datetime
    updated_at: datetime


class ReflectionListResponse(BaseModel):
    items: list[ReflectionResponse]
    total: int
    limit: int
    offset: int


class RandomTopicResponse(BaseModel):
    topic: str
