from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.db import transaction
from backend.core.limits import NOTIFICATION_LOG_RETENTION_DAYS
from backend.core.models import NotificationKind, NotificationStatus, Task, User
from backend.core.repositories.notifications import NotificationsRepository


class NotificationsFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = NotificationsRepository(session)

    async def users(self, after: int = 0) -> list[User]:
        async with transaction(self.session):
            return await self.repository.enabled_users(after)

    async def claim(self, user_id: int, kind: NotificationKind, day: date) -> bool:
        async with transaction(self.session):
            return await self.repository.claim(user_id, kind, day)

    async def finish(
        self,
        user_id: int,
        kind: NotificationKind,
        day: date,
        status: NotificationStatus,
        error: str | None = None,
    ) -> None:
        async with transaction(self.session):
            await self.repository.finish(user_id, kind, day, status, error)

    async def tasks_due_local_day(self, user: User, day: date) -> list[Task]:
        async with transaction(self.session):
            zone = ZoneInfo(user.timezone)
            start = datetime.combine(day, time.min, zone).astimezone(UTC)
            end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(UTC)
            return await self.repository.tasks_due(user.id, start, end)

    async def cleanup(self, today: date) -> int:
        async with transaction(self.session):
            count = await self.repository.cleanup(
                today - timedelta(days=NOTIFICATION_LOG_RETENTION_DAYS)
            )
            return count

    async def deadlines(self, now: datetime) -> list[tuple[int, int, datetime]]:
        async with transaction(self.session):
            return await self.repository.candidates(now - timedelta(minutes=10), now)

    async def reserve_task(
        self, task_id: int, at: datetime, now: datetime
    ) -> tuple[int, str, str] | None:
        async with transaction(self.session):
            row = await self.repository.reserve(task_id, at, now - timedelta(minutes=10), now)
            if row is None:
                return None
            task, user = row
            local = at.astimezone(ZoneInfo(user.timezone))
            label = "Начало" if task.deadline_end_at else "Дедлайн"
            return user.tg_id, task.title, f"{label} · {local:%d.%m, %H:%M}"

    async def finish_task(
        self, task_id: int, at: datetime, status: NotificationStatus, *, retry: bool = False
    ) -> None:
        async with transaction(self.session):
            await self.repository.complete_task(task_id, at, status, retry)
