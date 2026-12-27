import asyncio
from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.bot.scheduler.jobs import due_actions
from backend.core.errors import InvalidInput
from backend.core.facades.admin import AdminFacade
from backend.core.facades.notifications import NotificationsFacade
from backend.core.facades.tasks import TasksFacade
from backend.core.facades.users import UsersFacade
from backend.core.models import (
    Broadcast,
    NotificationLog,
    Task,
    User,
)
from backend.core.models import (
    NotificationKind as Kind,
)
from backend.core.models import (
    NotificationStatus as Status,
)


async def test_delivery_interruption_and_cooldown_keep_cursor(session):
    user = await UsersFacade(session).upsert_from_telegram(101)
    admin = AdminFacade(session)
    await admin.bootstrap(101)
    job = await admin.broadcast(user.id, uuid4(), "body")
    job_id = job.id
    with pytest.raises(asyncio.CancelledError):
        async with admin.delivery() as attempt:
            assert attempt.tg_id == 101
            raise asyncio.CancelledError()
    async with admin.delivery() as attempt:
        assert attempt.tg_id == 101
        # Simulate a rate limit without acknowledgement.
    async with admin.delivery() as attempt:
        assert attempt.tg_id == 101
        attempt.success = True
    async with admin.delivery() as attempt:
        assert attempt is None
    finished = await session.get(Broadcast, job_id)
    assert finished.finished and finished.sent == 1 and finished.failed == 0


async def test_blocked_recipient_is_counted_once(session):
    user = await UsersFacade(session).upsert_from_telegram(101)
    admin = AdminFacade(session)
    await admin.bootstrap(101)
    job = await admin.broadcast(user.id, uuid4(), "body")
    async with admin.delivery() as attempt:
        attempt.success = False
        attempt.blocked = True
    async with admin.delivery() as attempt:
        assert attempt is None
    assert not user.is_active
    assert job.failed == 1 and job.sent == 0


async def test_stale_notification_and_rate_limit_recovered_once(session, make_user):
    user = await make_user()
    facade = NotificationsFacade(session)
    args = user.id, Kind.EVENING, datetime.now(UTC).date()
    assert await facade.claim(*args)
    assert not await facade.claim(*args)
    await session.execute(
        update(NotificationLog)
        .where(NotificationLog.user_id == user.id)
        .values(created_at=datetime.now(UTC) - timedelta(minutes=3))
    )
    assert await facade.claim(*args)
    await facade.finish(*args, Status.FAILED, "TelegramRetryAfter")
    assert await facade.claim(*args)
    await facade.finish(*args, Status.SENT)
    await facade.finish(*args, Status.FAILED, "TelegramRetryAfter")
    assert not await facade.claim(*args)
    assert (
        await session.scalar(
            select(NotificationLog.status).where(NotificationLog.user_id == user.id)
        )
        == Status.SENT
    )


async def test_midnight_grace_period_uses_original_local_day(session, make_user):
    user = await make_user(
        timezone="Asia/Jakarta", evening_time=time(23, 58), evening_reminders_enabled=True
    )
    now = datetime(2026, 1, 1, 17, 2, tzinfo=UTC)
    assert due_actions(user, now) == [(Kind.EVENING, now.date())]
    assert due_actions(user, now + timedelta(minutes=6)) == []
    assert due_actions(user, now - timedelta(minutes=5)) == []


async def test_explicit_setting_is_idempotent(session):
    users = UsersFacade(session)
    await users.upsert_from_telegram(101)
    field = "task_reminders_enabled"
    assert (await users.set_reminder(101, field, True)).task_reminders_enabled
    assert await users.set_reminder(101, field, True) is None
    assert not (await users.set_reminder(101, field, False)).task_reminders_enabled
    with pytest.raises(InvalidInput):
        await users.set_reminder(101, "is_active", False)


async def test_concurrent_deadline_edits_validate_latest_window(test_engine):
    # Two individually valid patches would form an invalid interval together.
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    start = datetime(2027, 1, 1, tzinfo=UTC)
    async with factory() as session:
        user = User(tg_id=uuid4().int % 2**50 + 100000)
        session.add(user)
        await session.commit()
        user_id = user.id
    try:
        async with factory() as session:
            task = await TasksFacade(session).create(
                user_id, title="race", deadline_at=start, deadline_end_at=start + timedelta(hours=4)
            )

        async def patch(field, hours):
            async with factory() as session:
                return await TasksFacade(session).update(
                    user_id, task.id, {field: start + timedelta(hours=hours)}
                )

        results = await asyncio.gather(
            patch("deadline_at", 3), patch("deadline_end_at", 1), return_exceptions=True
        )
        assert sum(isinstance(x, InvalidInput) for x in results) == 1
        assert sum(isinstance(x, Task) for x in results) == 1
    finally:
        async with factory.begin() as session:
            await session.execute(delete(Task).where(Task.user_id == user_id))
            await session.execute(delete(User).where(User.id == user_id))


async def test_scheduler_repeated_tick_sends_once_and_skips_empty_deadlines(
    session, make_user, monkeypatch
):
    from contextlib import asynccontextmanager
    from unittest.mock import AsyncMock

    from backend.bot.scheduler import jobs

    @asynccontextmanager
    async def scope():
        yield session

    monkeypatch.setattr(jobs, "session_scope", scope)
    user = await make_user(morning_reminders_enabled=True, task_reminders_enabled=True)
    day = datetime.now(UTC).date()
    session.add(
        Task(user_id=user.id, title="<important>", deadline_at=datetime.combine(day, time(12), UTC))
    )
    await session.commit()
    bot = AsyncMock()
    for _ in range(2):
        await jobs.notify(bot, user, Kind.MORNING, day)
        await jobs.notify(bot, user, Kind.DEADLINE, day)
    bot.send_message.assert_awaited_once()
    assert "<important>" in bot.send_message.await_args.args[1]
    assert bot.send_message.await_args.kwargs["parse_mode"] is None
