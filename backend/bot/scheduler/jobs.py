import logging
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot

from backend.bot.keyboards import open_planner_keyboard
from backend.bot.scheduler.delivery import sender
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade
from backend.core.facades.notifications import NotificationsFacade
from backend.core.facades.users import UsersFacade
from backend.core.limits import DEADLINE_REMINDER_HOUR
from backend.core.models import NotificationKind as Kind
from backend.core.models import NotificationStatus, User

logger = logging.getLogger(__name__)
WINDOW = timedelta(minutes=10)
MESSAGES = {
    Kind.MORNING: "Доброе утро! Пора спланировать день. Откройте задачи в планировщике.",
    Kind.EVENING: "Время подвести итоги дня и записать мысли.",
    Kind.DEADLINE: "Напоминание о задачах на завтра.",
}


def due_actions(user: User, now: datetime) -> list[tuple[Kind, date]]:
    zone = ZoneInfo(user.timezone)
    today = now.astimezone(zone).date()
    actions = []
    for kind, enabled, clock in (
        (Kind.MORNING, user.morning_reminders_enabled, user.morning_time),
        (Kind.EVENING, user.evening_reminders_enabled, user.evening_time),
        (Kind.DEADLINE, user.task_reminders_enabled, time(DEADLINE_REMINDER_HOUR)),
    ):
        if not enabled:
            continue
        for day in (today, today - timedelta(days=1)):
            scheduled = datetime.combine(day, clock.replace(second=0, microsecond=0), zone)
            if timedelta() <= now.astimezone(UTC) - scheduled.astimezone(UTC) < WINDOW:
                actions.append((kind, day))
    return actions


async def notify(bot: Bot, user: User, kind: Kind, day: date) -> None:
    async with session_scope() as session:
        facade = NotificationsFacade(session)
        message = MESSAGES[kind]
        if kind in (Kind.MORNING, Kind.DEADLINE):
            target = day if kind == Kind.MORNING else day + timedelta(days=1)
            tasks = await facade.tasks_due_local_day(user, target)
            if not tasks and kind == Kind.DEADLINE:
                return
            if tasks:
                message += "\n\n" + "\n".join(f"• {task.title}" for task in tasks[:10])
        url = get_settings().webapp_url
        tab = "reflections" if kind == Kind.EVENING else "tasks"
        keyboard = open_planner_keyboard(
            f"{url}{'&' if '?' in url else '?'}tab={tab}" if url else None
        )
        if not await facade.claim(user.id, kind, day):
            return
        result = await sender.send(bot, user.tg_id, message, keyboard)
        await facade.finish(user.id, kind, day, result.status, result.error)
        if result.status == NotificationStatus.BLOCKED:
            await UsersFacade(session).mark_blocked(user.tg_id)


async def dispatch_notifications(bot: Bot) -> None:
    after = 0
    while not sender.paused:
        async with session_scope() as session:
            if await AdminFacade(session).notice():
                return
            users = await NotificationsFacade(session).users(after)
        if not users:
            break
        after = users[-1].id
        await dispatch_page(bot, users)


async def dispatch_page(bot: Bot, users: list[User]) -> None:
    for user in users:
        if sender.paused:
            break
        try:
            for kind, day in due_actions(user, datetime.now(UTC)):
                await notify(bot, user, kind, day)
        except Exception as exc:
            logger.error("Notification tick failed (%s)", type(exc).__name__)


async def cleanup_notification_log() -> None:
    async with session_scope() as session:
        removed = await NotificationsFacade(session).cleanup(datetime.now(UTC).date())
    if removed:
        logger.info("Removed %s old notification log rows", removed)
