import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, types

THROTTLE_INTERVAL_SECONDS = 0.5


class ThrottlingMiddleware(BaseMiddleware):
    def __init__(self) -> None:
        self._last_update: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[types.TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: types.TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        telegram_user = getattr(event, "from_user", None)
        if telegram_user is None:
            return await handler(event, data)

        now = time.monotonic()
        previous = self._last_update.get(telegram_user.id)
        if previous is not None and now - previous < THROTTLE_INTERVAL_SECONDS:
            return None

        self._last_update[telegram_user.id] = now
        if len(self._last_update) > 10_000:
            self._last_update = {
                user_id: seen_at
                for user_id, seen_at in self._last_update.items()
                if now - seen_at < THROTTLE_INTERVAL_SECONDS
            }
        return await handler(event, data)
