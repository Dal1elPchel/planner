from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from backend.bot.scheduler import deadlines
from backend.core.facades.notifications import NotificationsFacade
from backend.core.models import NotificationStatus, PlannerState, Task, TaskReminder, TaskStatus


async def test_same_minute_separate_tasks_and_restart(session, make_user, monkeypatch):
    user = await make_user(task_reminders_enabled=True, timezone="Asia/Jakarta")
    now = datetime.now(UTC) - timedelta(seconds=1)
    session.add_all(
        [
            Task(user_id=user.id, title="<one>", deadline_at=now),
            Task(
                user_id=user.id,
                title="two",
                deadline_at=now,
                deadline_end_at=now + timedelta(hours=1),
            ),
        ]
    )
    await session.commit()

    @asynccontextmanager
    async def scope():
        yield session

    monkeypatch.setattr(deadlines, "session_scope", scope)
    bot = AsyncMock()
    for _ in range(2):
        await deadlines.dispatch_deadlines(bot)
    messages = [call.args[1] for call in bot.send_message.await_args_list]
    assert len(messages) == 2
    assert "<one>" in messages[0] and "two" not in messages[0]
    assert "Начало" in messages[1] and "two" in messages[1]
    assert all((now + timedelta(hours=7)).strftime("%H:%M") in text for text in messages)
    assert (await session.scalars(select(TaskReminder.outcome))).all() == ["sent", "sent"]


async def test_postpone_and_recheck_before_send(session, make_user):
    user = await make_user(task_reminders_enabled=True)
    now = datetime(2027, 1, 1, 17, 5, tzinfo=UTC)
    task = Task(user_id=user.id, title="move", deadline_at=now)
    session.add(task)
    await session.flush()
    facade = NotificationsFacade(session)
    assert await facade.deadlines(now) == [(task.id, user.id, now)]
    later = now + timedelta(minutes=1)
    task.deadline_at = later
    await session.commit()
    assert await facade.reserve_task(task.id, now, now) is None
    assert await facade.deadlines(now) == []
    assert await facade.reserve_task(task.id, later, later)
    assert not await facade.reserve_task(task.id, later, later)
    await facade.finish_task(task.id, later, NotificationStatus.FAILED, retry=True)
    assert await facade.reserve_task(task.id, later, later)
    await facade.finish_task(task.id, later, NotificationStatus.SENT)
    task.deadline_at = now
    await session.commit()
    assert await facade.reserve_task(task.id, now, later)


@pytest.mark.parametrize(
    "reason",
    ["done", "cancelled", "deleted", "frozen", "disabled", "blocked", "late", "missing", "future"],
)
async def test_skip_ineligible_task(session, make_user, reason):
    user = await make_user(task_reminders_enabled=True)
    now = datetime.now(UTC)
    task = Task(user_id=user.id, title="skip", deadline_at=now)
    session.add(task)
    await session.flush()
    facade = NotificationsFacade(session)
    assert await facade.deadlines(now)
    if reason == "done":
        task.status = TaskStatus.DONE
        task.completed_at = now
    elif reason == "cancelled":
        task.status = TaskStatus.CANCELLED
    elif reason == "deleted":
        await session.delete(task)
    elif reason == "frozen":
        (await session.get(PlannerState, 1)).notice = "maintenance"
    elif reason == "disabled":
        user.task_reminders_enabled = False
    elif reason == "blocked":
        user.is_active = False
    elif reason == "late":
        task.deadline_at = now - timedelta(minutes=11)
    elif reason == "future":
        task.deadline_at = now + timedelta(seconds=1)
    else:
        task.deadline_at = None
    await session.commit()
    assert not await facade.deadlines(now)
    assert not await facade.reserve_task(task.id, now, now)
