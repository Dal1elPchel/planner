from fastapi import APIRouter

from backend.api.deps import CurrentUserId, SessionDep
from backend.api.schemas.me import MeResponse, MeUpdateRequest
from backend.core.facades.admin import AdminFacade
from backend.core.facades.users import UserSettingsUpdate, UsersFacade

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeResponse)
async def get_me(
    user_id: CurrentUserId,
    session: SessionDep,
) -> MeResponse:
    user = await UsersFacade(session).get(user_id)
    return MeResponse.model_validate(user)


@router.patch("/me", response_model=MeResponse)
async def update_me(
    changes: MeUpdateRequest,
    user_id: CurrentUserId,
    session: SessionDep,
) -> MeResponse:
    if changes.model_fields_set - {"timezone"}:
        await AdminFacade(session).require_open()
    user = await UsersFacade(session).update_settings(
        user_id,
        UserSettingsUpdate(**changes.model_dump()),
    )
    return MeResponse.model_validate(user)
