import hashlib
import hmac
import json
import time
from collections.abc import AsyncIterator
from urllib.parse import urlencode

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api.deps import get_session
from backend.api.main import app
from backend.api.security import create_access_token, decode_access_token
from backend.core.config import get_settings
from backend.core.facades.users import UsersFacade


def signed_init_data(*, auth_date: int, user_id: int = 123456) -> str:
    values = {
        "auth_date": str(auth_date),
        "user": json.dumps(
            {
                "id": user_id,
                "first_name": "Test User",
                "username": "test_user",
                "language_code": "en",
            },
            separators=(",", ":"),
        ),
    }
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(
        b"WebAppData",
        get_settings().bot_token.get_secret_value().encode(),
        hashlib.sha256,
    ).digest()
    values["hash"] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


@pytest.fixture
def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    )


async def test_auth_rejects_forged_init_data(client):
    now = int(time.time())
    response = await client.post(
        "/api/v1/auth/telegram",
        json={"initData": f"auth_date={now}&user=%7B%7D&hash={'0' * 64}"},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_input"
    await client.aclose()


async def test_auth_rejects_expired_init_data(client):
    response = await client.post(
        "/api/v1/auth/telegram",
        json={"initData": signed_init_data(auth_date=int(time.time()) - 3601)},
    )

    assert response.status_code == 422
    assert response.json()["message"] == "Telegram initData has expired"
    await client.aclose()


async def test_me_rejects_expired_jwt(client):
    expired_token = create_access_token(
        1,
        get_settings().jwt_secret.get_secret_value(),
        now=1,
    )
    response = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    await client.aclose()


async def test_me_requires_bearer_token(client):
    response = await client.get("/api/v1/me")

    assert response.status_code == 401
    assert response.json() == {
        "code": "unauthorized",
        "message": "Bearer token required",
    }
    await client.aclose()


async def test_valid_init_data_creates_user_and_jwt(
    client: httpx.AsyncClient, session: AsyncSession
):
    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override_session
    try:
        response = await client.post(
            "/api/v1/auth/telegram",
            json={"initData": signed_init_data(auth_date=int(time.time()))},
        )
    finally:
        app.dependency_overrides.pop(get_session, None)
        await client.aclose()

    assert response.status_code == 200
    token = response.json()["access_token"]
    assert decode_access_token(token, get_settings().jwt_secret.get_secret_value()) > 0


async def test_get_and_patch_me_use_authenticated_user(
    client: httpx.AsyncClient, session: AsyncSession
):
    user = await UsersFacade(session).upsert_from_telegram(654321, username="before")
    token = create_access_token(user.id, get_settings().jwt_secret.get_secret_value())

    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = override_session
    try:
        headers = {"Authorization": f"Bearer {token}"}
        get_response = await client.get("/api/v1/me", headers=headers)
        patch_response = await client.patch(
            "/api/v1/me",
            headers=headers,
            json={"timezone": "Europe/Paris", "evening_reminders_enabled": True},
        )
    finally:
        app.dependency_overrides.pop(get_session, None)
        await client.aclose()

    assert get_response.status_code == 200
    assert get_response.json()["username"] == "before"
    assert patch_response.status_code == 200
    assert patch_response.json()["timezone"] == "Europe/Paris"
    assert patch_response.json()["evening_reminders_enabled"] is True
