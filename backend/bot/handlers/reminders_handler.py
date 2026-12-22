from aiogram import F, Router, types

from backend.bot.keyboards import reminders_keyboard
from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.facades.admin import AdminFacade
from backend.core.facades.users import UserSettingsUpdate, UsersFacade

router = Router(name="reminders")

SETTINGS_FIELDS = {
    "tasks": ("task_reminders_enabled", "напоминания за день до дедлайна задач, в 18:00"),
    "morning": ("morning_reminders_enabled", "утренние напоминания"),
    "evening": ("evening_reminders_enabled", "вечерние итоги"),
}


@router.callback_query(F.data.startswith("reminders:"), F.message.chat.type == "private")
async def toggle_reminder(callback: types.CallbackQuery) -> None:
    if not isinstance(callback.message, types.Message):
        await callback.answer("Не удалось открыть настройки.", show_alert=True)
        return

    key = callback.data.removeprefix("reminders:") if callback.data else ""
    setting = SETTINGS_FIELDS.get(key)
    if setting is None:
        await callback.answer("Неизвестная настройка.", show_alert=True)
        return

    attribute, label = setting
    async with session_scope() as session:
        if notice := await AdminFacade(session).notice():
            await callback.answer("Планировщик на паузе.")
            await callback.message.answer(notice, parse_mode=None)
            return
        facade = UsersFacade(session)
        user = await facade.get_by_telegram_id(callback.from_user.id)
        enabled = not getattr(user, attribute)
        user = await facade.update_settings(
            user.id,
            UserSettingsUpdate(**{attribute: enabled}),
        )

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
