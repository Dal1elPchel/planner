from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from backend.api.deps import CurrentUserId, SessionDep
from backend.api.schemas.tasks import (
    TaskCreateRequest,
    TaskListResponse,
    TaskResponse,
    TaskUpdateRequest,
)
from backend.core.facades.tasks import TasksFacade
from backend.core.limits import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from backend.core.models import TaskStatus

router = APIRouter(prefix="/tasks", tags=["tasks"])
TaskId = Annotated[int, Path(ge=1, le=2**31 - 1)]


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    user_id: CurrentUserId,
    session: SessionDep,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    deadline_from: datetime | None = None,
    deadline_to: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=PAGE_SIZE_MAX)] = PAGE_SIZE_DEFAULT,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
) -> TaskListResponse:
    items, total = await TasksFacade(session).list(
        user_id,
        status=status_filter,
        deadline_from=deadline_from,
        deadline_to=deadline_to,
        limit=limit,
        offset=offset,
    )
    return TaskListResponse(
        items=[TaskResponse.model_validate(task) for task in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_task(
    data: TaskCreateRequest,
    user_id: CurrentUserId,
    session: SessionDep,
) -> TaskResponse:
    task = await TasksFacade(session).create(user_id, **data.model_dump())
    return TaskResponse.model_validate(task)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: TaskId,
    user_id: CurrentUserId,
    session: SessionDep,
) -> TaskResponse:
    task = await TasksFacade(session).get(user_id, task_id)
    return TaskResponse.model_validate(task)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(
    data: TaskUpdateRequest,
    task_id: TaskId,
    user_id: CurrentUserId,
    session: SessionDep,
) -> TaskResponse:
    task = await TasksFacade(session).update(
        user_id,
        task_id,
        data.model_dump(exclude_unset=True),
    )
    return TaskResponse.model_validate(task)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: TaskId,
    user_id: CurrentUserId,
    session: SessionDep,
) -> Response:
    await TasksFacade(session).delete(user_id, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
