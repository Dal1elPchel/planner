from pydantic import BaseModel, ConfigDict, Field


class TelegramAuthRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    init_data: str = Field(alias="initData", min_length=1, max_length=8192)


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
