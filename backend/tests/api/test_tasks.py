from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_session
from backend.api.main import app, resolve_cors_origins
from backend.api.security import create_access_token
from backend.core.config import get_settings
from backend.core.facades.users import UsersFacade


@pytest.fixture
def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )


@pytest.fixture
async def authenticated_client(
    client: httpx.AsyncClient,
    session: AsyncSession,
) -> AsyncIterator[tuple[httpx.AsyncClient, dict[str, str], int]]:
    user = await UsersFacade(session).upsert_from_telegram(987654)

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override_session
    token = create_access_token(user.id, get_settings().jwt_secret.get_secret_value())
    try:
        yield client, {"Authorization": f"Bearer {token}"}, user.id
    finally:
        app.dependency_overrides.pop(get_session, None)
        await client.aclose()


async def test_task_endpoints_support_crud_and_status_filters(authenticated_client):
    client, headers, _ = authenticated_client
    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Prepare report",
            "priority": "high",
            "deadline_at": "2026-11-16T18:00:00+03:00",
        },
    )

    assert created.status_code == 201
    task = created.json()
    assert task["priority"] == "high"
    assert task["deadline_at"].startswith("2026-11-16T15:00:00")

    updated = await client.patch(
        f"/api/v1/tasks/{task['id']}",
        headers=headers,
        json={"status": "done", "description": "Ready"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "done"
    assert updated.json()["completed_at"] is not None

    listed = await client.get(
        "/api/v1/tasks",
        headers=headers,
        params={"status": "done", "limit": 10, "offset": 0},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == task["id"]

    deleted = await client.delete(f"/api/v1/tasks/{task['id']}", headers=headers)
    assert deleted.status_code == 204
    missing = await client.get(f"/api/v1/tasks/{task['id']}", headers=headers)
    assert missing.status_code == 404


async def test_task_endpoints_require_authentication(client):
    response = await client.get("/api/v1/tasks")

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    await client.aclose()


async def test_task_endpoint_hides_other_users_tasks(authenticated_client, session):
    client, headers, owner_id = authenticated_client
    response = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Private task"},
    )
    task_id = response.json()["id"]
    other = await UsersFacade(session).upsert_from_telegram(987655)
    other_id = other.id
    other_token = create_access_token(
        other_id,
        get_settings().jwt_secret.get_secret_value(),
    )

    other_response = await client.get(
        f"/api/v1/tasks/{task_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert owner_id != other_id
    assert other_response.status_code == 404
    assert other_response.json()["code"] == "not_found"


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "   "},
        {"title": "x" * 201},
        {"title": "Task", "priority": "urgent"},
        {"title": "Task", "deadline_at": "2026-11-16T18:00:00"},
        {"title": "Task", "extra": "field"},
    ],
)
async def test_create_task_rejects_invalid_payload(authenticated_client, payload):
    client, headers, _ = authenticated_client

    response = await client.post("/api/v1/tasks", headers=headers, json=payload)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"


async def test_patch_task_can_clear_deadline(authenticated_client):
    client, headers, _ = authenticated_client
    created = await client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Task",
            "deadline_at": datetime(2026, 11, 16, 15, 0, tzinfo=UTC).isoformat(),
        },
    )

    updated = await client.patch(
        f"/api/v1/tasks/{created.json()['id']}",
        headers=headers,
        json={"deadline_at": None},
    )

    assert updated.status_code == 200
    assert updated.json()["deadline_at"] is None


async def test_task_list_validates_pagination_and_deadline_range(authenticated_client):
    client, headers, _ = authenticated_client

    bad_page = await client.get("/api/v1/tasks?limit=101", headers=headers)
    bad_range = await client.get(
        "/api/v1/tasks?deadline_from=2026-11-17T00:00:00Z&deadline_to=2026-11-16T00:00:00Z",
        headers=headers,
    )

    assert bad_page.status_code == 422
    assert bad_range.status_code == 422


def test_cors_allows_only_configured_app_origins():
    origins = resolve_cors_origins(
        ["http://localhost:5173", "https://app.example.test"],
        "https://planner.example.test/mini-app/",
    )

    assert origins == [
        "http://localhost:5173",
        "https://app.example.test",
        "https://planner.example.test",
    ]


def test_openapi_includes_task_contract():
    schema = app.openapi()

    assert "/api/v1/tasks" in schema["paths"]
    assert "/api/v1/tasks/{task_id}" in schema["paths"]
