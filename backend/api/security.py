import base64
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from pydantic import BaseModel, ValidationError

from backend.core.errors import InvalidInput

INITDATA_MAX_AGE_SECONDS = 3600
JWT_LIFETIME_SECONDS = 30 * 60
_JWT_HEADER = {"alg": "HS256", "typ": "JWT"}


class TelegramUser(BaseModel):
    id: int
    username: str | None = None
    first_name: str | None = None
    language_code: str | None = None


class VerifiedTelegramData(BaseModel):
    auth_date: int
    user: TelegramUser


def validate_telegram_init_data(
    init_data: str,
    bot_token: str,
    *,
    now: int | None = None,
    max_age: int = INITDATA_MAX_AGE_SECONDS,
) -> VerifiedTelegramData:
    try:
        fields = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise InvalidInput("Invalid Telegram initData") from exc

    values: dict[str, str] = {}
    for key, value in fields:
        if key in values:
            raise InvalidInput("Invalid Telegram initData")
        values[key] = value

    received_hash = values.pop("hash", None)
    if received_hash is None or len(received_hash) != 64:
        raise InvalidInput("Invalid Telegram initData")

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated_hash, received_hash):
        raise InvalidInput("Invalid Telegram initData signature")

    try:
        auth_date = int(values["auth_date"])
        user_data = json.loads(values["user"])
        user = TelegramUser.model_validate(user_data)
    except (KeyError, ValueError, TypeError, ValidationError) as exc:
        raise InvalidInput("Invalid Telegram initData payload") from exc

    current_time = int(time.time()) if now is None else now
    if auth_date > current_time or current_time - auth_date > max_age:
        raise InvalidInput("Telegram initData has expired")
    if user.id <= 0:
        raise InvalidInput("Invalid Telegram user")

    return VerifiedTelegramData(auth_date=auth_date, user=user)


def create_access_token(user_id: int, secret: str, *, now: int | None = None) -> str:
    issued_at = int(time.time()) if now is None else now
    payload = {"sub": str(user_id), "iat": issued_at, "exp": issued_at + JWT_LIFETIME_SECONDS}
    header_segment = _encode_segment(_JWT_HEADER)
    payload_segment = _encode_segment(payload)
    signing_input = f"{header_segment}.{payload_segment}"
    signature = hmac.new(secret.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_encode_bytes(signature)}"


def decode_access_token(token: str, secret: str, *, now: int | None = None) -> int:
    try:
        header_segment, payload_segment, signature_segment = token.split(".")
        signing_input = f"{header_segment}.{payload_segment}"
        expected_signature = hmac.new(
            secret.encode(), signing_input.encode(), hashlib.sha256
        ).digest()
        actual_signature = _decode_bytes(signature_segment)
        if not hmac.compare_digest(expected_signature, actual_signature):
            raise ValueError("Invalid signature")

        header = json.loads(_decode_bytes(header_segment))
        payload = json.loads(_decode_bytes(payload_segment))
        if header != _JWT_HEADER:
            raise ValueError("Invalid header")

        user_id = int(payload["sub"])
        issued_at = int(payload["iat"])
        expires_at = int(payload["exp"])
    except (AttributeError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid token") from exc

    current_time = int(time.time()) if now is None else now
    if user_id <= 0 or issued_at > current_time or expires_at <= current_time:
        raise ValueError("Expired or invalid token")
    return user_id


def _encode_segment(value: dict[str, object]) -> str:
    return _encode_bytes(json.dumps(value, separators=(",", ":")).encode())


def _encode_bytes(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _decode_bytes(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
