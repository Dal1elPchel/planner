from unittest.mock import AsyncMock

import httpx
from redis.exceptions import ConnectionError

from backend.api.main import app


async def test_ready_requires_fresh_heartbeat(monkeypatch):
    redis = AsyncMock()
    monkeypatch.setattr(app.state, "redis", redis)
    redis.get.side_effect = [None, b"ok", ConnectionError()]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as api:
        for code in (503, 200, 503):
            assert (await api.get("/health/ready")).status_code == code
            assert (await api.get("/health")).status_code == 200
