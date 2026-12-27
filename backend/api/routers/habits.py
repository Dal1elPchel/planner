from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from backend.api.deps import CurrentUserId, SessionDep
from backend.api.schemas.habits import (
    HabitCheckResponse,
    HabitCreateRequest,
    HabitListResponse,
    HabitResponse,
    HabitUpdateRequest,
    HabitWithChecks,
)
from backend.core.facades.habits import HabitsFacade
from backend.core.limits import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX

router = APIRouter(prefix="/habits", tags=["habits"])
HabitId = Annotated[int, Path(ge=1, le=2**31 - 1)]


@router.get("", response_model=HabitListResponse)
async def list_habits(
    user_id: CurrentUserId,
    session: SessionDep,
    on: date | None = None,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=PAGE_SIZE_MAX)] = PAGE_SIZE_DEFAULT,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
) -> HabitListResponse:
    rows = await HabitsFacade(session).list(
        user_id, on=on, include_archived=include_archived, limit=limit, offset=offset
    )
    return HabitListResponse(
        items=[
            HabitWithChecks(
                habit=HabitResponse.model_validate(row["habit"]),
                window_start=row["window_start"],
                window_end=row["window_end"],
                checks=row["checks"],
                month_checks=row["month_checks"],
            )
            for row in rows
        ]
    )


@router.post("", response_model=HabitResponse, status_code=status.HTTP_201_CREATED)
async def create_habit(
    data: HabitCreateRequest, user_id: CurrentUserId, session: SessionDep
) -> HabitResponse:
    return HabitResponse.model_validate(
        await HabitsFacade(session).create(user_id, **data.model_dump())
    )


@router.patch("/{habit_id}", response_model=HabitResponse)
async def update_habit(
    data: HabitUpdateRequest, habit_id: HabitId, user_id: CurrentUserId, session: SessionDep
) -> HabitResponse:
    item = await HabitsFacade(session).update(
        user_id, habit_id, data.model_dump(exclude_unset=True)
    )
    return HabitResponse.model_validate(item)


@router.delete("/{habit_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_habit(habit_id: HabitId, user_id: CurrentUserId, session: SessionDep) -> Response:
    await HabitsFacade(session).delete(user_id, habit_id)
    return Response(status_code=204)


@router.put("/{habit_id}/checks/{checked_on}", response_model=HabitCheckResponse)
async def set_check(
    habit_id: HabitId, checked_on: date, user_id: CurrentUserId, session: SessionDep
) -> HabitCheckResponse:
    await HabitsFacade(session).set_check(user_id, habit_id, checked_on, checked=True)
    return HabitCheckResponse(habit_id=habit_id, checked_on=checked_on, checked=True)


@router.delete("/{habit_id}/checks/{checked_on}", response_model=HabitCheckResponse)
async def remove_check(
    habit_id: HabitId, checked_on: date, user_id: CurrentUserId, session: SessionDep
) -> HabitCheckResponse:
    await HabitsFacade(session).set_check(user_id, habit_id, checked_on, checked=False)
    return HabitCheckResponse(habit_id=habit_id, checked_on=checked_on, checked=False)
