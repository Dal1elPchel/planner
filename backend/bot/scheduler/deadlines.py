import asyncio
import logging
from datetime import UTC, datetime
from time import monotonic

from aiogram import Bot

from backend.bot.keyboards import open_planner_keyboard
from backend.bot.scheduler.delivery import sender
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.notifications import NotificationsFacade
from backend.core.facades.users import UsersFacade
from backend.core.models import NotificationStatus

logger = logging.getLogger(__name__)


async def send_task(bot: Bot, task_id: int, at: datetime) -> bool:
    url = get_settings().webapp_url
    keyboard = open_planner_keyboard(f"{url}{'&' if '?' in url else '?'}tab=tasks" if url else None)
    async with session_scope() as session:
        facade = NotificationsFacade(session)
        item = await facade.reserve_task(task_id, at, datetime.now(UTC))
        if not item:
            return False
        tg_id, title, when = item
        result = await sender.send(bot, tg_id, f"🔔 {title}\n{when}", keyboard)
        await facade.finish_task(task_id, at, result.status, retry=result.retry)
        if result.status == NotificationStatus.BLOCKED:
            await UsersFacade(session).mark_blocked(tg_id)
        return True


async def dispatch_deadlines(bot: Bot) -> None:
    if sender.paused:
        return
    async with session_scope() as session:
        pending = await NotificationsFacade(session).deadlines(datetime.now(UTC))
    # Deliver one task per chat per round, so a busy chat cannot stall other users.
    available: dict[int, float] = {}
    while pending and not sender.paused:
        deferred = []
        for task_id, uid, at in pending:
            if sender.paused:
                return
            if available.get(uid, 0) > monotonic():
                deferred.append((task_id, uid, at))
                continue
            try:
                if await send_task(bot, task_id, at):
                    available[uid] = monotonic() + 1
                    await asyncio.sleep(0.05)
            except Exception as exc:
                logger.error("Task reminder failed (%s)", type(exc).__name__)
        pending = deferred
        if pending:
            await asyncio.sleep(max(0, min(available[uid] for _, uid, _ in pending) - monotonic()))
