from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from backend.api.deps import CurrentUserId, SessionDep
from backend.api.schemas.reflections import (
    RandomTopicResponse,
    ReflectionCreate,
    ReflectionListResponse,
    ReflectionResponse,
    ReflectionUpdate,
)
from backend.core.facades.reflections import ReflectionsFacade
from backend.core.limits import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from backend.core.models import ReflectionKind

router = APIRouter(prefix="/reflections", tags=["reflections"])
ReflectionId = Annotated[int, Path(ge=1, le=2**31 - 1)]


@router.get("", response_model=ReflectionListResponse)
async def list_reflections(
    user_id: CurrentUserId,
    session: SessionDep,
    kind: ReflectionKind | None = None,
    limit: Annotated[int, Query(ge=1, le=PAGE_SIZE_MAX)] = PAGE_SIZE_DEFAULT,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
) -> ReflectionListResponse:
    items, total = await ReflectionsFacade(session).list(
        user_id, kind=kind, limit=limit, offset=offset
    )
    return ReflectionListResponse(
        items=[ReflectionResponse.model_validate(x) for x in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ReflectionResponse, status_code=status.HTTP_201_CREATED)
async def create_reflection(
    data: ReflectionCreate, user_id: CurrentUserId, session: SessionDep
) -> ReflectionResponse:
    item = await ReflectionsFacade(session).create(user_id, **data.model_dump())
    return ReflectionResponse.model_validate(item)


@router.get("/random-topic", response_model=RandomTopicResponse)
async def random_topic(user_id: CurrentUserId, session: SessionDep) -> RandomTopicResponse:
    return RandomTopicResponse(topic=await ReflectionsFacade(session).random_topic())


@router.get("/{reflection_id}", response_model=ReflectionResponse)
async def get_reflection(
    reflection_id: ReflectionId, user_id: CurrentUserId, session: SessionDep
) -> ReflectionResponse:
    item = await ReflectionsFacade(session).get(user_id, reflection_id)
    return ReflectionResponse.model_validate(item)


@router.patch("/{reflection_id}", response_model=ReflectionResponse)
async def update_reflection(
    reflection_id: ReflectionId, data: ReflectionUpdate, user_id: CurrentUserId, session: SessionDep
) -> ReflectionResponse:
    item = await ReflectionsFacade(session).update(
        user_id, reflection_id, data.model_dump(exclude_unset=True)
    )
    return ReflectionResponse.model_validate(item)


@router.delete("/{reflection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_reflection(
    reflection_id: ReflectionId, user_id: CurrentUserId, session: SessionDep
) -> Response:
    await ReflectionsFacade(session).delete(user_id, reflection_id)
    return Response(status_code=204)
