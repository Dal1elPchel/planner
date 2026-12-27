from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.api.schemas.common import InputModel
from backend.core.models import AdminPermission


class Status(BaseModel):
    is_admin: bool
    notice: str | None


class Rights(InputModel):
    permissions: set[AdminPermission]


class NewMember(Rights):
    tg_id: int = Field(strict=True, gt=0, lt=2**52)


class Member(NewMember):
    username: str | None
    name: str | None
    self: bool
    is_owner: bool


class Delivery(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    sent: int
    failed: int
    finished: bool


class Panel(BaseModel):
    members: list[Member]
    notice: str | None
    audience: int
    latest: Delivery | None


class Maintenance(InputModel):
    notice: str | None = Field(max_length=1000)


class Announcement(InputModel):
    request_id: UUID
    body: str = Field(min_length=1, max_length=3000)
