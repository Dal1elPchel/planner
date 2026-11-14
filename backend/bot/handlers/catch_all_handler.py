from aiogram import F, Router, types

from backend.bot.keyboards import open_planner_keyboard
from backend.core.config import get_settings

router = Router(name="catch_all")
HELP_TEXT = "Пока не понимаю эту команду. Откройте планировщик кнопкой ниже."


@router.message(F.chat.type == "private")
async def catch_all_message(message: types.Message) -> None:
    await message.answer(
        HELP_TEXT,
        reply_markup=open_planner_keyboard(get_settings().webapp_url),
    )


@router.callback_query()
async def catch_all_callback(callback: types.CallbackQuery) -> None:
    if isinstance(callback.message, types.Message) and callback.message.chat.type == "private":
        await callback.answer()
        await callback.message.answer(
            HELP_TEXT,
            reply_markup=open_planner_keyboard(get_settings().webapp_url),
        )
        return
    await callback.answer("Планировщик доступен в личном чате с ботом.")
