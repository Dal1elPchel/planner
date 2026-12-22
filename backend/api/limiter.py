from fastapi import HTTPException, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from backend.core.limits import API_RATE_LIMIT_PER_MINUTE, AUTH_RATE_LIMIT_PER_MINUTE

# Count and set the expiration atomically across API replicas.
WINDOW = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], 60) end
return {n, redis.call('TTL', KEYS[1])}
"""


async def check(request: Request, key: str, limit: int) -> None:
    store: Redis = request.app.state.redis
    try:
        count, ttl = await store.eval(WINDOW, 1, f"{request.app.state.rate_prefix}:{key}")
    except RedisError as exc:
        raise HTTPException(
            503,
            {"code": "limiter_unavailable", "message": "Try again later"},
            headers={"Retry-After": "5"},
        ) from exc
    if count > limit:
        raise HTTPException(
            429,
            {"code": "rate_limit_exceeded", "message": "Too many requests"},
            headers={"Retry-After": str(max(1, ttl))},
        )


async def auth_limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    await check(request, f"auth:{host}", AUTH_RATE_LIMIT_PER_MINUTE)


async def user_limit(request: Request, user_id: int) -> None:
    await check(request, f"user:{user_id}", API_RATE_LIMIT_PER_MINUTE)
    if request.method not in {"GET", "HEAD"} and "admin" in request.scope["route"].tags:
        await check(request, f"admin:{user_id}", 20)
