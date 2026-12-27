from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from backend.core.models import User


def open_planner_keyboard(url: str | None) -> InlineKeyboardMarkup | None:
    if not url:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Открыть планировщик",
                    web_app=WebAppInfo(url=url),
                )
            ]
        ]
    )


def reminders_keyboard(user: User, url: str | None = None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if url:
        rows.append([InlineKeyboardButton(text="Открыть планировщик", web_app=WebAppInfo(url=url))])
    rows.extend(
        [
            [
                InlineKeyboardButton(
                    text=f"{'🔔' if user.task_reminders_enabled else '🔕'} В момент дедлайна",
                    callback_data=f"reminders:tasks:{int(not user.task_reminders_enabled)}",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{'🔔' if user.morning_reminders_enabled else '🔕'} Утренние",
                    callback_data=f"reminders:morning:{int(not user.morning_reminders_enabled)}",
                ),
                InlineKeyboardButton(
                    text=f"{'🔔' if user.evening_reminders_enabled else '🔕'} Вечерние",
                    callback_data=f"reminders:evening:{int(not user.evening_reminders_enabled)}",
                ),
            ],
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
