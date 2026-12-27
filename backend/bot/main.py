import asyncio
from datetime import UTC, datetime
from pathlib import Path
from tempfile import gettempdir

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums.parse_mode import ParseMode
from apscheduler.events import EVENT_JOB_EXECUTED, JobExecutionEvent
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from backend.bot.handlers import routers
from backend.bot.middlewares.errors import ErrorMiddleware
from backend.bot.middlewares.maintenance import MaintenanceMiddleware
from backend.bot.middlewares.throttling import ThrottlingMiddleware
from backend.bot.scheduler.broadcasts import dispatch_broadcasts
from backend.bot.scheduler.deadlines import dispatch_deadlines
from backend.bot.scheduler.jobs import cleanup_notification_log, dispatch_notifications
from backend.core.config import get_settings
from backend.core.limits import DEADLINE_TICK_SECONDS, NOTIFICATION_TICK_SECONDS
from backend.core.observability import configure_logging


def record_tick(event: JobExecutionEvent) -> None:
    if event.job_id == "deadline_tick":
        Path(gettempdir(), "planner-deadlines").touch()
    if event.job_id == "notification_tick":
        Path(gettempdir(), "planner-tick").touch()


async def main() -> None:
    configure_logging("bot", get_settings().log_level)
    dp = Dispatcher()
    error_middleware = ErrorMiddleware()
    throttling_middleware = ThrottlingMiddleware()
    for observer in (dp.message, dp.callback_query):
        observer.outer_middleware(error_middleware)
        observer.outer_middleware(throttling_middleware)
        observer.middleware(MaintenanceMiddleware())
    for router in routers:
        dp.include_router(router)

    async with Bot(
        token=get_settings().bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    ) as bot:
        scheduler = AsyncIOScheduler(timezone="UTC")
        scheduler.add_listener(record_tick, EVENT_JOB_EXECUTED)
        scheduler.add_job(
            dispatch_broadcasts,
            IntervalTrigger(seconds=5),
            args=[bot],
            id="broadcasts",
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            dispatch_deadlines,
            IntervalTrigger(seconds=DEADLINE_TICK_SECONDS),
            args=[bot],
            id="deadline_tick",
            next_run_time=datetime.now(UTC),
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            dispatch_notifications,
            IntervalTrigger(seconds=NOTIFICATION_TICK_SECONDS),
            args=[bot],
            id="notification_tick",
            next_run_time=datetime.now(UTC),
            max_instances=1,
            coalesce=True,
        )
        scheduler.add_job(
            cleanup_notification_log,
            IntervalTrigger(hours=24),
            id="notification_cleanup",
            max_instances=1,
            coalesce=True,
        )
        scheduler.start()
        try:
            await bot.delete_webhook(drop_pending_updates=False)
            await dp.start_polling(bot)
        finally:
            scheduler.shutdown(wait=False)


if __name__ == "__main__":
    asyncio.run(main())
