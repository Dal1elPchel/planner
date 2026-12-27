from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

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
        try:
            if not 1 <= limit <= PAGE_SIZE_MAX or offset < 0:
                raise InvalidInput("Invalid pagination")
            result = await self.repository.list_for_user(
                user_id, kind=kind, limit=limit, offset=offset
            )
            await self.session.commit()
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def get(self, user_id: int, reflection_id: int) -> Reflection:
        try:
            item = await self.repository.get_for_user(user_id, reflection_id)
            if item is None:
                raise NotFound("Reflection not found")
            await self.session.commit()
            return item
        except Exception:
            await self.session.rollback()
            raise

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
        try:
            user = await self.users.get_by_id(user_id)
            if user is None:
                raise NotFound("User not found")
            kind = ReflectionKind(kind)
            body = self._body(body)
            topic = self._topic(topic)
            self._validate_fields(kind, topic, mood)
            if not await self.repository.lock_user(user_id):
                raise NotFound("User not found")
            if await self.repository.count_for_user(user_id) >= MAX_REFLECTIONS:
                raise QuotaExceeded("Reflection limit reached")
            when = entry_date or datetime.now(ZoneInfo(user.timezone)).date()
            item = await self.repository.create(
                user_id, kind=kind, topic=topic, body=body, mood=mood, entry_date=when
            )
            await self.session.commit()
            return item
        except IntegrityError as exc:
            await self.session.rollback()
            raise Conflict("A daily review already exists for this date") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def update(
        self, user_id: int, reflection_id: int, changes: dict[str, object]
    ) -> Reflection:
        try:
            allowed = {"kind", "topic", "body", "mood", "entry_date"}
            if not changes or changes.keys() - allowed:
                raise InvalidInput("Invalid reflection fields")
            item = await self.repository.get_for_user(user_id, reflection_id, for_update=True)
            if item is None:
                raise NotFound("Reflection not found")
            values = dict(changes)
            kind = ReflectionKind(values.get("kind", item.kind))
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
            await self.session.commit()
            return updated
        except IntegrityError as exc:
            await self.session.rollback()
            raise Conflict("A daily review already exists for this date") from exc
        except Exception:
            await self.session.rollback()
            raise

    async def delete(self, user_id: int, reflection_id: int) -> None:
        try:
            if not await self.repository.delete(user_id, reflection_id):
                raise NotFound("Reflection not found")
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def random_topic(self) -> str:
        try:
            topic = await self.repository.random_topic()
            if topic is None:
                await self.repository.seed_topics(STATIC_TOPICS)
                topic = await self.repository.random_topic()
            await self.session.commit()
            return topic or STATIC_TOPICS[0]
        except Exception:
            await self.session.rollback()
            raise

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
        if mood is not None and (not isinstance(mood, int) or not 1 <= mood <= 5):
            raise InvalidInput("Mood must be between 1 and 5")
