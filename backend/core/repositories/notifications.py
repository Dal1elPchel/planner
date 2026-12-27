from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.limits import DEADLINE_BATCH_SIZE
from backend.core.models import (
    NotificationKind,
    NotificationLog,
    NotificationStatus,
    PlannerState,
    Task,
    TaskReminder,
    TaskStatus,
    User,
)


class NotificationsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def enabled_users(self, after: int = 0) -> list[User]:
        return list(
            (
                await self.session.scalars(
                    select(User)
                    .order_by(User.id)
                    .limit(100)
                    .where(
                        User.id > after,
                        User.is_active.is_(True),
                        (
                            User.morning_reminders_enabled.is_(True)
                            | User.evening_reminders_enabled.is_(True)
                        ),
                    )
                )
            ).all()
        )

    async def claim(self, user_id: int, kind: NotificationKind, day: date) -> bool:
        stmt = (
            insert(NotificationLog)
            .values(user_id=user_id, kind=kind, for_date=day, status=NotificationStatus.PENDING)
            .on_conflict_do_update(
                set_={
                    "created_at": func.now(),
                    "status": NotificationStatus.PENDING,
                    "error": None,
                },
                where=(
                    (NotificationLog.status == NotificationStatus.PENDING)
                    & (NotificationLog.created_at < func.now() - timedelta(minutes=2))
                )
                | (
                    (NotificationLog.status == NotificationStatus.FAILED)
                    & (NotificationLog.error == "TelegramRetryAfter")
                ),
                index_elements=[
                    NotificationLog.user_id,
                    NotificationLog.kind,
                    NotificationLog.for_date,
                ],
            )
            .returning(NotificationLog.id)
        )
        return (await self.session.scalar(stmt)) is not None

    async def finish(
        self,
        user_id: int,
        kind: NotificationKind,
        day: date,
        status: NotificationStatus,
        error: str | None = None,
    ) -> None:
        values: dict[str, object] = {"status": status, "error": error[:255] if error else None}
        if status == NotificationStatus.SENT:
            values["sent_at"] = func.now()
        await self.session.execute(
            update(NotificationLog)
            .where(
                NotificationLog.status == NotificationStatus.PENDING,
                NotificationLog.user_id == user_id,
                NotificationLog.kind == kind,
                NotificationLog.for_date == day,
            )
            .values(**values)
        )

    async def tasks_due(self, user_id: int, start: datetime, end: datetime) -> list[Task]:
        return list(
            (
                await self.session.scalars(
                    select(Task)
                    .where(
                        Task.user_id == user_id,
                        Task.status == TaskStatus.ACTIVE,
                        Task.deadline_at >= start,
                        Task.deadline_at < end,
                    )
                    .order_by(Task.deadline_at, Task.id)
                    .limit(10)
                )
            ).all()
        )

    async def cleanup(self, before: date) -> int:
        result = await self.session.execute(
            delete(NotificationLog).where(NotificationLog.for_date < before)
        )
        return int(result.rowcount or 0)

    @staticmethod
    def _eligible(start: datetime, now: datetime):
        return (
            select(Task, User)
            .join(User, User.id == Task.user_id)
            .where(
                Task.status == TaskStatus.ACTIVE,
                Task.deadline_at > start,
                Task.deadline_at <= now,
                User.is_active,
                User.task_reminders_enabled,
                ~select(PlannerState.id).where(PlannerState.notice.is_not(None)).exists(),
                ~select(TaskReminder.task_id)
                .where(
                    TaskReminder.task_id == Task.id, TaskReminder.deadline_at == Task.deadline_at
                )
                .exists(),
            )
        )

    async def candidates(self, start: datetime, now: datetime) -> list[tuple[int, int, datetime]]:
        # Bound each chat's share of a tick so a backlog cannot monopolize the worker.
        rank = func.row_number().over(
            partition_by=Task.user_id, order_by=(Task.deadline_at, Task.id)
        )
        due = (
            self._eligible(start, now)
            .with_only_columns(Task.id, Task.user_id, Task.deadline_at, rank.label("position"))
            .subquery()
        )
        stmt = (
            select(due.c.id, due.c.user_id, due.c.deadline_at)
            .where(due.c.position <= 4)
            .order_by(due.c.position, due.c.deadline_at, due.c.id)
            .limit(DEADLINE_BATCH_SIZE)
        )
        return [(task_id, uid, at) for task_id, uid, at in await self.session.execute(stmt)]

    async def reserve(
        self, task_id: int, at: datetime, start: datetime, now: datetime
    ) -> tuple[Task, User] | None:
        stmt = (
            self._eligible(start, now)
            .where(Task.id == task_id, Task.deadline_at == at)
            .with_for_update(of=Task, skip_locked=True)
            .execution_options(populate_existing=True)
        )
        row = (await self.session.execute(stmt)).one_or_none()
        if row is None:
            return None
        reserved = await self.session.scalar(
            insert(TaskReminder)
            .values(task_id=task_id, deadline_at=at)
            .on_conflict_do_nothing()
            .returning(TaskReminder.task_id)
        )
        return (row[0], row[1]) if reserved else None

    async def complete_task(
        self, task_id: int, at: datetime, status: NotificationStatus, retry: bool
    ) -> None:
        filters = (
            TaskReminder.task_id == task_id,
            TaskReminder.deadline_at == at,
            TaskReminder.outcome == "pending",
        )
        # Telegram explicitly rejected a throttled request. Only then allow a new reservation.
        stmt = delete(TaskReminder) if retry else update(TaskReminder).values(outcome=status.value)
        await self.session.execute(stmt.where(*filters))
