import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from backend.core.errors import Conflict, QuotaExceeded
from backend.core.facades.habits import HabitsFacade
from backend.core.facades.reflections import ReflectionsFacade
from backend.core.facades.tasks import TasksFacade
from backend.core.models import (
    Habit,
    HabitCheck,
    HabitPeriod,
    Reflection,
    ReflectionKind,
    Task,
    User,
)


@pytest.fixture
async def separate_connections(test_engine):
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory.begin() as session:
        user = User(tg_id=uuid4().int % 2**50 + 100000)
        session.add(user)
        await session.flush()
        user_id = user.id
    try:
        yield factory, user_id
    finally:
        async with factory.begin() as session:
            await session.execute(delete(User).where(User.id == user_id))


@pytest.mark.parametrize("entity", ["tasks", "habits", "reflections", "daily"])
async def test_two_writers_one_slot(separate_connections, monkeypatch, entity):
    factory, uid = separate_connections
    monkeypatch.setattr("backend.core.facades.tasks.MAX_ACTIVE_TASKS", 1)
    monkeypatch.setattr("backend.core.facades.habits.MAX_ACTIVE_HABITS", 1)
    monkeypatch.setattr(
        "backend.core.facades.reflections.MAX_REFLECTIONS", 1 if entity == "reflections" else 10
    )
    model = {"tasks": Task, "habits": Habit, "reflections": Reflection, "daily": Reflection}[entity]
    barrier = asyncio.Barrier(2)

    async def create():
        async with factory() as session:
            await barrier.wait()
            if entity == "tasks":
                return await TasksFacade(session).create(uid, title="test")
            if entity == "habits":
                return await HabitsFacade(session).create(
                    uid, title="test", period=HabitPeriod.WEEK, target=1
                )
            kind = ReflectionKind.DAILY_REVIEW if entity == "daily" else ReflectionKind.NOTE
            return await ReflectionsFacade(session).create(uid, kind=kind, body="test")

    outcomes = await asyncio.gather(create(), create(), return_exceptions=True)
    expected = Conflict if entity == "daily" else QuotaExceeded
    assert sum(isinstance(item, model) for item in outcomes) == 1
    assert sum(isinstance(item, expected) for item in outcomes) == 1
    async with factory() as session:
        assert await session.scalar(select(func.count(model.id)).where(model.user_id == uid)) == 1


async def test_duplicate_checks_across_connections(separate_connections):
    factory, uid = separate_connections
    async with factory() as session:
        habit = await HabitsFacade(session).create(
            uid, title="test", period=HabitPeriod.MONTH, target=7
        )
    day = datetime.now(UTC).date()

    async def set_check(checked):
        async with factory() as session:
            await HabitsFacade(session).set_check(uid, habit.id, day, checked=checked)

    for checked in [True, False]:
        await asyncio.gather(*(set_check(checked) for _ in range(4)))
        async with factory() as session:
            count = await session.scalar(
                select(func.count()).select_from(HabitCheck).where(HabitCheck.habit_id == habit.id)
            )
            assert count == int(checked)
