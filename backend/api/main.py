from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from backend.api.deps import CurrentUserId, SessionDep
from backend.api.middleware import RequestBodyLimitMiddleware, RequestLogMiddleware
from backend.api.routers.admin import router as admin_router
from backend.api.routers.auth import router as auth_router
from backend.api.routers.habits import router as habits_router
from backend.api.routers.me import router as me_router
from backend.api.routers.reflections import router as reflections_router
from backend.api.routers.tasks import router as tasks_router
from backend.core.config import get_settings
from backend.core.db import get_engine
from backend.core.errors import (
    Conflict,
    DomainError,
    Forbidden,
    Frozen,
    InvalidInput,
    NotFound,
    QuotaExceeded,
    RateLimited,
)
from backend.core.facades.admin import AdminFacade
from backend.core.observability import configure_logging


def resolve_cors_origins(configured: list[str], webapp_url: str | None) -> list[str]:
    origins = set(configured)
    if webapp_url:
        parsed = urlsplit(webapp_url)
        if parsed.scheme and parsed.netloc:
            origins.add(f"{parsed.scheme}://{parsed.netloc}")
    return sorted(origins)


DOMAIN_ERROR_STATUS = {
    RateLimited: 429,
    Frozen: 503,
    Forbidden: 403,
    NotFound: 404,
    Conflict: 409,
    QuotaExceeded: 409,
    InvalidInput: 422,
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging("api", settings.log_level)
    async with Redis.from_url(
        settings.redis_url, socket_timeout=2, socket_connect_timeout=2
    ) as redis:
        app.state.redis = redis
        app.state.rate_prefix = "planner:rate"
        try:
            yield
        finally:
            await get_engine().dispose()


app = FastAPI(title="Planner API", version="1.0.0", lifespan=lifespan)
settings = get_settings()

app.add_middleware(RequestBodyLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=resolve_cors_origins(settings.cors_origins, settings.webapp_url),
    allow_credentials=True,
    expose_headers=["X-Request-ID", "Retry-After"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Bypass-Tunnel-Reminder"],
)
app.add_middleware(RequestLogMiddleware)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(me_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")


async def require_open(session: SessionDep, user_id: CurrentUserId) -> None:
    await AdminFacade(session).require_open()


for planner_router in (tasks_router, habits_router, reflections_router):
    app.include_router(planner_router, prefix="/api/v1", dependencies=[Depends(require_open)])


@app.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", include_in_schema=False)
async def ready(request: Request) -> dict[str, str]:
    """Publish only a fresh successful host check, without internal diagnostics."""
    try:
        healthy = await request.app.state.redis.get("planner:monitor:ready") == b"ok"
    except RedisError:
        healthy = False
    if not healthy:
        raise HTTPException(503, "Unavailable")
    return {"status": "ok"}


@app.exception_handler(DomainError)
async def handle_domain_error(_: Request, error: DomainError) -> JSONResponse:
    status_code = DOMAIN_ERROR_STATUS.get(type(error), 400)
    return JSONResponse(
        status_code=status_code,
        headers={"Retry-After": "60"} if status_code == 429 else None,
        content={"code": error.code, "message": error.message},
    )


@app.exception_handler(HTTPException)
async def handle_http_error(_: Request, error: HTTPException) -> JSONResponse:
    if isinstance(error.detail, dict):
        content = error.detail
    else:
        code = "not_found" if error.status_code == 404 else "http_error"
        content = {"code": code, "message": str(error.detail)}
    return JSONResponse(
        status_code=error.status_code,
        content=content,
        headers=error.headers,
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
    # Field names and values can come from the client. Only return known messages.
    first = next(iter(error.errors()), {})
    location = first.get("loc", ())
    field = location[-1] if location else None
    message = {
        "title": "Проверьте название.",
        "deadline_at": "Укажите дату и время начала с часовым поясом.",
        "deadline_end_at": "Укажите дату и время окончания с часовым поясом.",
        "target": "Цель привычки должна быть целым положительным числом.",
        "period": "Выберите период привычки.",
        "mood": "Укажите настроение целым числом от 1 до 5.",
        "entry_date": "Проверьте дату записи.",
        "morning_time": "Укажите местное время утреннего напоминания.",
        "evening_time": "Укажите местное время вечернего напоминания.",
    }.get(field, "Проверьте заполненные поля.")
    if first.get("type") == "json_invalid":
        message = "Не удалось прочитать данные запроса."
    return JSONResponse(
        status_code=422,
        content={"code": "invalid_input", "message": message},
    )


@app.exception_handler(OperationalError)
@app.exception_handler(PoolTimeout)
@app.exception_handler(ConnectionError)
async def unavailable(request: Request, error: Exception) -> JSONResponse:
    request.state.error_type = type(error).__name__
    return JSONResponse(
        status_code=503,
        headers={"Retry-After": "5"},
        content={
            "code": "service_unavailable",
            "message": "Сервис временно недоступен. Повторите попытку через несколько секунд.",
        },
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        headers={"X-Request-ID": request.state.request_id},
        content={
            "code": "internal_error",
            "message": "Внутренняя ошибка сервера. Повторите попытку позже.",
        },
    )
