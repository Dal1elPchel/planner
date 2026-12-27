from datetime import datetime

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import Task, TaskPriority, TaskStatus, User


class TasksRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_user(self, user_id: int) -> bool:
        result = await self.session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )
        return result.scalar_one_or_none() is not None

    async def count_active(self, user_id: int) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(Task)
            .where(
                Task.user_id == user_id,
                Task.status == TaskStatus.ACTIVE,
            )
        )
        return result.scalar_one()

    async def list_for_user(
        self,
        user_id: int,
        *,
        status: TaskStatus | None,
        deadline_from: datetime | None,
        deadline_to: datetime | None,
        limit: int,
        offset: int,
    ) -> tuple[list[Task], int]:
        filters = [Task.user_id == user_id]
        if status is not None:
            filters.append(Task.status == status)
        if deadline_from is not None:
            filters.append(Task.deadline_at >= deadline_from)
        if deadline_to is not None:
            filters.append(Task.deadline_at <= deadline_to)

        total = await self.session.scalar(select(func.count()).select_from(Task).where(*filters))
        result = await self.session.scalars(
            select(Task)
            .where(*filters)
            .order_by(
                case((Task.status == TaskStatus.ACTIVE, 0), else_=1),
                case((Task.status == TaskStatus.ACTIVE, Task.deadline_at), else_=None)
                .asc()
                .nulls_last(),
                case((Task.status == TaskStatus.DONE, Task.completed_at), else_=None)
                .desc()
                .nulls_last(),
                Task.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        return list(result.all()), int(total or 0)

    async def get_for_user(
        self, user_id: int, task_id: int, *, for_update: bool = False
    ) -> Task | None:
        stmt = select(Task).where(Task.user_id == user_id, Task.id == task_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self.session.scalars(stmt)
        return result.one_or_none()

    async def create(
        self,
        *,
        user_id: int,
        title: str,
        description: str | None,
        priority: TaskPriority,
        deadline_at: datetime | None,
        deadline_end_at: datetime | None,
    ) -> Task:
        task = Task(
            user_id=user_id,
            title=title,
            description=description,
            priority=priority,
            deadline_at=deadline_at,
            deadline_end_at=deadline_end_at,
            status=TaskStatus.ACTIVE,
        )
        self.session.add(task)
        await self.session.flush()
        return task

    async def update_for_user(
        self,
        user_id: int,
        task_id: int,
        values: dict[str, object],
    ) -> Task | None:
        result = await self.session.scalars(
            update(Task)
            .where(Task.user_id == user_id, Task.id == task_id)
            .values(**values, updated_at=func.now())
            .returning(Task)
            .execution_options(populate_existing=True)
        )
        return result.one_or_none()

    async def delete_for_user(self, user_id: int, task_id: int) -> bool:
        result = await self.session.execute(
            delete(Task).where(Task.user_id == user_id, Task.id == task_id)
        )
        return bool(result.rowcount)
