import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware, types
from aiogram.exceptions import TelegramForbiddenError

from backend.bot.keyboards import open_planner_keyboard
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.users import UsersFacade

logger = logging.getLogger(__name__)


class ErrorMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[types.TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: types.TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except TelegramForbiddenError:
            telegram_user = getattr(event, "from_user", None)
            if telegram_user is not None:
                try:
                    async with session_scope() as session:
                        await UsersFacade(session).mark_blocked(telegram_user.id)
                except Exception:
                    logger.error("Failed to mark a blocked Telegram user inactive")
            return None
        except Exception as exc:
            logger.error("Unhandled bot update (%s)", type(exc).__name__)
            await self._send_error_message(event)
            return None

    @staticmethod
    async def _send_error_message(event: types.TelegramObject) -> None:
        message = "Произошла ошибка. Попробуйте ещё раз позже."
        keyboard = open_planner_keyboard(get_settings().webapp_url)
        try:
            if isinstance(event, types.Message) and event.chat.type == "private":
                await event.answer(message, reply_markup=keyboard)
            elif isinstance(event, types.CallbackQuery):
                await event.answer(message, show_alert=True)
        except TelegramForbiddenError:
            return
