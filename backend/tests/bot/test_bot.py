from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.methods import SendMessage
from aiogram.types import InlineKeyboardMarkup

from backend.bot import keyboards
from backend.bot.handlers import catch_all_router, reminders_router, routers, start_router
from backend.bot.handlers import start_handler as start_handler_module
from backend.bot.middlewares.errors import ErrorMiddleware
from backend.bot.middlewares.throttling import ThrottlingMiddleware
from backend.core.facades.users import UsersFacade
from backend.core.repositories.users import UsersRepository


def test_start_router_precedes_catch_all_router():
    assert routers == (start_router, reminders_router, catch_all_router)


def test_webapp_keyboard_requires_configured_url():
    assert keyboards.open_planner_keyboard(None) is None
    markup = keyboards.open_planner_keyboard("https://planner.example")
    assert isinstance(markup, InlineKeyboardMarkup)
    assert markup.inline_keyboard[0][0].web_app.url == "https://planner.example"


async def test_start_upserts_telegram_user_and_shows_webapp_button(session, monkeypatch):
    @asynccontextmanager
    async def test_session_scope():
        yield session

    monkeypatch.setattr(start_handler_module, "session_scope", test_session_scope)
    monkeypatch.setattr(
        start_handler_module,
        "get_settings",
        lambda: SimpleNamespace(webapp_url="https://planner.example"),
    )
    message = SimpleNamespace(
        from_user=SimpleNamespace(
            id=812345,
            username="planner_user",
            first_name="Planner",
            language_code="ru",
        ),
        answer=AsyncMock(),
    )

    await start_handler_module.start_handler(message)

    user = await UsersRepository(session).get_by_tg_id(812345)
    assert user is not None
    assert user.username == "planner_user"
    reply_markup = message.answer.await_args.kwargs["reply_markup"]
    assert reply_markup.inline_keyboard[0][0].web_app.url == "https://planner.example"


async def test_throttling_middleware_suppresses_rapid_updates():
    middleware = ThrottlingMiddleware()
    event = SimpleNamespace(from_user=SimpleNamespace(id=42))
    calls = 0

    async def handler(_event, _data):
        nonlocal calls
        calls += 1
        return "handled"

    first = await middleware(handler, event, {})
    second = await middleware(handler, event, {})

    assert first == "handled"
    assert second is None
    assert calls == 1


async def test_forbidden_error_marks_telegram_user_inactive(session, monkeypatch):
    user = await UsersFacade(session).upsert_from_telegram(765432)

    @asynccontextmanager
    async def test_session_scope():
        yield session

    import backend.bot.middlewares.errors as error_middleware_module

    monkeypatch.setattr(error_middleware_module, "session_scope", test_session_scope)
    event = SimpleNamespace(from_user=SimpleNamespace(id=user.tg_id))

    async def forbidden_handler(_event, _data):
        from aiogram.exceptions import TelegramForbiddenError

        raise TelegramForbiddenError(
            method=SendMessage(chat_id=user.tg_id, text="test"),
            message="forbidden",
        )

    await ErrorMiddleware()(forbidden_handler, event, {})

    updated_user = await UsersRepository(session).get_by_tg_id(user.tg_id)
    assert updated_user is not None
    assert updated_user.is_active is False


async def test_error_middleware_does_not_log_exception_message(monkeypatch):
    import backend.bot.middlewares.errors as error_middleware_module

    logged_messages = []
    monkeypatch.setattr(
        error_middleware_module.logger,
        "error",
        lambda message, *args: logged_messages.append(message % args),
    )

    async def failing_handler(_event, _data):
        raise RuntimeError("sensitive test data")

    await ErrorMiddleware()(failing_handler, SimpleNamespace(), {})

    assert logged_messages == ["Unhandled bot update (RuntimeError)"]
