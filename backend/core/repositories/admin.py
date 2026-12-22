from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import Admin, Broadcast, PlannerState, User


class AdminRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def lock(self) -> PlannerState:
        return (
            await self.db.scalars(
                select(PlannerState).with_for_update().execution_options(populate_existing=True)
            )
        ).one()

    async def owner(self) -> int | None:
        return await self.db.scalar(select(PlannerState.owner_id))

    async def notice(self) -> str | None:
        return await self.db.scalar(select(PlannerState.notice))

    async def members(self) -> list[tuple[Admin, User]]:
        rows = await self.db.execute(
            select(Admin, User).join(User, User.id == Admin.user_id).order_by(Admin.user_id)
        )
        return [(a, u) for a, u in rows]

    async def audience(self) -> tuple[int, int]:
        row = (
            await self.db.execute(
                select(func.count(User.id), func.max(User.id)).where(User.is_active)
            )
        ).one()
        return row[0], row[1] or 0

    async def recent_broadcasts(self, author_id: int) -> int:
        return (
            await self.db.scalar(
                select(func.count(Broadcast.id)).where(
                    Broadcast.author_id == author_id,
                    Broadcast.created_at > func.now() - timedelta(minutes=1),
                )
            )
            or 0
        )

    async def latest(self) -> Broadcast | None:
        return await self.db.scalar(select(Broadcast).order_by(Broadcast.id.desc()).limit(1))

    async def pending(self) -> Broadcast | None:
        return await self.db.scalar(
            select(Broadcast)
            .where(~Broadcast.finished)
            .order_by(Broadcast.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

    async def recipient(self, job: Broadcast) -> User | None:
        return await self.db.scalar(
            select(User)
            .where(
                User.id > job.cursor,
                User.id <= job.last_id,
                User.is_active,
                User.created_at <= job.created_at,
            )
            .order_by(User.id)
            .limit(1)
        )

    async def record(self, job_id: int, success: bool) -> None:
        await self.db.execute(
            update(Broadcast)
            .where(Broadcast.id == job_id)
            .values(sent=Broadcast.sent + int(success), failed=Broadcast.failed + int(not success))
        )

    async def existing(self, key: str) -> Broadcast | None:
        return await self.db.scalar(select(Broadcast).where(Broadcast.request_id == key))
