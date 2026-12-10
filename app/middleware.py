import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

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
