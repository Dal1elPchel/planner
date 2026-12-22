from aiogram import F, Router, types
from aiogram.filters import Command, CommandStart

from backend.bot.keyboards import reminders_keyboard
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade
from backend.core.facades.users import UsersFacade

router = Router(name="start")


@router.message(CommandStart(), F.chat.type == "private")
async def start_handler(message: types.Message) -> None:
    telegram_user = message.from_user
    if telegram_user is None:
        return

    async with session_scope() as session:
        notice = await AdminFacade(session).notice()
        user = await UsersFacade(session).upsert_from_telegram(
            tg_id=telegram_user.id,
            username=telegram_user.username,
            first_name=telegram_user.first_name,
            language_code=telegram_user.language_code,
        )

    settings = get_settings()
    if notice:
        await message.answer(notice, parse_mode=None)
        return
    text = (
        "Добро пожаловать! Управляйте напоминаниями: задачи с дедлайном, "
        "утро и вечер включаются независимо.\n\n"
        "После включения отправлю тестовое сообщение — "
        "проверьте, что оно пришло, и разрешены ли уведомления Telegram.\n"
        "Позже настройки можно открыть командой /reminders."
    )
    if not settings.webapp_url:
        text += "\n\nMini App пока не настроен."
    await message.answer(text, reply_markup=reminders_keyboard(user, settings.webapp_url))


@router.message(Command("reminders"), F.chat.type == "private")
async def reminders_handler(message: types.Message) -> None:
    telegram_user = message.from_user
    if telegram_user is None:
        return

    async with session_scope() as session:
        if notice := await AdminFacade(session).notice():
            await message.answer(notice, parse_mode=None)
            return
        user = await UsersFacade(session).get_by_telegram_id(telegram_user.id)

    settings = get_settings()
    await message.answer(
        "Настройки уведомлений. Нажмите на тип, чтобы включить или выключить его.\n\n"
        "При включении отправлю тестовое сообщение.",
        reply_markup=reminders_keyboard(user, settings.webapp_url),
    )
