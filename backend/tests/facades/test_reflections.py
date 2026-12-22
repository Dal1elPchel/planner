from datetime import date

import pytest

from backend.core.errors import Conflict, InvalidInput, NotFound
from backend.core.facades.reflections import STATIC_TOPICS, ReflectionsFacade
from backend.core.models import ReflectionKind


async def test_reflections_crud_and_ownership(session, make_user):
    owner, other = await make_user(), await make_user()
    owner_id = owner.id
    facade = ReflectionsFacade(session)
    entry = await facade.create(owner_id, kind=ReflectionKind.NOTE, body="  A free note  ")
    entry_id = entry.id
    assert entry.topic is None and entry.body == "A free note"
    updated = await facade.update(owner_id, entry_id, {"body": "Edited"})
    assert updated.body == "Edited"
    with pytest.raises(NotFound):
        await facade.get(other.id, entry_id)
    await facade.delete(owner_id, entry_id)
    assert (await facade.list(owner_id)) == ([], 0)


async def test_topic_reflection_and_random_topic_seed(session, make_user):
    user = await make_user()
    user_id = user.id
    facade = ReflectionsFacade(session)
    entry = await facade.create(
        user_id, kind=ReflectionKind.TOPIC, topic="Question?", body="Answer", mood=4
    )
    assert entry.topic == "Question?" and entry.mood == 4
    assert await facade.random_topic() in STATIC_TOPICS


async def test_daily_review_unique_and_bad_kind_fields(session, make_user):
    user = await make_user()
    user_id = user.id
    facade = ReflectionsFacade(session)
    await facade.create(
        user_id, kind=ReflectionKind.DAILY_REVIEW, body="Summary", entry_date=date(2026, 11, 17)
    )
    with pytest.raises(Conflict):
        await facade.create(
            user_id,
            kind=ReflectionKind.DAILY_REVIEW,
            body="Duplicate",
            entry_date=date(2026, 11, 17),
        )
    with pytest.raises(InvalidInput):
        await facade.create(
            user_id, kind=ReflectionKind.NOTE, topic="Should not be here", body="Note"
        )
    with pytest.raises(InvalidInput):
        await facade.create(user_id, kind=ReflectionKind.TOPIC, body="Missing prompt")
