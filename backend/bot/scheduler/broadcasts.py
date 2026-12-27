import asyncio

from aiogram import Bot

from backend.bot.scheduler.delivery import sender
from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade
from backend.core.models import NotificationStatus


async def dispatch_broadcasts(bot: Bot) -> None:
    async with session_scope() as session:
        facade = AdminFacade(session)
        for _ in range(40):
            if sender.paused:
                return
            async with facade.delivery() as attempt:
                if attempt is None:
                    return
                result = await sender.send(bot, attempt.tg_id, attempt.body)
                if result.retry:
                    return
                attempt.success = result.status == NotificationStatus.SENT
                attempt.blocked = result.status == NotificationStatus.BLOCKED
            await asyncio.sleep(0.06)
