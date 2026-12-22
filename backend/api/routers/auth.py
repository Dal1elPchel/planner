from fastapi import APIRouter, Depends

from backend.api.deps import SessionDep
from backend.api.limiter import auth_limit
from backend.api.schemas.auth import AuthTokenResponse, TelegramAuthRequest
from backend.api.security import (
    JWT_LIFETIME_SECONDS,
    create_access_token,
    validate_telegram_init_data,
)
from backend.core.config import get_settings
from backend.core.facades.users import UsersFacade

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(auth_limit)])


@router.post("/telegram", response_model=AuthTokenResponse)
async def authenticate_telegram(
    data: TelegramAuthRequest,
    session: SessionDep,
) -> AuthTokenResponse:
    settings = get_settings()
    telegram_data = validate_telegram_init_data(
        data.init_data,
        settings.bot_token.get_secret_value(),
    )
    user = await UsersFacade(session).upsert_from_telegram(
        tg_id=telegram_data.user.id,
        from_bot=False,
        username=telegram_data.user.username,
        first_name=telegram_data.user.first_name,
        language_code=telegram_data.user.language_code,
    )
    access_token = create_access_token(
        user.id,
        settings.jwt_secret.get_secret_value(),
    )
    return AuthTokenResponse(access_token=access_token, expires_in=JWT_LIFETIME_SECONDS)
