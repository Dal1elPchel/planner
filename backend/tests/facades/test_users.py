from datetime import time

import pytest

from backend.core.errors import InvalidInput, NotFound
from backend.core.facades.users import UserSettingsUpdate, UsersFacade


async def test_upsert_creates_user_with_defaults(session):
    user = await UsersFacade(session).upsert_from_telegram(123456)

    assert user.timezone == "UTC"
    assert user.level == 1
    assert user.is_active is True
    assert user.morning_time == time(8, 0)
    assert user.evening_time == time(21, 0)


async def test_upsert_updates_profile_without_resetting_settings(session):
    facade = UsersFacade(session)
    user = await facade.upsert_from_telegram(123456, username="old")
    user.timezone = "Europe/Paris"
    user.level = 7
    await session.flush()
    await session.commit()

    updated = await facade.upsert_from_telegram(123456, username="new")

    assert updated.username == "new"
    assert updated.timezone == "Europe/Paris"
    assert updated.level == 7


async def test_upsert_reactivates_blocked_user(session):
    facade = UsersFacade(session)
    user = await facade.upsert_from_telegram(123456)
    await facade.mark_blocked(user.tg_id)

    reactivated = await facade.upsert_from_telegram(user.tg_id)

    assert reactivated.is_active is True


async def test_upsert_truncates_strings_and_converts_empty_username(session):
    facade = UsersFacade(session)
    user = await facade.upsert_from_telegram(
        123456,
        username="u" * 70,
        first_name="f" * 140,
        language_code="l" * 10,
    )

    assert len(user.username) == 64
    assert len(user.first_name) == 128
    assert len(user.language_code) == 8

    updated = await facade.upsert_from_telegram(123456, username="")
    assert updated.username is None


@pytest.mark.parametrize("tg_id", [0, -1])
async def test_upsert_rejects_nonpositive_telegram_id(session, tg_id):
    with pytest.raises(InvalidInput):
        await UsersFacade(session).upsert_from_telegram(tg_id)


async def test_get_unknown_user_raises_not_found(session):
    with pytest.raises(NotFound):
        await UsersFacade(session).get(999999)


async def test_update_settings_accepts_timezone(session):
    facade = UsersFacade(session)
    user = await facade.upsert_from_telegram(123456)

    updated = await facade.update_settings(user.id, UserSettingsUpdate(timezone="Europe/Paris"))

    assert updated.timezone == "Europe/Paris"


@pytest.mark.parametrize("timezone", ["Mars/Base", ""])
async def test_update_settings_rejects_unknown_timezone(session, timezone):
    user = await UsersFacade(session).upsert_from_telegram(123456)

    with pytest.raises(InvalidInput):
        await UsersFacade(session).update_settings(user.id, UserSettingsUpdate(timezone=timezone))


async def test_empty_settings_update_does_not_change_user(session):
    facade = UsersFacade(session)
    user = await facade.upsert_from_telegram(123456)
    original_updated_at = user.updated_at

    unchanged = await facade.update_settings(user.id, UserSettingsUpdate())

    assert unchanged.timezone == "UTC"
    assert unchanged.updated_at == original_updated_at


async def test_partial_settings_update_changes_only_provided_fields(session):
    facade = UsersFacade(session)
    user = await facade.upsert_from_telegram(123456)

    updated = await facade.update_settings(
        user.id,
        UserSettingsUpdate(
            morning_time=time(7, 30),
            morning_reminders_enabled=True,
            task_reminders_enabled=False,
        ),
    )

    assert updated.morning_time == time(7, 30)
    assert updated.morning_reminders_enabled is True
    assert updated.task_reminders_enabled is False
    assert updated.timezone == "UTC"
    assert updated.evening_time == time(21, 0)


async def test_mark_blocked_ignores_unknown_telegram_id(session):
    await UsersFacade(session).mark_blocked(999999)
