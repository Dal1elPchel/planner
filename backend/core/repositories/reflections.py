from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import Reflection, ReflectionKind, ReflectionTopic, TopicSource, User


class ReflectionsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_user(self, user_id: int) -> bool:
        return (
            await self.session.scalar(select(User.id).where(User.id == user_id).with_for_update())
            is not None
        )

    async def count_for_user(self, user_id: int) -> int:
        return int(
            await self.session.scalar(
                select(func.count()).select_from(Reflection).where(Reflection.user_id == user_id)
            )
            or 0
        )

    async def list_for_user(
        self, user_id: int, *, kind: ReflectionKind | None, limit: int, offset: int
    ) -> tuple[list[Reflection], int]:
        filters = [Reflection.user_id == user_id]
        if kind is not None:
            filters.append(Reflection.kind == kind)
        total = int(
            await self.session.scalar(select(func.count()).select_from(Reflection).where(*filters))
            or 0
        )
        rows = await self.session.scalars(
            select(Reflection)
            .where(*filters)
            .order_by(Reflection.entry_date.desc(), Reflection.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows.all()), total

    async def get_for_user(
        self, user_id: int, reflection_id: int, *, for_update: bool = False
    ) -> Reflection | None:
        stmt = select(Reflection).where(
            Reflection.user_id == user_id, Reflection.id == reflection_id
        )
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(stmt)

    async def create(self, user_id: int, **values: object) -> Reflection:
        item = Reflection(user_id=user_id, **values)
        self.session.add(item)
        await self.session.flush()
        return item

    async def update(
        self, user_id: int, reflection_id: int, values: dict[str, object]
    ) -> Reflection | None:
        return await self.session.scalar(
            update(Reflection)
            .where(Reflection.user_id == user_id, Reflection.id == reflection_id)
            .values(**values, updated_at=func.now())
            .returning(Reflection)
            .execution_options(populate_existing=True)
        )

    async def delete(self, user_id: int, reflection_id: int) -> bool:
        result = await self.session.execute(
            delete(Reflection).where(Reflection.user_id == user_id, Reflection.id == reflection_id)
        )
        return bool(result.rowcount)

    async def random_topic(self) -> str | None:
        return await self.session.scalar(
            select(ReflectionTopic.prompt)
            .where(ReflectionTopic.is_active.is_(True))
            .order_by(func.random())
            .limit(1)
        )

    async def seed_topics(self, prompts: list[str]) -> None:
        if prompts:
            await self.session.execute(
                insert(ReflectionTopic)
                .values(
                    [
                        {"prompt": prompt, "source": TopicSource.STATIC, "is_active": True}
                        for prompt in prompts
                    ]
                )
                .on_conflict_do_nothing(index_elements=[ReflectionTopic.prompt])
            )
