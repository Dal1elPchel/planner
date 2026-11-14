from aiogram import F, Router, types
from aiogram.filters import CommandStart

from backend.bot.keyboards import open_planner_keyboard
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.users import UsersFacade

router = Router(name="start")


@router.message(CommandStart(), F.chat.type == "private")
async def start_handler(message: types.Message) -> None:
    telegram_user = message.from_user
    if telegram_user is None:
        return

    async with session_scope() as session:
        await UsersFacade(session).upsert_from_telegram(
            tg_id=telegram_user.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name,
            language_code=telegram_user.language_code,
        )

    settings = get_settings()
    if settings.webapp_url:
        await message.answer(
            "Добро пожаловать! Откройте планировщик кнопкой ниже.",
            reply_markup=open_planner_keyboard(settings.webapp_url),
        )
    else:
        await message.answer("Добро пожаловать! Mini App пока не настроен.")
