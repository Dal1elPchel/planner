from datetime import date

import pytest

from backend.core.errors import InvalidInput, NotFound, QuotaExceeded
from backend.core.facades.habits import HabitsFacade
from backend.core.limits import MAX_ACTIVE_HABITS
from backend.core.models import HabitPeriod


async def test_habits_create_list_checks_and_delete(session, make_user):
    user = await make_user()
    facade = HabitsFacade(session)
    habit = await facade.create(
        user.id, title="  Reading ", target=5, period=HabitPeriod.MONTH, color="#aabbcc"
    )
    await facade.set_check(user.id, habit.id, date.today(), checked=True)
    rows = await facade.list(user.id)
    assert rows[0]["habit"].title == "Reading"
    assert rows[0]["habit"].color == "#AABBCC"
    await facade.delete(user.id, habit.id)
    assert await facade.list(user.id) == []


async def test_habit_ownership_and_period_window(session, make_user):
    owner, other = await make_user(), await make_user()
    habit = await HabitsFacade(session).create(
        owner.id, title="Read", target=3, period=HabitPeriod.WEEK
    )
    with pytest.raises(NotFound):
        await HabitsFacade(session).update(other.id, habit.id, {"title": "Changed"})
    assert HabitsFacade._window(HabitPeriod.WEEK, date(2026, 11, 18)) == (
        date(2026, 11, 16),
        date(2026, 11, 22),
    )
    assert HabitsFacade._window(HabitPeriod.MONTH, date(2026, 2, 10)) == (
        date(2026, 2, 1),
        date(2026, 2, 28),
    )


async def test_habit_quota_and_invalid_target(session, make_user):
    user = await make_user()
    facade = HabitsFacade(session)
    for index in range(MAX_ACTIVE_HABITS):
        await facade.create(user.id, title=f"Habit {index}", target=1, period=HabitPeriod.WEEK)
    with pytest.raises(QuotaExceeded):
        await facade.create(user.id, title="Too many", target=1, period=HabitPeriod.WEEK)
    with pytest.raises(InvalidInput):
        facade._validate_target(8, HabitPeriod.WEEK)


async def test_habit_check_is_idempotent_and_rejects_future(session, make_user):
    user = await make_user()
    facade = HabitsFacade(session)
    habit = await facade.create(user.id, title="Read", target=5, period=HabitPeriod.MONTH)
    today = date.today()
    await facade.set_check(user.id, habit.id, today, checked=True)
    await facade.set_check(user.id, habit.id, today, checked=True)
    assert len((await facade.list(user.id, on=today))[0]["checks"]) == 1
    with pytest.raises(InvalidInput):
        await facade.set_check(user.id, habit.id, date(2999, 1, 1), checked=True)
