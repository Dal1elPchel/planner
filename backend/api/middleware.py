import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.core.limits import MAX_REQUEST_BODY_BYTES


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        length = headers.get(b"content-length")
        if length:
            try:
                if int(length) > self.max_bytes:
                    response = JSONResponse(
                        {"code": "request_too_large", "message": "Request body exceeds 64 KiB"},
                        status_code=413,
                    )
                    await response(scope, receive, send)
                    return
                if int(length) < 0:
                    raise ValueError
            except ValueError:
                await JSONResponse(
                    {"code": "invalid_input", "message": "Invalid content length"}, status_code=400
                )(scope, receive, send)
                return
        chunks: list[bytes] = []
        size = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                response = JSONResponse(
                    {"code": "request_too_large", "message": "Request body exceeds 64 KiB"},
                    status_code=413,
                )
                await response(scope, receive, send)
                return
            chunks.append(chunk)
            more_body = message.get("more_body", False)
        body = b"".join(chunks)
        sent = False

        async def replay() -> Message:
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)


logger = logging.getLogger(__name__)


class RequestLogMiddleware:
    """Correlate API errors with a server-generated ID. Never log the raw URL or body."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = perf_counter()
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        status = None

        async def capture(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, capture)
        except Exception as exc:
            self.report(scope, request_id, status or 500, started, type(exc).__name__)
            raise
        if status is not None:
            self.report(scope, request_id, status, started)

    @staticmethod
    def report(
        scope: Scope, request_id: str, status: int, started: float, error: str | None = None
    ) -> None:
        elapsed = round((perf_counter() - started) * 1000, 1)
        if status < 400 and elapsed < 1000 and not error:
            return
        route = getattr(scope.get("route"), "path", "unmatched")
        logger.log(
            logging.ERROR if status >= 500 or error else logging.WARNING,
            "http_request",
            extra={
                "request_id": request_id,
                "route": route,
                "status": status,
                "elapsed_ms": elapsed,
                "error_type": error or scope["state"].get("error_type"),
            },
        )
