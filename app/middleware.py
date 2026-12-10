"""Request id, access logging and request normalization."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings
from app.logging_config import request_id_var, trace_var
from app.security import client_ip

logger = logging.getLogger("app.access")


async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    request_id_var.set(request_id)

    project = get_settings().google_cloud_project
    cloud_trace = request.headers.get("x-cloud-trace-context")
    if project and cloud_trace:
        trace_var.set(f"projects/{project}/traces/{cloud_trace.split('/')[0]}")

    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
    finally:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "%s %s %s %sms",
            request.method,
            request.url.path,
            status_code,
            elapsed_ms,
            extra={
                "http": {
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "duration_ms": elapsed_ms,
                    "remote_ip": client_ip(request),
                }
            },
        )

    response.headers["X-Request-ID"] = request_id
    return response


class NormalizeRequest:
    """Serves `/api/v1/users/` the same as `/api/v1/users` instead of redirecting
    (a redirect would also have to get the scheme right behind Cloud Run), and
    answers HEAD like GET without a body."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope["path"]
        if len(path) > 1 and path.endswith("/"):
            raw_path: bytes = scope.get("raw_path") or path.encode()
            scope = {
                **scope,
                "path": path.rstrip("/") or "/",
                "raw_path": raw_path.rstrip(b"/") or b"/",
            }

        if scope["method"] != "HEAD":
            await self.app(scope, receive, send)
            return

        async def send_without_body(message: Message) -> None:
            if message["type"] == "http.response.body":
                message = {**message, "body": b""}
            await send(message)

        await self.app({**scope, "method": "GET"}, receive, send_without_body)
