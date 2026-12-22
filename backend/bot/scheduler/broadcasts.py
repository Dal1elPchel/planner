import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade
from backend.core.facades.users import UsersFacade

logger = logging.getLogger(__name__)


async def dispatch_broadcasts(bot: Bot) -> None:
    async with session_scope() as session:
        facade = AdminFacade(session)
        for _ in range(40):
            item = await facade.claim()
            if not item:
                return
            job_id, tg_id, body = item
            success = False
            try:
                try:
                    await bot.send_message(tg_id, body, parse_mode=None)
                except TelegramRetryAfter as exc:
                    await asyncio.sleep(exc.retry_after + 1)
                    await bot.send_message(tg_id, body, parse_mode=None)
                success = True
            except TelegramForbiddenError:
                await UsersFacade(session).mark_blocked(tg_id)
            except Exception as exc:
                logger.warning("Broadcast %s delivery failed (%s)", job_id, type(exc).__name__)
            await facade.record(job_id, success)
            await asyncio.sleep(0.06)
