from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.db import transaction
from backend.core.errors import Conflict, InvalidInput, NotFound, QuotaExceeded
from backend.core.limits import (
    MAX_REFLECTIONS,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
    REFLECTION_BODY_MAX,
)
from backend.core.models import Reflection, ReflectionKind
from backend.core.repositories.reflections import ReflectionsRepository
from backend.core.repositories.users import UsersRepository

STATIC_TOPICS = [
    "Какие 5 качеств мне в себе нравятся?",
    "За что я могу поблагодарить себя сегодня?",
    "Что помогло мне почувствовать спокойствие?",
    "Что я узнал о себе на этой неделе?",
    "Какой небольшой шаг приблизил меня к важной цели?",
]


@asynccontextmanager
async def reflection_write(session: AsyncSession) -> AsyncIterator[None]:
    try:
        async with transaction(session):
            yield
    except IntegrityError as exc:
        cause = exc.orig.__cause__
        if getattr(cause, "constraint_name", None) != "uq_reflections_daily_review_per_day":
            raise
        raise Conflict("A daily review already exists for this date") from exc


class ReflectionsFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = ReflectionsRepository(session)
        self.users = UsersRepository(session)

    async def list(
        self,
        user_id: int,
        *,
        kind: ReflectionKind | None = None,
        limit: int = PAGE_SIZE_DEFAULT,
        offset: int = 0,
    ) -> tuple[list[Reflection], int]:
        async with transaction(self.session):
            if not 1 <= limit <= PAGE_SIZE_MAX or offset < 0:
                raise InvalidInput("Invalid pagination")
            result = await self.repository.list_for_user(
                user_id, kind=kind, limit=limit, offset=offset
            )
            return result

    async def get(self, user_id: int, reflection_id: int) -> Reflection:
        async with transaction(self.session):
            item = await self.repository.get_for_user(user_id, reflection_id)
            if item is None:
                raise NotFound("Reflection not found")
            return item

    async def create(
        self,
        user_id: int,
        *,
        kind: ReflectionKind,
        body: str,
        topic: str | None = None,
        mood: int | None = None,
        entry_date: date | None = None,
    ) -> Reflection:
        async with reflection_write(self.session):
            user = await self.users.get_by_id(user_id, for_update=True)
            if user is None:
                raise NotFound("User not found")
            kind = self._kind(kind)
            body = self._body(body)
            topic = self._topic(topic)
            self._validate_fields(kind, topic, mood)
            if await self.repository.count_for_user(user_id) >= MAX_REFLECTIONS:
                raise QuotaExceeded("Reflection limit reached")
            when = entry_date or datetime.now(ZoneInfo(user.timezone)).date()
            item = await self.repository.create(
                user_id, kind=kind, topic=topic, body=body, mood=mood, entry_date=when
            )
            return item

    async def update(
        self, user_id: int, reflection_id: int, changes: dict[str, object]
    ) -> Reflection:
        async with reflection_write(self.session):
            allowed = {"kind", "topic", "body", "mood", "entry_date"}
            if not changes or changes.keys() - allowed:
                raise InvalidInput("Invalid reflection fields")
            item = await self.repository.get_for_user(user_id, reflection_id, for_update=True)
            if item is None:
                raise NotFound("Reflection not found")
            values = dict(changes)
            if "entry_date" in values and not isinstance(values["entry_date"], date):
                raise InvalidInput("Invalid entry date")
            kind = self._kind(values.get("kind", item.kind))
            topic = self._topic(values.get("topic", item.topic))
            mood = values.get("mood", item.mood)
            self._validate_fields(kind, topic, mood)
            if "body" in values:
                values["body"] = self._body(values["body"])
            if "kind" in values:
                values["kind"] = kind
            if "topic" in values:
                values["topic"] = topic
            updated = await self.repository.update(user_id, reflection_id, values)
            if updated is None:
                raise NotFound("Reflection not found")
            return updated

    async def delete(self, user_id: int, reflection_id: int) -> None:
        async with transaction(self.session):
            if not await self.repository.delete(user_id, reflection_id):
                raise NotFound("Reflection not found")

    async def random_topic(self) -> str:
        async with transaction(self.session):
            topic = await self.repository.random_topic()
            if topic is None:
                await self.repository.seed_topics(STATIC_TOPICS)
                topic = await self.repository.random_topic()
            return topic or STATIC_TOPICS[0]

    @staticmethod
    def _kind(value: object) -> ReflectionKind:
        try:
            return ReflectionKind(value)
        except (TypeError, ValueError) as exc:
            raise InvalidInput("Invalid reflection kind") from exc

    @staticmethod
    def _body(value: object) -> str:
        if not isinstance(value, str) or not value.strip() or len(value) > REFLECTION_BODY_MAX:
            raise InvalidInput("Invalid reflection body")
        return value.strip()

    @staticmethod
    def _topic(value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
            raise InvalidInput("Invalid reflection topic")
        return value.strip()

    @staticmethod
    def _validate_fields(kind: ReflectionKind, topic: str | None, mood: object) -> None:
        if kind == ReflectionKind.TOPIC and topic is None:
            raise InvalidInput("Topic is required for topic reflections")
        if kind != ReflectionKind.TOPIC and topic is not None:
            raise InvalidInput("Topic is only valid for topic reflections")
        if mood is not None and (
            isinstance(mood, bool) or not isinstance(mood, int) or not 1 <= mood <= 5
        ):
            raise InvalidInput("Mood must be between 1 and 5")
