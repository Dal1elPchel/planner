import json
import logging
from uuid import UUID

import httpx
import pytest
from sqlalchemy.exc import TimeoutError as PoolTimeout

from backend.api.deps import get_session
from backend.api.main import app
from backend.api.security import create_access_token
from backend.core.config import get_settings
from backend.core.facades.users import UsersFacade
from backend.core.observability import EventFormatter


@pytest.fixture
async def api(session, monkeypatch):
    user = await UsersFacade(session).upsert_from_telegram(88334)
    token = create_access_token(user.id, get_settings().jwt_secret.get_secret_value())

    async def override():
        yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, override)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test/api/v1/",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        yield client


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        (
            "POST",
            "tasks",
            {
                "title": "test",
                "deadline_at": "2027-01-01T10:00:00Z",
                "deadline_end_at": "2027-01-01T11:00:00",
            },
        ),
        ("PATCH", "tasks/1", {"deadline_end_at": "2027-01-01T11:00:00"}),
        ("POST", "tasks", {"title": "test", "deadline_at": "0001-01-01T00:00:00+05:00"}),
        ("POST", "tasks", {"title": "bad\x00title"}),
        ("PATCH", "tasks/1", {"status": None}),
        ("PATCH", "habits/1", {"archived": None}),
        ("PATCH", "habits/1", {"period": None}),
        ("POST", "habits", {"period": "month", "title": "test", "target": True}),
        ("POST", "reflections", {"kind": "note", "body": "test", "mood": True}),
        ("PATCH", "reflections/1", {"entry_date": None}),
        ("PATCH", "reflections/1", {"kind": None}),
        ("PATCH", "me", {"morning_time": "11:00:00+03:00"}),
        ("PATCH", "me", {"task_reminders_enabled": "true"}),
        ("PATCH", "me", {}),
        ("GET", "tasks/99999999999999", None),
        ("GET", "reflections?offset=999999999999", None),
    ],
)
async def test_bad_request_is_not_a_server_error(api, method, path, payload):
    result = await api.request(method, path, json=payload)
    assert result.status_code == 422
    assert result.json()["code"] == "invalid_input"
    assert UUID(result.headers["x-request-id"]).version == 4


async def test_valid_clear_and_rollback_after_conflict(api):
    created = await api.post(
        "tasks",
        json={
            "title": "T",
            "deadline_at": "2027-01-01T01:00:00Z",
            "deadline_end_at": "2027-01-01T02:00:00Z",
        },
    )
    task_id = created.json()["id"]
    result = await api.patch(f"tasks/{task_id}", json={"deadline_at": None, "description": None})
    assert result.status_code == 200 and result.json()["deadline_end_at"] is None
    data = {"kind": "daily_review", "body": "first", "entry_date": "2027-01-01"}
    assert (await api.post("reflections", json=data)).status_code == 201
    assert (await api.post("reflections", json=data)).status_code == 409
    assert (await api.get("reflections")).json()["total"] == 1


@pytest.mark.parametrize(("error", "expected"), [(PoolTimeout, 503), (RuntimeError, 500)])
async def test_errors_have_safe_trace_ids(api, monkeypatch, error, expected):
    records = []
    logger = logging.getLogger("backend.api.middleware")
    monkeypatch.setattr(logger, "disabled", False)
    monkeypatch.setattr(logger, "handle", records.append)

    async def unavailable():
        raise error("do-not-log")

    monkeypatch.setitem(app.dependency_overrides, get_session, unavailable)
    result = await api.get("tasks/77881?secret=do-not-log", headers={"X-Request-ID": "do-not-log"})
    assert result.status_code == expected
    if expected == 503:
        assert result.headers["retry-after"] == "5"
    raw = EventFormatter("api").format(records[-1])
    event = json.loads(raw)
    assert event["request_id"] == result.headers["x-request-id"]
    assert event["status"] == expected and event["route"].endswith("/tasks/{task_id}")
    assert event["error_type"] == error.__name__
    assert "do-not-log" not in raw + result.text
    assert "77881" not in event["route"]


async def test_routing_errors_are_structured(api):
    result = await api.get("unknown-route")
    assert result.status_code == 404 and result.json()["code"] == "not_found"
    assert (await api.post("me")).status_code == 405


async def test_openapi_distinguishes_omission_from_null():
    schemas = app.openapi()["components"]["schemas"]
    for name in ("TaskUpdateRequest", "HabitUpdateRequest", "ReflectionUpdate", "MeUpdateRequest"):
        assert schemas[name]["minProperties"] == 1
    fields = schemas["TaskUpdateRequest"]["properties"]
    assert fields["title"]["type"] == "string"
    assert {"type": "null"} in fields["deadline_at"]["anyOf"]


async def test_no_access_to_other_users_and_no_request_body_in_errors(api, session):
    created = await api.post("habits", json={"title": "test", "period": "month", "target": 3})
    habit = created.json()["id"]
    other = await UsersFacade(session).upsert_from_telegram(88335)
    jwt = create_access_token(other.id, get_settings().jwt_secret.get_secret_value())
    headers = {"Authorization": f"Bearer {jwt}"}
    assert (
        await api.patch(f"habits/{habit}", headers=headers, json={"title": "other"})
    ).status_code == 404
    assert (await api.delete(f"habits/{habit}", headers=headers)).status_code == 404
    assert (await api.get("habits")).json()["items"][0]["habit"]["title"] == "test"
    invalid = await api.patch(f"habits/{habit}", json={"private-text": "private-text"})
    assert invalid.status_code == 422 and "private-text" not in invalid.text
