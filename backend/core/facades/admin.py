from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.errors import Conflict, Forbidden, Frozen, InvalidInput, NotFound, RateLimited
from backend.core.models import Admin, Broadcast
from backend.core.models import AdminPermission as Permission
from backend.core.repositories.admin import AdminRepository
from backend.core.repositories.users import UsersRepository


@dataclass
class Delivery:
    tg_id: int
    body: str
    success: bool | None = None
    blocked: bool = False


class AdminFacade:
    def __init__(self, session: AsyncSession) -> None:
        self.db = session
        self.repo = AdminRepository(session)
        self.users = UsersRepository(session)

    async def bootstrap(self, tg_id: int) -> None:
        if not 0 < tg_id < 2**52:
            raise InvalidInput("Invalid Telegram ID")
        async with self.db.begin():
            state = await self.repo.lock()
            if await self.repo.members():
                raise Conflict("Администратор уже назначен")
            user = await self.users.get_by_tg_id(tg_id)
            if user is None:
                user = await self.users.upsert_from_telegram(
                    tg_id, None, None, None, from_bot=False
                )
            self.db.add(Admin(user_id=user.id, permissions=[p.value for p in Permission]))
            await self.db.flush()
            state.owner_id = user.id

    async def notice(self) -> str | None:
        async with self.db.begin():
            return await self.repo.notice()

    async def require_open(self) -> None:
        if notice := await self.notice():
            raise Frozen(notice)

    async def status(self, user_id: int) -> dict:
        async with self.db.begin():
            return {
                "is_admin": await self.db.get(Admin, user_id) is not None,
                "notice": await self.repo.notice(),
            }

    async def _authorize(self, user_id: int, permission: Permission | None = None) -> Admin:
        admin = await self.db.get(Admin, user_id, populate_existing=True)
        if not admin or (permission and permission not in admin.permissions):
            raise Forbidden("Нет права на это действие.")
        return admin

    async def panel(self, user_id: int) -> dict:
        async with self.db.begin():
            actor = await self._authorize(user_id)
            members = await self.repo.members()
            owner = await self.repo.owner()
            count, _ = await self.repo.audience()
            latest = await self.repo.latest() if Permission.BROADCAST in actor.permissions else None
            return {
                "members": [
                    {
                        "tg_id": u.tg_id,
                        "username": u.username,
                        "name": u.first_name,
                        "permissions": a.permissions,
                        "is_owner": u.id == owner,
                        "self": u.id == user_id,
                    }
                    for a, u in members
                ],
                "notice": await self.repo.notice(),
                "audience": count,
                "latest": latest,
            }

    async def change(
        self,
        user_id: int,
        action: Permission | None,
        tg_id: int | None = None,
        permissions: set[Permission] | None = None,
    ) -> None:
        async with self.db.begin():
            state = await self.repo.lock()
            actor = await self._authorize(user_id, action)
            if action is None:
                target = actor
            else:
                user = await self.users.get_by_tg_id(tg_id)
                if user is None:
                    raise NotFound("Пользователь не найден. Попросите его отправить /start и /id.")
                if user.id == user_id:
                    raise Forbidden(
                        "Себе права менять нельзя. Для выхода выберите «Выйти из админки»."
                    )
                target = await self.db.get(Admin, user.id, populate_existing=True)
                if action == Permission.ADD:
                    if target:
                        raise Conflict("Пользователь уже администратор.")
                    target = Admin(user_id=user.id, permissions=[])
                    self.db.add(target)
                if not target:
                    raise NotFound("Администратор не найден.")
            if target.user_id == state.owner_id:
                raise Forbidden("Сначала владелец должен передать управление.")
            if action in (None, Permission.REMOVE):
                if len(await self.repo.members()) <= 1:
                    raise Conflict("Последний администратор не может выйти.")
                await self.db.delete(target)
            else:
                new = {p.value for p in permissions or set()}
                if not (new ^ set(target.permissions)) <= set(actor.permissions):
                    raise Forbidden("Можно менять только те права, которые есть у вас.")
                target.permissions = sorted(new)

    async def transfer(self, user_id: int, tg_id: int) -> None:
        async with self.db.begin():
            state = await self.repo.lock()
            await self._authorize(user_id)
            if state.owner_id != user_id:
                raise Forbidden("Только владелец может передать управление.")
            user = await self.users.get_by_tg_id(tg_id)
            target = await self.db.get(Admin, user.id, populate_existing=True) if user else None
            if not target or target.user_id == user_id:
                raise InvalidInput("Выберите другого администратора.")
            target.permissions = [p.value for p in Permission]
            state.owner_id = target.user_id

    async def freeze(self, user_id: int, notice: str | None) -> None:
        async with self.db.begin():
            state = await self.repo.lock()
            await self._authorize(user_id, Permission.FREEZE)
            if notice is not None and not 1 <= len(notice.strip()) <= 1000:
                raise InvalidInput("Введите текст для пользователей.")
            state.notice = notice.strip() if notice else None

    async def broadcast(self, user_id: int, key: UUID, body: str) -> Broadcast:
        async with self.db.begin():
            await self.repo.lock()
            await self._authorize(user_id, Permission.BROADCAST)
            body = body.strip()
            if not 1 <= len(body) <= 3000:
                raise InvalidInput("Нужно от 1 до 3000 символов.")
            existing = await self.repo.existing(str(key))
            if existing:
                if existing.author_id != user_id or existing.body != body:
                    raise Conflict("Запрос уже использован.")
                return existing
            if await self.repo.recent_broadcasts(user_id) >= 3:
                raise RateLimited()
            if await self.repo.pending():
                raise Conflict("Дождитесь завершения текущей рассылки.")
            count, last = await self.repo.audience()
            if not count:
                raise Conflict("Сейчас нет получателей.")
            job = Broadcast(author_id=user_id, request_id=str(key), body=body, last_id=last)
            self.db.add(job)
            return job

    @asynccontextmanager
    async def delivery(self) -> AsyncIterator[Delivery | None]:
        """Hold one broadcast row until the bounded send completes. Roll back on interruption."""
        async with self.db.begin():
            job = await self.repo.pending(skip_locked=True)
            if job is None:
                yield None
                return
            user = await self.repo.recipient(job)
            if user is None:
                job.finished = True
                yield None
                return
            attempt = Delivery(user.tg_id, job.body)
            yield attempt
            if attempt.success is None:
                return
            if attempt.blocked:
                await self.users.set_active_by_tg_id(user.tg_id, False)
            job.cursor = user.id
            if attempt.success:
                job.sent += 1
            else:
                job.failed += 1
