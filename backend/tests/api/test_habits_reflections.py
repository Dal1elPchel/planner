from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_session
from backend.api.main import app
from backend.api.security import create_access_token
from backend.core.config import get_settings
from backend.core.facades.users import UsersFacade


@pytest.fixture
def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")


@pytest.fixture
async def authenticated_client(
    client: httpx.AsyncClient, session: AsyncSession
) -> AsyncIterator[tuple[httpx.AsyncClient, dict[str, str], int]]:
    user = await UsersFacade(session).upsert_from_telegram(988001)
    user_id = user.id

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override_session
    token = create_access_token(user_id, get_settings().jwt_secret.get_secret_value())
    try:
        yield client, {"Authorization": f"Bearer {token}"}, user_id
    finally:
        app.dependency_overrides.pop(get_session, None)
        await client.aclose()


async def test_habit_endpoints_create_check_update_delete(authenticated_client):
    client, headers, _ = authenticated_client
    created = await client.post(
        "/api/v1/habits",
        headers=headers,
        json={"title": "Read", "period": "month", "target": 10, "color": "#abcdef"},
    )
    assert created.status_code == 201
    habit = created.json()
    assert habit["color"] == "#ABCDEF"
    listed = await client.get("/api/v1/habits?on=2026-11-17", headers=headers)
    assert listed.status_code == 200 and listed.json()["items"][0]["checks"] == []
    check = await client.put(f"/api/v1/habits/{habit['id']}/checks/2026-11-17", headers=headers)
    assert check.status_code == 200 and check.json()["checked"] is True
    await client.delete(f"/api/v1/habits/{habit['id']}/checks/2026-11-17", headers=headers)
    assert (
        await client.delete(f"/api/v1/habits/{habit['id']}", headers=headers)
    ).status_code == 204


async def test_reflection_endpoints_support_note_and_random_topic(authenticated_client):
    client, headers, _ = authenticated_client
    created = await client.post(
        "/api/v1/reflections", headers=headers, json={"kind": "note", "body": "A free note"}
    )
    assert created.status_code == 201
    assert created.json()["topic"] is None
    listed = await client.get("/api/v1/reflections?kind=note", headers=headers)
    assert listed.status_code == 200 and listed.json()["total"] == 1
    topic = await client.get("/api/v1/reflections/random-topic", headers=headers)
    assert topic.status_code == 200 and topic.json()["topic"]
    updated = await client.patch(
        f"/api/v1/reflections/{created.json()['id']}", headers=headers, json={"body": "Edited"}
    )
    assert updated.status_code == 200 and updated.json()["body"] == "Edited"
    deleted = await client.delete(f"/api/v1/reflections/{created.json()['id']}", headers=headers)
    assert deleted.status_code == 204


async def test_request_body_limit_returns_413(client):
    response = await client.post("/api/v1/auth/telegram", content=b"x" * 65_537)
    assert response.status_code == 413
    assert response.json()["code"] == "request_too_large"
    await client.aclose()
