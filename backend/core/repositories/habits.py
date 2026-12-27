from datetime import date

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.models import Habit, HabitCheck, HabitPeriod, User


class HabitsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_user(self, user_id: int) -> bool:
        return (
            await self.session.scalar(select(User.id).where(User.id == user_id).with_for_update())
            is not None
        )

    async def count_active(self, user_id: int) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(Habit)
                .where(Habit.user_id == user_id, Habit.archived.is_(False))
            )
            or 0
        )

    async def list_for_user(
        self, user_id: int, *, include_archived: bool, limit: int, offset: int
    ) -> list[Habit]:
        stmt = select(Habit).where(Habit.user_id == user_id)
        if not include_archived:
            stmt = stmt.where(Habit.archived.is_(False))
        return list(
            (await self.session.scalars(stmt.order_by(Habit.id).limit(limit).offset(offset))).all()
        )

    async def get_for_user(
        self, user_id: int, habit_id: int, *, for_update: bool = False
    ) -> Habit | None:
        stmt = select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return await self.session.scalar(stmt)

    async def checks_for(self, habit_ids: list[int], start: date, end: date) -> list[HabitCheck]:
        if not habit_ids:
            return []
        return list(
            (
                await self.session.scalars(
                    select(HabitCheck)
                    .where(
                        HabitCheck.habit_id.in_(habit_ids),
                        HabitCheck.checked_on.between(start, end),
                    )
                    .order_by(HabitCheck.checked_on)
                )
            ).all()
        )

    async def create(
        self, user_id: int, *, title: str, target: int, period: HabitPeriod, color: str
    ) -> Habit:
        item = Habit(user_id=user_id, title=title, target=target, period=period, color=color)
        self.session.add(item)
        await self.session.flush()
        return item

    async def update(self, user_id: int, habit_id: int, values: dict[str, object]) -> Habit | None:
        return await self.session.scalar(
            update(Habit)
            .where(Habit.user_id == user_id, Habit.id == habit_id)
            .values(**values, updated_at=func.now())
            .returning(Habit)
            .execution_options(populate_existing=True)
        )

    async def delete(self, user_id: int, habit_id: int) -> bool:
        result = await self.session.execute(
            delete(Habit).where(Habit.user_id == user_id, Habit.id == habit_id)
        )
        return bool(result.rowcount)

    async def set_check(self, habit_id: int, on: date) -> None:
        await self.session.execute(
            insert(HabitCheck)
            .values(habit_id=habit_id, checked_on=on)
            .on_conflict_do_nothing(index_elements=[HabitCheck.habit_id, HabitCheck.checked_on])
        )

    async def remove_check(self, habit_id: int, on: date) -> None:
        await self.session.execute(
            delete(HabitCheck).where(HabitCheck.habit_id == habit_id, HabitCheck.checked_on == on)
        )
