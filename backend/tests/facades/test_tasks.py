from datetime import UTC, datetime, timedelta

import pytest

from backend.core.errors import InvalidInput, NotFound, QuotaExceeded
from backend.core.facades.tasks import TasksFacade
from backend.core.limits import MAX_ACTIVE_TASKS
from backend.core.models import TaskPriority, TaskStatus


async def test_create_task_uses_defaults_and_normalizes_title(session, make_user):
    user = await make_user()

    task = await TasksFacade(session).create(user.id, title="  Write plan  ")

    assert task.title == "Write plan"
    assert task.status == TaskStatus.ACTIVE
    assert task.priority == TaskPriority.LOW
    assert task.deadline_at is None
    assert task.completed_at is None


@pytest.mark.parametrize("title", ["   ", "x" * 201])
async def test_create_rejects_invalid_title(session, make_user, title):
    user = await make_user()

    with pytest.raises(InvalidInput):
        await TasksFacade(session).create(user.id, title=title)


async def test_create_rejects_naive_deadline(session, make_user):
    user = await make_user()

    with pytest.raises(InvalidInput, match="timezone"):
        await TasksFacade(session).create(
            user.id,
            title="Task",
            deadline_at=datetime(2026, 11, 16, 18, 0),
        )


async def test_create_unknown_user_returns_not_found(session):
    with pytest.raises(NotFound):
        await TasksFacade(session).create(987654, title="Task")


async def test_list_filters_paginates_and_isolates_users(session, make_user):
    user = await make_user()
    other = await make_user()
    facade = TasksFacade(session)
    deadline = datetime(2026, 11, 16, 18, 0, tzinfo=UTC)
    await facade.create(user.id, title="First", deadline_at=deadline)
    await facade.create(user.id, title="Second", priority=TaskPriority.HIGH)
    await facade.create(other.id, title="Private")

    items, total = await facade.list(
        user.id,
        status=TaskStatus.ACTIVE,
        deadline_from=deadline - timedelta(minutes=1),
        deadline_to=deadline + timedelta(minutes=1),
        limit=1,
        offset=0,
    )

    assert total == 1
    assert [task.title for task in items] == ["First"]


async def test_list_rejects_invalid_deadline_range(session, make_user):
    user = await make_user()

    with pytest.raises(InvalidInput):
        await TasksFacade(session).list(
            user.id,
            deadline_from=datetime(2026, 11, 17, tzinfo=UTC),
            deadline_to=datetime(2026, 11, 16, tzinfo=UTC),
        )


async def test_get_hides_task_owned_by_another_user(session, make_user):
    owner = await make_user()
    stranger = await make_user()
    task = await TasksFacade(session).create(owner.id, title="Private")

    with pytest.raises(NotFound):
        await TasksFacade(session).get(stranger.id, task.id)


async def test_update_changes_fields_and_completion_timestamp(session, make_user):
    user = await make_user()
    facade = TasksFacade(session)
    task = await facade.create(user.id, title="Task")
    deadline = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)

    done = await facade.update(
        user.id,
        task.id,
        {
            "title": "Updated",
            "priority": TaskPriority.HIGH,
            "deadline_at": deadline,
            "status": TaskStatus.DONE,
        },
    )
    completion_time = done.completed_at
    reopened = await facade.update(user.id, task.id, {"status": TaskStatus.ACTIVE})

    assert done.title == "Updated"
    assert done.priority == TaskPriority.HIGH
    assert done.deadline_at == deadline
    assert completion_time is not None
    assert reopened.status == TaskStatus.ACTIVE
    assert reopened.completed_at is None


async def test_update_can_clear_optional_fields(session, make_user):
    user = await make_user()
    facade = TasksFacade(session)
    task = await facade.create(
        user.id,
        title="Task",
        description="Details",
        deadline_at=datetime(2026, 11, 16, 15, 0, tzinfo=UTC),
    )

    updated = await facade.update(
        user.id,
        task.id,
        {"description": None, "deadline_at": None},
    )

    assert updated.description is None
    assert updated.deadline_at is None


@pytest.mark.parametrize(
    "changes",
    [{}, {"unknown": "value"}, {"title": " "}, {"priority": "urgent"}, {"status": None}],
)
async def test_update_rejects_invalid_changes(session, make_user, changes):
    user = await make_user()
    task = await TasksFacade(session).create(user.id, title="Task")

    with pytest.raises(InvalidInput):
        await TasksFacade(session).update(user.id, task.id, changes)


async def test_update_hides_foreign_task(session, make_user):
    owner = await make_user()
    stranger = await make_user()
    task = await TasksFacade(session).create(owner.id, title="Private")

    with pytest.raises(NotFound):
        await TasksFacade(session).update(stranger.id, task.id, {"title": "Changed"})


async def test_delete_hides_foreign_task(session, make_user):
    owner = await make_user()
    stranger = await make_user()
    task = await TasksFacade(session).create(owner.id, title="Private")
    owner_id = owner.id
    task_id = task.id

    with pytest.raises(NotFound):
        await TasksFacade(session).delete(stranger.id, task_id)

    assert (await TasksFacade(session).get(owner_id, task_id)).title == "Private"


async def test_active_task_quota_is_enforced(session, make_user):
    user = await make_user()
    facade = TasksFacade(session)
    for index in range(MAX_ACTIVE_TASKS):
        await facade.create(user.id, title=f"Task {index}")

    with pytest.raises(QuotaExceeded):
        await facade.create(user.id, title="One too many")


async def test_reactivating_task_respects_active_quota(session, make_user):
    user = await make_user()
    facade = TasksFacade(session)
    completed = await facade.create(user.id, title="Completed")
    await facade.update(user.id, completed.id, {"status": TaskStatus.DONE})
    for index in range(MAX_ACTIVE_TASKS):
        await facade.create(user.id, title=f"Task {index}")

    with pytest.raises(QuotaExceeded):
        await facade.update(user.id, completed.id, {"status": TaskStatus.ACTIVE})


async def test_delete_removes_task(session, make_user):
    user = await make_user()
    facade = TasksFacade(session)
    task = await facade.create(user.id, title="Temporary")

    await facade.delete(user.id, task.id)

    with pytest.raises(NotFound):
        await facade.get(user.id, task.id)
