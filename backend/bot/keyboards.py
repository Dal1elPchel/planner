from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo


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
