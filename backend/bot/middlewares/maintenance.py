from aiogram import BaseMiddleware
from aiogram.dispatcher.flags import get_flag
from aiogram.types import CallbackQuery, Message

from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade


class MaintenanceMiddleware(BaseMiddleware):
    """Run after routing so exemptions are chosen by handlers, never by message text."""

    async def __call__(self, handler, event, data):
        if get_flag(data, "during_maintenance"):
            return await handler(event, data)
        async with session_scope() as session:
            notice = await AdminFacade(session).notice()
        if not notice:
            return await handler(event, data)
        if isinstance(event, CallbackQuery):
            await event.answer("Планировщик на паузе.")
            event = event.message
        if isinstance(event, Message) and event.chat.type == "private":
            await event.answer(notice, parse_mode=None)
        return None
