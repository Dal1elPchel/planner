from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import Habit, Task


async def expect_integrity_error(
    session: AsyncSession, statement: str, parameters: dict[str, object]
) -> None:
    with pytest.raises(IntegrityError):
        async with session.begin_nested():
            await session.execute(text(statement), parameters)


@pytest.mark.parametrize("priority", ["urgent"])
async def test_task_priority_check_constraint(session, make_user, priority):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO tasks (user_id, title, priority) VALUES (:user_id, 'invalid', :priority)",
        {"user_id": user.id, "priority": priority},
    )


async def test_task_deadline_keeps_time_and_timezone(session, make_user):
    user = await make_user(timezone="Europe/Moscow")
    deadline_at = datetime(2026, 11, 15, 15, 30, tzinfo=UTC)
    task = Task(user_id=user.id, title="report", deadline_at=deadline_at)
    session.add(task)
    await session.flush()
    await session.refresh(task)

    assert task.deadline_at == deadline_at


@pytest.mark.parametrize(("period", "target"), [("week", 8), ("year", 367)])
async def test_habit_target_check_constraint(session, make_user, period, target):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO habits (user_id, title, period, target) "
        "VALUES (:user_id, 'invalid', :period, :target)",
        {"user_id": user.id, "period": period, "target": target},
    )


async def test_habit_check_day_is_unique(session, make_user):
    user = await make_user()
    habit = Habit(user_id=user.id, title="walking", target=7, period="week")
    session.add(habit)
    await session.flush()
    checked_on = date(2026, 1, 1)
    await session.execute(
        text("INSERT INTO habit_checks (habit_id, checked_on) VALUES (:habit_id, :day)"),
        {"habit_id": habit.id, "day": checked_on},
    )
    await expect_integrity_error(
        session,
        "INSERT INTO habit_checks (habit_id, checked_on) VALUES (:habit_id, :day)",
        {"habit_id": habit.id, "day": checked_on},
    )


async def test_done_task_requires_completed_at(session, make_user):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO tasks (user_id, title, status) VALUES (:user_id, 'invalid', 'done')",
        {"user_id": user.id},
    )


async def test_task_status_enum_check_constraint(session, make_user):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO tasks (user_id, title, status) VALUES (:user_id, 'invalid', 'bogus')",
        {"user_id": user.id},
    )


async def test_habit_color_check_constraint(session, make_user):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO habits (user_id, title, period, target, color) "
        "VALUES (:user_id, 'invalid', 'week', 1, 'red')",
        {"user_id": user.id},
    )


async def test_reflection_mood_check_constraint(session, make_user):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO reflections (user_id, kind, topic, body, mood, entry_date) "
        "VALUES (:user_id, 'topic', 'topic', 'body', 9, :entry_date)",
        {"user_id": user.id, "entry_date": date(2026, 1, 1)},
    )


async def test_topic_reflection_requires_topic(session, make_user):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO reflections (user_id, kind, body, entry_date) "
        "VALUES (:user_id, 'topic', 'body', :entry_date)",
        {"user_id": user.id, "entry_date": date(2026, 1, 1)},
    )


async def test_free_note_reflection_does_not_require_topic(session, make_user):
    user = await make_user()

    result = await session.execute(
        text(
            "INSERT INTO reflections (user_id, kind, body, entry_date) "
            "VALUES (:user_id, 'note', 'A free note', :entry_date) "
            "RETURNING kind, topic"
        ),
        {"user_id": user.id, "entry_date": date(2026, 1, 1)},
    )

    assert result.one() == ("note", None)


async def test_only_one_daily_review_per_day(session, make_user):
    user = await make_user()
    values = {
        "user_id": user.id,
        "kind": "daily_review",
        "body": "daily review",
        "entry_date": date(2026, 1, 1),
    }
    statement = text(
        "INSERT INTO reflections (user_id, kind, body, entry_date) "
        "VALUES (:user_id, :kind, :body, :entry_date)"
    )
    await session.execute(statement, values)
    await expect_integrity_error(session, statement.text, values)


async def test_telegram_id_is_unique(session, make_user):
    user = await make_user()
    await expect_integrity_error(
        session,
        "INSERT INTO users (tg_id) VALUES (:tg_id)",
        {"tg_id": user.tg_id},
    )


async def test_deleting_user_cascades_to_tasks(session, make_user):
    user = await make_user()
    session.add(Task(user_id=user.id, title="temporary task"))
    await session.flush()

    await session.delete(user)
    await session.flush()

    remaining = await session.scalar(select(func.count()).select_from(Task))
    assert remaining == 0
