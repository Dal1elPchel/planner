from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import User


class UsersRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: int, *, for_update: bool = False) -> User | None:
        stmt = select(User).where(User.id == user_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_tg_id(self, tg_id: int) -> User | None:
        result = await self.session.execute(select(User).where(User.tg_id == tg_id))
        return result.scalar_one_or_none()

    async def upsert_from_telegram(
        self,
        tg_id: int,
        username: str | None,
        first_name: str | None,
        language_code: str | None,
        from_bot: bool = True,
    ) -> User:
        statement = (
            insert(User)
            .values(
                tg_id=tg_id,
                username=username,
                first_name=first_name,
                language_code=language_code,
                is_active=from_bot,
            )
            .on_conflict_do_update(
                index_elements=[User.tg_id],
                set_={
                    "username": username,
                    "first_name": first_name,
                    "language_code": language_code,
                    **({"is_active": True} if from_bot else {}),
                    "updated_at": func.now(),
                },
            )
            .returning(User)
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def update(self, user_id: int, values: dict[str, Any]) -> User | None:
        update_values = {**values, "updated_at": func.now()}
        statement = (
            update(User)
            .where(User.id == user_id)
            .values(**update_values)
            .returning(User)
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def set_reminder(self, tg_id: int, field: str, enabled: bool) -> User | None:
        stmt = (
            update(User)
            .where(User.tg_id == tg_id, getattr(User, field) != enabled)
            .values(**{field: enabled}, updated_at=func.now())
            .returning(User)
            .execution_options(populate_existing=True)
        )
        return await self.session.scalar(stmt)

    async def set_active_by_tg_id(self, tg_id: int, is_active: bool) -> bool:
        statement = (
            update(User)
            .where(User.tg_id == tg_id)
            .values(is_active=is_active, updated_at=func.now())
            .returning(User.id)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none() is not None
