"""Run with PLANNER_LOAD_TEST=1 and pytest -s. No real Telegram or production connection."""

import asyncio
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from time import perf_counter
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import insert

from backend.bot.scheduler import deadlines
from backend.core.models import Task


@pytest.mark.skipif(os.getenv("PLANNER_LOAD_TEST") != "1", reason="optional load measurement")
async def test_simultaneous_deadlines(session, make_user, monkeypatch, request):
    users = [await make_user(task_reminders_enabled=True) for _ in range(100)]
    future = datetime.now(UTC) + timedelta(days=1)
    await session.execute(
        insert(Task),
        [
            dict(user_id=user.id, title="future", deadline_at=future)
            for user in users
            for _ in range(100)
        ],
    )
    at = datetime.now(UTC)
    await session.execute(
        insert(Task), [dict(user_id=user.id, title="due", deadline_at=at) for user in users]
    )
    await session.commit()

    @asynccontextmanager
    async def scope():
        yield session

    monkeypatch.setattr(deadlines, "session_scope", scope)
    latencies = []
    recipients = set()

    async def send(tg_id, text, **kwargs):
        await asyncio.sleep(0.05)
        recipients.add(tg_id)
        latencies.append(perf_counter() - start)

    bot = AsyncMock()
    bot.send_message.side_effect = send
    start = perf_counter()
    await deadlines.dispatch_deadlines(bot)
    await deadlines.dispatch_deadlines(bot)
    assert len(recipients) == len(latencies) == 100
    assert max(latencies) < 60
    report = request.config.pluginmanager.getplugin("terminalreporter")
    if report:
        report.write_line(
            f"deadline load p50={latencies[49]:.3f}s p95={latencies[94]:.3f}s "
            f"max={latencies[-1]:.3f}s"
        )
