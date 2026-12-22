from datetime import UTC, date, datetime

from sqlalchemy import select

from backend.core.facades.notifications import NotificationsFacade
from backend.core.models import NotificationKind, NotificationLog, NotificationStatus, Task


async def test_notification_claim_is_idempotent_and_tracks_status(session, make_user):
    user = await make_user()
    facade = NotificationsFacade(session)
    day = date(2026, 11, 17)
    assert await facade.claim(user.id, NotificationKind.MORNING, day)
    assert not await facade.claim(user.id, NotificationKind.MORNING, day)
    await facade.finish(user.id, NotificationKind.MORNING, day, NotificationStatus.SENT)
    result = await session.execute(select(NotificationLog))
    log = result.scalar_one()
    assert log.status == NotificationStatus.SENT
    assert log.sent_at is not None


async def test_tasks_due_are_selected_in_user_local_date(session, make_user):
    user = await make_user(timezone="Europe/Moscow")
    session.add(
        Task(user_id=user.id, title="Due", deadline_at=datetime(2026, 11, 17, 15, 0, tzinfo=UTC))
    )
    session.add(
        Task(
            user_id=user.id, title="Outside", deadline_at=datetime(2026, 11, 17, 21, 0, tzinfo=UTC)
        )
    )
    await session.flush()
    tasks = await NotificationsFacade(session).tasks_due_local_day(user, date(2026, 11, 17))
    assert [task.title for task in tasks] == ["Due"]
