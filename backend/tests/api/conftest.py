from uuid import uuid4

import pytest_asyncio
from redis.asyncio import Redis

from backend.api.main import app
from backend.core.config import get_settings


@pytest_asyncio.fixture(autouse=True)
async def isolated_limits():
    async with Redis.from_url(get_settings().redis_url) as redis:
        app.state.redis = redis
        app.state.rate_prefix = f"test:{uuid4()}"
        yield
