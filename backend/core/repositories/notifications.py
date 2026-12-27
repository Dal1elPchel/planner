from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import (
    NotificationKind,
    NotificationLog,
    NotificationStatus,
    Task,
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
                            User.task_reminders_enabled.is_(True)
                            | User.morning_reminders_enabled.is_(True)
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
