from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.errors import InvalidInput, NotFound, QuotaExceeded
from backend.core.limits import (
    MAX_ACTIVE_TASKS,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
    TASK_DESCRIPTION_MAX,
    TASK_TITLE_MAX,
)
from backend.core.models import Task, TaskPriority, TaskStatus
from backend.core.repositories.tasks import TasksRepository

UPDATE_FIELDS = {
    "title",
    "description",
    "priority",
    "deadline_at",
    "deadline_end_at",
    "status",
}


class TasksFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = TasksRepository(session)

    async def list(
        self,
        user_id: int,
        *,
        status: TaskStatus | None = None,
        deadline_from: datetime | None = None,
        deadline_to: datetime | None = None,
        limit: int = PAGE_SIZE_DEFAULT,
        offset: int = 0,
    ) -> tuple[list[Task], int]:
        try:
            self._validate_user_id(user_id)
            self._validate_pagination(limit, offset)
            self._validate_deadline_range(deadline_from, deadline_to)
            result = await self.repository.list_for_user(
                user_id,
                status=status,
                deadline_from=self._as_utc(deadline_from),
                deadline_to=self._as_utc(deadline_to),
                limit=limit,
                offset=offset,
            )
            await self.session.commit()
            return result
        except Exception:
            await self.session.rollback()
            raise

    async def get(self, user_id: int, task_id: int) -> Task:
        try:
            self._validate_ids(user_id, task_id)
            task = await self.repository.get_for_user(user_id, task_id)
            if task is None:
                raise NotFound("Task not found")
            await self.session.commit()
            return task
        except Exception:
            await self.session.rollback()
            raise

    async def create(
        self,
        user_id: int,
        *,
        title: str,
        description: str | None = None,
        priority: TaskPriority = TaskPriority.LOW,
        deadline_at: datetime | None = None,
        deadline_end_at: datetime | None = None,
    ) -> Task:
        try:
            self._validate_user_id(user_id)
            title = self._validate_title(title)
            description = self._validate_description(description)
            priority = self._validate_priority(priority)
            deadline_at = self._as_utc(deadline_at)
            deadline_end_at = self._as_utc(deadline_end_at)
            self._validate_deadline_window(deadline_at, deadline_end_at)

            if not await self.repository.lock_user(user_id):
                raise NotFound("User not found")
            if await self.repository.count_active(user_id) >= MAX_ACTIVE_TASKS:
                raise QuotaExceeded("Active task limit reached")

            task = await self.repository.create(
                user_id=user_id,
                title=title,
                description=description,
                priority=priority,
                deadline_at=deadline_at,
                deadline_end_at=deadline_end_at,
            )
            await self.session.commit()
            return task
        except Exception:
            await self.session.rollback()
            raise

    async def update(
        self,
        user_id: int,
        task_id: int,
        changes: dict[str, object],
    ) -> Task:
        try:
            self._validate_ids(user_id, task_id)
            if not changes:
                raise InvalidInput("At least one field must be provided")
            unknown_fields = changes.keys() - UPDATE_FIELDS
            if unknown_fields:
                raise InvalidInput("Unknown task field")

            task = await self.repository.get_for_user(user_id, task_id)
            if task is None:
                raise NotFound("Task not found")

            values = dict(changes)
            if "title" in values:
                values["title"] = self._validate_title(values["title"])
            if "description" in values:
                values["description"] = self._validate_description(values["description"])
            if "priority" in values:
                values["priority"] = self._validate_priority(values["priority"])
            if "deadline_at" in values:
                values["deadline_at"] = self._as_utc(values["deadline_at"])
                if values["deadline_at"] is None:
                    values.setdefault("deadline_end_at", None)
            if "deadline_end_at" in values:
                values["deadline_end_at"] = self._as_utc(values["deadline_end_at"])
            self._validate_deadline_window(
                values.get("deadline_at", task.deadline_at),
                values.get("deadline_end_at", task.deadline_end_at),
            )

            new_status = None
            if "status" in values:
                new_status = self._validate_status(values["status"])
                values["status"] = new_status
            if new_status == TaskStatus.ACTIVE and task.status != TaskStatus.ACTIVE:
                if not await self.repository.lock_user(user_id):
                    raise NotFound("User not found")
                if await self.repository.count_active(user_id) >= MAX_ACTIVE_TASKS:
                    raise QuotaExceeded("Active task limit reached")
            if new_status == TaskStatus.DONE and task.status != TaskStatus.DONE:
                values["completed_at"] = datetime.now(UTC)
            elif new_status is not None and new_status != TaskStatus.DONE:
                values["completed_at"] = None

            updated = await self.repository.update_for_user(user_id, task_id, values)
            if updated is None:
                raise NotFound("Task not found")
            await self.session.commit()
            return updated
        except Exception:
            await self.session.rollback()
            raise

    async def delete(self, user_id: int, task_id: int) -> None:
        try:
            self._validate_ids(user_id, task_id)
            if not await self.repository.delete_for_user(user_id, task_id):
                raise NotFound("Task not found")
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    @staticmethod
    def _validate_user_id(user_id: int) -> None:
        if user_id <= 0:
            raise InvalidInput("User ID must be positive")

    @classmethod
    def _validate_ids(cls, user_id: int, task_id: int) -> None:
        cls._validate_user_id(user_id)
        if task_id <= 0:
            raise InvalidInput("Task ID must be positive")

    @staticmethod
    def _validate_pagination(limit: int, offset: int) -> None:
        if not 1 <= limit <= PAGE_SIZE_MAX or offset < 0:
            raise InvalidInput("Invalid pagination values")

    @staticmethod
    def _validate_title(value: object) -> str:
        if not isinstance(value, str):
            raise InvalidInput("Title must be a string")
        title = value.strip()
        if not title:
            raise InvalidInput("Title must not be blank")
        if len(title) > TASK_TITLE_MAX:
            raise InvalidInput("Title is too long")
        return title

    @staticmethod
    def _validate_description(value: object) -> str | None:
        if value is not None and not isinstance(value, str):
            raise InvalidInput("Description must be a string")
        if isinstance(value, str) and len(value) > TASK_DESCRIPTION_MAX:
            raise InvalidInput("Description is too long")
        return value

    @staticmethod
    def _validate_priority(value: object) -> TaskPriority:
        try:
            return TaskPriority(value)
        except (TypeError, ValueError) as exc:
            raise InvalidInput("Unknown task priority") from exc

    @staticmethod
    def _validate_status(value: object) -> TaskStatus:
        try:
            return TaskStatus(value)
        except (TypeError, ValueError) as exc:
            raise InvalidInput("Unknown task status") from exc

    @staticmethod
    def _as_utc(value: object) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise InvalidInput("Deadline must include a timezone")
        return value.astimezone(UTC)

    @staticmethod
    def _validate_deadline_range(
        deadline_from: datetime | None,
        deadline_to: datetime | None,
    ) -> None:
        if deadline_from is not None:
            TasksFacade._as_utc(deadline_from)
        if deadline_to is not None:
            TasksFacade._as_utc(deadline_to)
        if deadline_from and deadline_to and deadline_from > deadline_to:
            raise InvalidInput("deadline_from must not be after deadline_to")

    @staticmethod
    def _validate_deadline_window(
        deadline_at: datetime | None, deadline_end_at: datetime | None
    ) -> None:
        if deadline_end_at is not None and deadline_at is None:
            raise InvalidInput("Deadline start is required for a deadline period")
        if deadline_at and deadline_end_at and deadline_end_at < deadline_at:
            raise InvalidInput("Deadline end must not be before its start")
