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
