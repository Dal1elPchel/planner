from aiogram import F, Router, types

from backend.bot.keyboards import reminders_keyboard
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.users import UsersFacade

router = Router(name="reminders")

SETTINGS_FIELDS = {
    "tasks": ("task_reminders_enabled", "напоминания в момент дедлайна или начала периода задачи"),
    "morning": ("morning_reminders_enabled", "утренние напоминания"),
    "evening": ("evening_reminders_enabled", "вечерние итоги"),
}


@router.callback_query(F.data.startswith("reminders:"), F.message.chat.type == "private")
async def toggle_reminder(callback: types.CallbackQuery) -> None:
    if not isinstance(callback.message, types.Message):
        await callback.answer("Не удалось открыть настройки.", show_alert=True)
        return

    key, _, value = (callback.data or "").removeprefix("reminders:").partition(":")
    setting = SETTINGS_FIELDS.get(key)
    if setting is None:
        await callback.answer("Неизвестная настройка.", show_alert=True)
        return

    attribute, label = setting
    if value not in ("0", "1"):
        await callback.answer("Откройте свежие настройки через /reminders", show_alert=True)
        return
    enabled = value == "1"
    async with session_scope() as session:
        user = await UsersFacade(session).set_reminder(callback.from_user.id, attribute, enabled)
    if user is None:
        await callback.answer("Уже сохранено. Настройки доступны в /reminders.")
        return
    settings = get_settings()
    await callback.message.edit_reply_markup(
        reply_markup=reminders_keyboard(user, settings.webapp_url)
    )
    await callback.answer("Включено" if enabled else "Выключено")

    if enabled:
        await callback.message.answer(
            f"✅ Тестовое уведомление: {label} включены. "
            "Если вы видите это сообщение, бот может отправлять вам уведомления. "
            "Проверьте, что уведомления Telegram не отключены в настройках устройства."
        )
