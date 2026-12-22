from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.limits import NOTIFICATION_LOG_RETENTION_DAYS
from backend.core.models import NotificationKind, NotificationStatus, Task, User
from backend.core.repositories.notifications import NotificationsRepository


class NotificationsFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = NotificationsRepository(session)

    async def users(self) -> list[User]:
        try:
            result = await self.repository.enabled_users()
            await self.session.commit()
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def claim(self, user_id: int, kind: NotificationKind, day: date) -> bool:
        try:
            owned = await self.repository.claim(user_id, kind, day)
            await self.session.commit()
            return owned
        except Exception:
            await self.session.rollback()
            raise

    async def finish(
        self,
        user_id: int,
        kind: NotificationKind,
        day: date,
        status: NotificationStatus,
        error: str | None = None,
    ) -> None:
        try:
            await self.repository.finish(user_id, kind, day, status, error)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def tasks_due_local_day(self, user: User, day: date) -> list[Task]:
        try:
            zone = ZoneInfo(user.timezone)
            start = datetime.combine(day, time.min, zone).astimezone(UTC)
            end = datetime.combine(day + timedelta(days=1), time.min, zone).astimezone(UTC)
            result = await self.repository.tasks_due(user.id, start, end)
            await self.session.commit()
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def cleanup(self, today: date) -> int:
        try:
            count = await self.repository.cleanup(
                today - timedelta(days=NOTIFICATION_LOG_RETENTION_DAYS)
            )
            await self.session.commit()
            return count
        except Exception:
            await self.session.rollback()
            raise
