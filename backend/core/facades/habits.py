import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.db import transaction
from backend.core.errors import InvalidInput, NotFound, QuotaExceeded
from backend.core.limits import (
    HABIT_CHECK_MAX_AGE_DAYS,
    MAX_ACTIVE_HABITS,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
)
from backend.core.models import Habit, HabitPeriod
from backend.core.repositories.habits import HabitsRepository
from backend.core.repositories.users import UsersRepository


class HabitsFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = HabitsRepository(session)
        self.users = UsersRepository(session)

    async def list(
        self,
        user_id: int,
        *,
        on: date | None = None,
        include_archived: bool = False,
        limit: int = PAGE_SIZE_DEFAULT,
        offset: int = 0,
    ) -> list[dict[str, object]]:
        async with transaction(self.session):
            self._pagination(limit, offset)
            user = await self.users.get_by_id(user_id)
            if user is None:
                raise NotFound("User not found")
            local_today = on or datetime.now(ZoneInfo(user.timezone)).date()
            habits = await self.repository.list_for_user(
                user_id, include_archived=include_archived, limit=limit, offset=offset
            )
            bounds = [self._window(h.period, local_today) for h in habits]
            month_start = local_today.replace(day=1)
            month_end = local_today.replace(day=monthrange(local_today.year, local_today.month)[1])
            checks = await self.repository.checks_for(
                [h.id for h in habits],
                min(month_start, min((a for a, _ in bounds), default=local_today)),
                max(month_end, max((b for _, b in bounds), default=local_today)),
            )
            by_habit: dict[int, list[date]] = {h.id: [] for h in habits}
            month_by_habit: dict[int, list[date]] = {h.id: [] for h in habits}
            bounds_by_habit = {habit.id: bounds[index] for index, habit in enumerate(habits)}
            for check in checks:
                start, end = bounds_by_habit[check.habit_id]
                if start <= check.checked_on <= end:
                    by_habit[check.habit_id].append(check.checked_on)
                if month_start <= check.checked_on <= month_end:
                    month_by_habit[check.habit_id].append(check.checked_on)
            return [
                {
                    "habit": h,
                    "window_start": bounds[i][0],
                    "window_end": bounds[i][1],
                    "checks": by_habit[h.id],
                    "month_checks": month_by_habit[h.id],
                }
                for i, h in enumerate(habits)
            ]

    async def create(
        self, user_id: int, *, title: str, target: int, period: HabitPeriod, color: str = "#6C63FF"
    ) -> Habit:
        async with transaction(self.session):
            title = self._title(title)
            period = self._period(period)
            self._validate_target(target, period)
            color = self._color(color)
            if await self.users.get_by_id(user_id, for_update=True) is None:
                raise NotFound("User not found")
            if await self.repository.count_active(user_id) >= MAX_ACTIVE_HABITS:
                raise QuotaExceeded("Active habit limit reached")
            item = await self.repository.create(
                user_id, title=title, target=target, period=period, color=color
            )
            return item

    async def update(self, user_id: int, habit_id: int, changes: dict[str, object]) -> Habit:
        async with transaction(self.session):
            allowed = {"title", "target", "period", "color", "archived"}
            if not changes or changes.keys() - allowed:
                raise InvalidInput("Invalid habit fields")
            if await self.users.get_by_id(user_id, for_update=True) is None:
                raise NotFound("User not found")
            item = await self.repository.get_for_user(user_id, habit_id, for_update=True)
            if item is None:
                raise NotFound("Habit not found")
            values = dict(changes)
            if "archived" in values and not isinstance(values["archived"], bool):
                raise InvalidInput("Invalid archive flag")
            if "title" in values:
                values["title"] = self._title(values["title"])
            period = self._period(values.get("period", item.period))
            target = values.get("target", item.target)
            self._validate_target(target, period)
            if "period" in values:
                values["period"] = period
            if "color" in values:
                values["color"] = self._color(values["color"])
            if values.get("archived") is False and item.archived:
                if await self.repository.count_active(user_id) >= MAX_ACTIVE_HABITS:
                    raise QuotaExceeded("Active habit limit reached")
            updated = await self.repository.update(user_id, habit_id, values)
            if updated is None:
                raise NotFound("Habit not found")
            return updated

    async def delete(self, user_id: int, habit_id: int) -> None:
        async with transaction(self.session):
            if not await self.repository.delete(user_id, habit_id):
                raise NotFound("Habit not found")

    async def set_check(
        self, user_id: int, habit_id: int, checked_on: date, *, checked: bool
    ) -> None:
        async with transaction(self.session):
            item = await self.repository.get_for_user(user_id, habit_id, for_update=True)
            if item is None:
                raise NotFound("Habit not found")
            user = await self.users.get_by_id(user_id)
            local_today = datetime.now(ZoneInfo(user.timezone)).date()
            if checked_on > local_today or checked_on < local_today - timedelta(
                days=HABIT_CHECK_MAX_AGE_DAYS
            ):
                raise InvalidInput("Check date is outside the allowed range")
            if checked:
                await self.repository.set_check(habit_id, checked_on)
            else:
                await self.repository.remove_check(habit_id, checked_on)

    @staticmethod
    def _period(value: object) -> HabitPeriod:
        try:
            return HabitPeriod(value)
        except (TypeError, ValueError) as exc:
            raise InvalidInput("Invalid habit period") from exc

    @staticmethod
    def _window(period: HabitPeriod, on: date) -> tuple[date, date]:
        if period == HabitPeriod.WEEK:
            start = on - timedelta(days=on.weekday())
            return start, start + timedelta(days=min(6, (date.max - start).days))
        if period == HabitPeriod.MONTH:
            return on.replace(day=1), on.replace(day=monthrange(on.year, on.month)[1])
        return date(on.year, 1, 1), date(on.year, 12, 31)

    @staticmethod
    def _pagination(limit: int, offset: int) -> None:
        if not 1 <= limit <= PAGE_SIZE_MAX or offset < 0:
            raise InvalidInput("Invalid pagination")

    @staticmethod
    def _title(value: object) -> str:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
            raise InvalidInput("Invalid habit title")
        return value.strip()

    @staticmethod
    def _color(value: object) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise InvalidInput("Invalid habit color")
        return value.upper()

    @staticmethod
    def _validate_target(target: object, period: HabitPeriod) -> None:
        maximum = {HabitPeriod.WEEK: 7, HabitPeriod.MONTH: 31, HabitPeriod.YEAR: 366}[period]
        if isinstance(target, bool) or not isinstance(target, int) or not 1 <= target <= maximum:
            raise InvalidInput("Target is outside period limits")
