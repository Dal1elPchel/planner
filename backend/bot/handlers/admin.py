from html import escape
from uuid import UUID, uuid4

from aiogram import F, Router, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from backend.core.config import get_settings
from backend.core.db import session_scope
from backend.core.errors import DomainError, Forbidden
from backend.core.facades.admin import AdminFacade
from backend.core.facades.users import UsersFacade

router = Router(name="admin")
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")


async def panel(tg_id: int) -> dict:
    async with session_scope() as session:
        user = await UsersFacade(session).get_by_telegram_id(tg_id)
        return await AdminFacade(session).panel(user.id)


def can_send(data: dict) -> bool:
    return any(m["self"] and "broadcast" in m["permissions"] for m in data["members"])


@router.message(Command("id"), flags={"during_maintenance": True})
async def show_id(message: types.Message) -> None:
    tg = message.from_user
    async with session_scope() as session:
        await UsersFacade(session).upsert_from_telegram(
            tg.id, tg.username, tg.first_name, tg.language_code
        )
    await message.answer(f"Ваш Telegram ID — <code>{message.from_user.id}</code>")


@router.message(Command("admin"), flags={"during_maintenance": True})
async def show_panel(message: types.Message, state: FSMContext) -> None:
    await state.clear()
    try:
        data = await panel(message.from_user.id)
    except DomainError:
        await message.answer("Панель доступна только администраторам.")
        return
    url = get_settings().webapp_url
    buttons = []
    if url:
        buttons.append(
            [
                InlineKeyboardButton(
                    text="Панель администратора",
                    web_app=WebAppInfo(url=url + ("&" if "?" in url else "?") + "tab=admin"),
                )
            ]
        )
    if can_send(data):
        buttons.append([InlineKeyboardButton(text="Написать всем", callback_data="crm:write")])
    status = "Заморожен\n" + escape(data["notice"]) if data["notice"] else "Работает"
    lines = [f"<b>Планировщик</b> · {status}", f"Доступных чатов — {data['audience']}"]
    if job := data["latest"]:
        label = "завершена" if job.finished else "идёт"
        lines.append(f"Рассылка №{job.id} {label} · отправлено {job.sent} · ошибок {job.failed}")
    lines.append("\n<b>Администраторы</b>")
    for m in data["members"]:
        url = f"https://t.me/{m['username']}" if m["username"] else f"tg://user?id={m['tg_id']}"
        name = escape(m["name"] or m["username"] or str(m["tg_id"]))
        if m["is_owner"]:
            name += " · владелец"
        if len("\n".join(lines)) > 3000:
            await message.answer("\n".join(lines))
            lines = []
        lines.append(f'• <a href="{escape(url)}">{name}</a> · <code>{m["tg_id"]}</code>')
    await message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons) if buttons else None,
    )


@router.callback_query(F.data == "crm:write", flags={"during_maintenance": True})
async def write(callback: types.CallbackQuery, state: FSMContext) -> None:
    try:
        if not can_send(await panel(callback.from_user.id)):
            raise Forbidden()
    except DomainError:
        await callback.answer("Нет права на рассылку.", show_alert=True)
        return
    await state.clear()
    await state.set_state("announcement")
    await callback.answer()
    await callback.message.answer(
        "Пришлите текст до 3000 символов. Сначала покажу предпросмотр. Для отмены — /cancel."
    )


@router.message(Command("cancel"), flags={"during_maintenance": True})
async def cancel(message: types.Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("Действие отменено.")


@router.message(
    StateFilter("announcement"), F.text, ~F.text.startswith("/"), flags={"during_maintenance": True}
)
async def preview(message: types.Message, state: FSMContext) -> None:
    body = message.text.strip()
    if not 1 <= len(body) <= 3000:
        await message.answer("Введите от 1 до 3000 символов.")
        return
    try:
        data = await panel(message.from_user.id)
        if not can_send(data):
            raise Forbidden()
    except DomainError:
        await state.clear()
        await message.answer("Нет права на рассылку.")
        return
    key = str(uuid4())
    await state.set_state("confirm")
    await state.set_data({"key": key, "body": body})
    await message.answer(
        f"Предпросмотр · доступных чатов {data['audience']}\n\n{body}",
        parse_mode=None,
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="Отправить всем", callback_data="crm:send:" + key),
                    InlineKeyboardButton(text="Отмена", callback_data="crm:cancel:" + key),
                ]
            ]
        ),
    )


@router.callback_query(
    F.data.startswith("crm:send:") | F.data.startswith("crm:cancel:"),
    flags={"during_maintenance": True},
)
async def confirm(callback: types.CallbackQuery, state: FSMContext) -> None:
    draft = await state.get_data()
    _, action, key = callback.data.split(":", 2)
    if draft.get("key") != key:
        await callback.answer("Черновик устарел. Откройте /admin.", show_alert=True)
        return
    text = "Рассылка отменена."
    if action == "send":
        try:
            async with session_scope() as session:
                user = await UsersFacade(session).get_by_telegram_id(callback.from_user.id)
                job = await AdminFacade(session).broadcast(user.id, UUID(key), draft["body"])
                text = f"Рассылка №{job.id} принята. Результат — /admin."
        except DomainError as exc:
            await callback.answer(exc.message, show_alert=True)
            return
    await state.clear()
    await callback.answer()
    await callback.message.edit_text(text)


@router.my_chat_member(F.chat.type == "private")
async def update_access(event: types.ChatMemberUpdated) -> None:
    async with session_scope() as session:
        facade = UsersFacade(session)
        if event.new_chat_member.status in ("kicked", "left"):
            await facade.mark_blocked(event.chat.id)
        elif event.new_chat_member.status == "member":
            await facade.mark_unblocked(event.chat.id)
