import asyncio
import json
import logging
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.methods import SendMessage

from backend.bot.scheduler.delivery import TelegramSender
from backend.core.models import NotificationStatus
from backend.core.observability import EventFormatter


async def test_flood_control_defers_following_sends():
    bot = AsyncMock()
    sender = TelegramSender()
    bot.send_message.side_effect = TelegramRetryAfter(
        method=SendMessage(chat_id=1, text="x"), message="limit", retry_after=60
    )
    assert (await sender.send(bot, 1, "x")).retry
    assert (await sender.send(bot, 2, "y")).retry
    bot.send_message.assert_awaited_once()
    sender.resume_at = 0
    bot.send_message.side_effect = None
    assert (await sender.send(bot, 1, "<title>")).status == NotificationStatus.SENT
    assert bot.send_message.await_args.kwargs["parse_mode"] is None


async def test_block_and_ambiguous_failure_do_not_trigger_immediate_retry():
    bot = AsyncMock()
    sender = TelegramSender()
    bot.send_message.side_effect = TelegramForbiddenError(
        method=SendMessage(chat_id=1, text="x"), message="blocked"
    )
    assert (await sender.send(bot, 1, "x")).status == NotificationStatus.BLOCKED
    bot.send_message.side_effect = TimeoutError()
    result = await sender.send(bot, 2, "x")
    assert result.status == NotificationStatus.FAILED and not result.retry and sender.paused
    assert bot.send_message.await_count == 2


async def test_cancelled_send_propagates():
    bot = AsyncMock()
    bot.send_message.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await TelegramSender().send(bot, 1, "x")


def test_logs_do_not_include_raw_library_messages_or_tracebacks():
    exc = RuntimeError("private-text")
    record = logging.LogRecord(
        "uvicorn.error", logging.ERROR, "file", 1, "private-url", (), (type(exc), exc, None)
    )
    event = EventFormatter("api").format(record)
    assert "private" not in event
    assert json.loads(event)["exception"] == "RuntimeError"
