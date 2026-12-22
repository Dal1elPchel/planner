from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.api.security import decode_access_token
from backend.core.config import get_settings
from backend.core.limits import API_RATE_LIMIT_PER_MINUTE


def rate_limit_key(request: Request) -> str:
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        try:
            user_id = decode_access_token(
                authorization[7:], get_settings().jwt_secret.get_secret_value()
            )
            return f"user:{user_id}"
        except ValueError:
            pass
    return f"ip:{get_remote_address(request) or 'unknown'}"


def build_limiter() -> Limiter:
    return Limiter(
        key_func=rate_limit_key,
        default_limits=[f"{API_RATE_LIMIT_PER_MINUTE}/minute"],
        storage_uri=get_settings().redis_url,
    )


limiter = build_limiter()
