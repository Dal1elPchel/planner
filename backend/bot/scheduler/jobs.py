import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade
from backend.core.facades.notifications import NotificationsFacade
from backend.core.facades.users import UsersFacade
from backend.core.limits import DEADLINE_REMINDER_HOUR
from backend.core.models import NotificationKind, NotificationStatus

logger = logging.getLogger(__name__)


async def dispatch_notifications(bot: Bot) -> None:
    async with session_scope() as session:
        if await AdminFacade(session).notice():
            return
        users = await NotificationsFacade(session).users()
    for user in users:
        try:
            now = datetime.now(ZoneInfo(user.timezone))
            day = now.date()
            actions: list[tuple[NotificationKind, str, str]] = []
            if user.morning_reminders_enabled and (now.hour, now.minute) == (
                user.morning_time.hour,
                user.morning_time.minute,
            ):
                actions.append(
                    (
                        NotificationKind.MORNING,
                        "Доброе утро! Пора спланировать день. Откройте задачи в планировщике.",
                        "tasks",
                    )
                )
            if user.evening_reminders_enabled and (now.hour, now.minute) == (
                user.evening_time.hour,
                user.evening_time.minute,
            ):
                actions.append(
                    (
                        NotificationKind.EVENING,
                        "Время подвести итоги дня и записать мысли.",
                        "reflections",
                    )
                )
            if user.task_reminders_enabled and (now.hour, now.minute) == (
                DEADLINE_REMINDER_HOUR,
                0,
            ):
                actions.append(
                    (
                        NotificationKind.DEADLINE,
                        "Напоминание: проверьте задачи с дедлайном на завтра.",
                        "tasks",
                    )
                )
            for kind, message, tab in actions:
                async with session_scope() as session:
                    claimed = await NotificationsFacade(session).claim(user.id, kind, day)
                if not claimed:
                    continue
                try:
                    url = get_settings().webapp_url or ""
                    separator = "&" if "?" in url else "?"
                    keyboard = (
                        InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    InlineKeyboardButton(
                                        text="Открыть планировщик",
                                        web_app=WebAppInfo(url=f"{url}{separator}tab={tab}"),
                                    )
                                ]
                            ]
                        )
                        if url
                        else None
                    )
                    if kind in (NotificationKind.MORNING, NotificationKind.DEADLINE):
                        target_day = (
                            day if kind == NotificationKind.MORNING else day + timedelta(days=1)
                        )
                        async with session_scope() as session:
                            due = await NotificationsFacade(session).tasks_due_local_day(
                                user, target_day
                            )
                        if due:
                            message += "\n\n" + "\n".join(f"• {task.title}" for task in due[:10])
                    await bot.send_message(user.tg_id, message, reply_markup=keyboard)
                    result = NotificationStatus.SENT
                    error = None
                except TelegramForbiddenError:
                    result = NotificationStatus.BLOCKED
                    error = "TelegramForbiddenError"
                    async with session_scope() as session:
                        await UsersFacade(session).mark_blocked(user.tg_id)
                except Exception as exc:
                    logger.warning(
                        "Notification delivery failed for user_id=%s kind=%s (%s)",
                        user.id,
                        kind.value,
                        type(exc).__name__,
                    )
                    result = NotificationStatus.FAILED
                    error = type(exc).__name__
                async with session_scope() as session:
                    await NotificationsFacade(session).finish(user.id, kind, day, result, error)
        except Exception as exc:
            logger.warning(
                "Notification tick failed for user_id=%s (%s)", user.id, type(exc).__name__
            )


async def cleanup_notification_log() -> None:
    from datetime import UTC

    async with session_scope() as session:
        removed = await NotificationsFacade(session).cleanup(datetime.now(UTC).date())
    if removed:
        logger.info("Removed %s old notification log rows", removed)
