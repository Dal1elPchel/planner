from typing import Annotated

from fastapi import APIRouter, Path

from backend.api.deps import CurrentUserId, SessionDep
from backend.api.schemas.admin import (
    Announcement,
    Delivery,
    Maintenance,
    NewMember,
    Panel,
    Rights,
    Status,
)
from backend.core.facades.admin import AdminFacade
from backend.core.models import AdminPermission

router = APIRouter(prefix="/admin", tags=["admin"])
TelegramId = Annotated[int, Path(gt=0, lt=2**52)]


@router.get("/status")
async def status(user_id: CurrentUserId, session: SessionDep) -> Status:
    return Status.model_validate(await AdminFacade(session).status(user_id))


@router.get("")
async def panel(user_id: CurrentUserId, session: SessionDep) -> Panel:
    return Panel.model_validate(await AdminFacade(session).panel(user_id))


@router.post("/members", status_code=204)
async def add(data: NewMember, user_id: CurrentUserId, session: SessionDep) -> None:
    await AdminFacade(session).change(user_id, AdminPermission.ADD, data.tg_id, data.permissions)


@router.put("/members/{tg_id}", status_code=204)
async def edit(
    tg_id: TelegramId, data: Rights, user_id: CurrentUserId, session: SessionDep
) -> None:
    await AdminFacade(session).change(user_id, AdminPermission.EDIT, tg_id, data.permissions)


@router.delete("/members/{tg_id}", status_code=204)
async def remove(tg_id: TelegramId, user_id: CurrentUserId, session: SessionDep) -> None:
    await AdminFacade(session).change(user_id, AdminPermission.REMOVE, tg_id)


@router.put("/owner/{tg_id}", status_code=204)
async def transfer(tg_id: TelegramId, user_id: CurrentUserId, session: SessionDep) -> None:
    await AdminFacade(session).transfer(user_id, tg_id)


@router.post("/leave", status_code=204)
async def leave(user_id: CurrentUserId, session: SessionDep) -> None:
    await AdminFacade(session).change(user_id, None)


@router.put("/maintenance", status_code=204)
async def freeze(data: Maintenance, user_id: CurrentUserId, session: SessionDep) -> None:
    await AdminFacade(session).freeze(user_id, data.notice)


@router.post("/broadcasts", status_code=202)
async def send(data: Announcement, user_id: CurrentUserId, session: SessionDep) -> Delivery:
    return Delivery.model_validate(
        await AdminFacade(session).broadcast(user_id, data.request_id, data.body)
    )
