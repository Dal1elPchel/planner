import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend.api.routers.auth import router as auth_router
from backend.api.routers.me import router as me_router
from backend.core.db import get_engine
from backend.core.errors import Conflict, DomainError, InvalidInput, NotFound, QuotaExceeded

logger = logging.getLogger(__name__)
DOMAIN_ERROR_STATUS = {
    NotFound: 404,
    Conflict: 409,
    QuotaExceeded: 409,
    InvalidInput: 422,
}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await get_engine().dispose()


app = FastAPI(title="Planner API", version="1.0.0", lifespan=lifespan)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(me_router, prefix="/api/v1")


@app.exception_handler(DomainError)
async def handle_domain_error(_: Request, error: DomainError) -> JSONResponse:
    status_code = DOMAIN_ERROR_STATUS.get(type(error), 400)
    return JSONResponse(
        status_code=status_code,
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
async def handle_validation_error(_: Request, __: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"code": "invalid_input", "message": "Request validation failed"},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(_: Request, error: Exception) -> JSONResponse:
    logger.error("Unhandled API exception (%s)", type(error).__name__)
    return JSONResponse(
        status_code=500,
        content={"code": "internal_error", "message": "Internal server error"},
    )
