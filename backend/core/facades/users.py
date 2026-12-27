from dataclasses import dataclass, fields
from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.errors import InvalidInput, NotFound
from backend.core.models import User
from backend.core.repositories.users import UsersRepository


@dataclass
class UserSettingsUpdate:
    timezone: str | None = None
    morning_time: time | None = None
    evening_time: time | None = None
    task_reminders_enabled: bool | None = None
    morning_reminders_enabled: bool | None = None
    evening_reminders_enabled: bool | None = None


class UsersFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = UsersRepository(session)

    async def upsert_from_telegram(
        self,
        tg_id: int,
        username: str | None = None,
        first_name: str | None = None,
        language_code: str | None = None,
        from_bot: bool = True,
    ) -> User:
        try:
            if tg_id <= 0:
                raise InvalidInput("Telegram ID must be positive")

            user = await self.repository.upsert_from_telegram(
                tg_id=tg_id,
                username=self._normalize_text(username, 64),
                first_name=self._normalize_text(first_name, 128),
                language_code=self._normalize_text(language_code, 8),
                from_bot=from_bot,
            )
            await self.session.commit()
            return user
        except Exception:
            await self.session.rollback()
            raise

    async def get(self, user_id: int) -> User:
        try:
            user = await self.repository.get_by_id(user_id)
            if user is None:
                raise NotFound("User not found")
            await self.session.commit()
            return user
        except Exception:
            await self.session.rollback()
            raise

    async def get_by_telegram_id(self, tg_id: int) -> User:
        try:
            user = await self.repository.get_by_tg_id(tg_id)
            if user is None:
                raise NotFound("User not found")
            await self.session.commit()
            return user
        except Exception:
            await self.session.rollback()
            raise

    async def update_settings(self, user_id: int, changes: UserSettingsUpdate) -> User:
        try:
            update_values = {
                field.name: getattr(changes, field.name)
                for field in fields(changes)
                if getattr(changes, field.name) is not None
            }
            timezone = update_values.get("timezone")
            if timezone is not None:
                try:
                    ZoneInfo(timezone)
                except (ZoneInfoNotFoundError, ValueError) as exc:
                    raise InvalidInput("Unknown timezone") from exc

            if not update_values:
                user = await self.repository.get_by_id(user_id)
            else:
                user = await self.repository.update(user_id, update_values)

            if user is None:
                raise NotFound("User not found")
            await self.session.commit()
            return user
        except Exception:
            await self.session.rollback()
            raise

    async def set_reminder(self, tg_id: int, field: str, enabled: bool) -> User | None:
        if field not in {
            "task_reminders_enabled",
            "morning_reminders_enabled",
            "evening_reminders_enabled",
        }:
            raise InvalidInput("Unknown reminder")
        async with self.session.begin():
            return await self.repository.set_reminder(tg_id, field, enabled)

    async def mark_blocked(self, tg_id: int) -> None:
        try:
            await self.repository.set_active_by_tg_id(tg_id, is_active=False)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def mark_unblocked(self, tg_id: int) -> None:
        async with self.session.begin():
            await self.repository.set_active_by_tg_id(tg_id, is_active=True)

    @staticmethod
    def _normalize_text(value: str | None, max_length: int) -> str | None:
        if not value:
            return None
        return value[:max_length]
