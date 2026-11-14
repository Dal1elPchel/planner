import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums.parse_mode import ParseMode

from backend.bot.handlers import routers
from backend.bot.middlewares.errors import ErrorMiddleware
from backend.bot.middlewares.throttling import ThrottlingMiddleware
from backend.core.config import get_settings


async def main():
    logging.basicConfig(
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
    )
    dp = Dispatcher()
    error_middleware = ErrorMiddleware()
    throttling_middleware = ThrottlingMiddleware()
    for observer in (dp.message, dp.callback_query):
        observer.outer_middleware(error_middleware)
        observer.outer_middleware(throttling_middleware)
    for router in routers:
        dp.include_router(router)

    async with Bot(
        token=get_settings().bot_token.get_secret_value(),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    ) as bot:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
