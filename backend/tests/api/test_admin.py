from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest

from backend.api.deps import get_session
from backend.api.main import app
from backend.api.security import create_access_token
from backend.bot.handlers.admin import show_panel
from backend.core.config import get_settings
from backend.core.errors import Forbidden, InvalidInput, RateLimited
from backend.core.facades.admin import AdminFacade
from backend.core.facades.users import UsersFacade
from backend.core.models import AdminPermission as P


@pytest.fixture
async def api(session):
    async def override():
        yield session

    app.dependency_overrides[get_session] = override
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1/"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session)


def auth(user):
    token = create_access_token(user, get_settings().jwt_secret.get_secret_value())
    return {"Authorization": f"Bearer {token}"}


async def test_protected_owner(session, api):
    admins = AdminFacade(session)
    await admins.bootstrap(101)
    owner = (await UsersFacade(session).get_by_telegram_id(101)).id
    second = (await UsersFacade(session).upsert_from_telegram(102)).id
    assert (await api.get("admin", headers=auth(second))).status_code == 403
    assert (await api.put("admin/owner/101", headers=auth(second))).status_code == 403
    with pytest.raises(InvalidInput):
        await admins.transfer(owner, 102)
    await admins.change(owner, P.ADD, 102, set(P))
    for action in (P.REMOVE, P.EDIT):
        with pytest.raises(Forbidden):
            await admins.change(second, action, 101)
    with pytest.raises(Forbidden):
        await admins.change(owner, None)
    with pytest.raises(Forbidden):
        await admins.transfer(second, 101)
    with pytest.raises(InvalidInput):
        await admins.transfer(owner, 101)
    await admins.change(owner, P.EDIT, 102, set())
    assert (await api.put("admin/owner/102", headers=auth(owner))).status_code == 204
    assert (await api.put("admin/owner/102", headers=auth(owner))).status_code == 403
    await admins.change(owner, None)
    (member,) = (await api.get("admin", headers=auth(second))).json()["members"]
    assert member["is_owner"] and set(member["permissions"]) == set(P)


async def test_maintenance_and_rights(session, api):
    owner = (await UsersFacade(session).upsert_from_telegram(101)).id
    other = (await UsersFacade(session).upsert_from_telegram(102)).id
    admins = AdminFacade(session)
    await admins.bootstrap(101)
    await admins.change(owner, P.ADD, 102, {P.ADD})
    with pytest.raises(Forbidden):
        await admins.change(other, P.EDIT, 102, set(P))
    with pytest.raises(Forbidden):
        await admins.freeze(other, "pause")
    with pytest.raises(Forbidden):
        await admins.broadcast(other, uuid4(), "test")
    await admins.freeze(owner, "pause")
    for route in ("tasks", "habits", "reflections"):
        response = await api.get(route, headers=auth(other))
        assert response.status_code == 503 and response.json()["code"] == "maintenance"
    assert (await api.get("admin/status", headers=auth(other))).json()["notice"] == "pause"
    await admins.freeze(owner, None)
    assert (await api.get("tasks", headers=auth(other))).status_code == 200


async def test_broadcast_limit_includes_bot_and_retries(session):
    user = (await UsersFacade(session).upsert_from_telegram(101)).id
    admins = AdminFacade(session)
    await admins.bootstrap(101)
    for _ in range(3):
        key = uuid4()
        job = await admins.broadcast(user, key, "test")
        async with session.begin():
            job.finished = True
    assert (await admins.broadcast(user, key, "test")).id == job.id
    with pytest.raises(RateLimited):
        await admins.broadcast(user, uuid4(), "test")


async def test_limits(api, session, monkeypatch):
    first = (await UsersFacade(session).upsert_from_telegram(101)).id
    other = (await UsersFacade(session).upsert_from_telegram(102)).id
    await AdminFacade(session).bootstrap(101)
    monkeypatch.setattr("backend.api.limiter.AUTH_RATE_LIMIT_PER_MINUTE", 1)
    monkeypatch.setattr("backend.api.limiter.API_RATE_LIMIT_PER_MINUTE", 2)
    for i in range(2):
        result = await api.post(
            "auth/telegram", json={"initData": "bad"}, headers={"X-Forwarded-For": f"192.0.2.{i}"}
        )
        assert (result.status_code == 429) == bool(i)
    for path in ["admin", "tasks"]:
        assert (await api.get(path, headers=auth(first))).status_code == 200
    result = await api.get("me", headers=auth(first))
    assert result.status_code == 429 and int(result.headers["Retry-After"]) > 0
    assert (await api.get("me", headers=auth(other))).status_code == 200


async def test_admin_writes_have_their_own_budget(api, session):
    first = (await UsersFacade(session).upsert_from_telegram(101)).id
    await AdminFacade(session).bootstrap(101)
    headers = auth(first)
    for i in range(21):
        response = await api.put("admin/maintenance", headers=headers, json={"notice": None})
        assert response.status_code == (204 if i < 20 else 429)
    assert (await api.get("admin", headers=headers)).status_code == 200


async def test_bot_rejects_regular_user(monkeypatch):
    lookup = AsyncMock(side_effect=Forbidden())
    monkeypatch.setattr("backend.bot.handlers.admin.panel", lookup)
    message = AsyncMock()
    message.from_user.id = 42
    await show_panel(message, AsyncMock())
    lookup.assert_awaited_once_with(42)
    message.answer.assert_awaited_once_with("Панель доступна только администраторам.")
