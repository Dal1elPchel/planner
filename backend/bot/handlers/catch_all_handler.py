from aiogram import F, Router, types

from backend.bot.keyboards import open_planner_keyboard
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade

router = Router(name="catch_all")
HELP_TEXT = "Пока не понимаю эту команду. Откройте планировщик кнопкой ниже."


@router.message(F.chat.type == "private")
async def catch_all_message(message: types.Message) -> None:
    async with session_scope() as session:
        if notice := await AdminFacade(session).notice():
            await message.answer(notice, parse_mode=None)
            return
    await message.answer(
        HELP_TEXT,
        reply_markup=open_planner_keyboard(get_settings().webapp_url),
    )


@router.callback_query()
async def catch_all_callback(callback: types.CallbackQuery) -> None:
    if isinstance(callback.message, types.Message) and callback.message.chat.type == "private":
        await callback.answer()
        await catch_all_message(callback.message)
        return
    await callback.answer("Планировщик доступен в личном чате с ботом.")
