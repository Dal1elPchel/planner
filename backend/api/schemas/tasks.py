from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.api.schemas.common import InputModel, PatchModel
from backend.core.limits import TASK_DESCRIPTION_MAX, TASK_TITLE_MAX
from backend.core.models import TaskPriority, TaskStatus


class TaskCreateRequest(InputModel):
    title: str = Field(min_length=1, max_length=TASK_TITLE_MAX)
    description: str | None = Field(default=None, max_length=TASK_DESCRIPTION_MAX)
    priority: TaskPriority = TaskPriority.LOW
    deadline_at: datetime | None = None
    deadline_end_at: datetime | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Title must not be blank")
        return value

    @field_validator("deadline_at", "deadline_end_at")
    @classmethod
    def deadline_must_include_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Deadline must include a timezone")
        return value

    @model_validator(mode="after")
    def deadline_window_must_be_valid(self) -> TaskCreateRequest:
        if self.deadline_end_at is not None and self.deadline_at is None:
            raise ValueError("Deadline start is required for a deadline period")
        if self.deadline_at is not None and self.deadline_end_at is not None:
            if self.deadline_end_at < self.deadline_at:
                raise ValueError("Deadline end must not be before its start")
        return self


class TaskUpdateRequest(PatchModel):
    clearable = frozenset(["description", "deadline_at", "deadline_end_at"])

    title: str | None = Field(default=None, min_length=1, max_length=TASK_TITLE_MAX)
    description: str | None = Field(default=None, max_length=TASK_DESCRIPTION_MAX)
    priority: TaskPriority | None = None
    deadline_at: datetime | None = None
    deadline_end_at: datetime | None = None
    status: TaskStatus | None = None

    @field_validator("title")
    @classmethod
    def title_must_not_be_blank(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Title must not be blank")
        return value

    @field_validator("deadline_at", "deadline_end_at")
    @classmethod
    def deadline_must_include_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Deadline must include a timezone")
        return value

    @model_validator(mode="after")
    def deadline_window_must_be_valid(self) -> TaskUpdateRequest:
        if self.deadline_at is not None and self.deadline_end_at is not None:
            if self.deadline_end_at < self.deadline_at:
                raise ValueError("Deadline end must not be before its start")
        return self


class TaskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    id: int
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    deadline_at: datetime | None
    deadline_end_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    items: list[TaskResponse]
    total: int
    limit: int
    offset: int
