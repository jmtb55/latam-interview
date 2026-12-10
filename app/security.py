"""API key authentication, rate limiting, request body checks and security
headers. All of it runs as middleware so it applies to every path under /api,
including paths that don't exist."""

import hashlib
import hmac
import logging
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader, HTTPBearer
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import get_settings

logger = logging.getLogger(__name__)

API_PREFIX = "/api"
BODY_METHODS = frozenset({"POST", "PUT", "PATCH"})

CallNext = Callable[[Request], Awaitable[Response]]

# These only document the two accepted headers in OpenAPI (Swagger's "Authorize"
# button). The check itself is api_key_middleware, which covers every path under /api.
bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="ApiKey",
    description="API key sent as `Authorization: Bearer <key>`. Preferred.",
)
api_key_header_scheme = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    scheme_name="ApiKeyHeader",
    description="Alternative: API key sent as `X-API-Key: <key>`.",
)

COMMON_HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
API_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}
# Swagger UI is served from jsDelivr and bootstrapped by an inline script.
DOCS_CSP = (
    "default-src 'none'; "
    "script-src 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://fastapi.tiangolo.com; "
    "connect-src 'self'; "
    "frame-ancestors 'none'"
)


def is_api_path(path: str) -> bool:
    return path == API_PREFIX or path.startswith(API_PREFIX + "/")


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def is_valid_api_key(key: str) -> bool:
    digest = hash_api_key(key)
    hashes = [h.strip().lower() for h in get_settings().api_key_hashes.split(",") if h.strip()]
    return any(hmac.compare_digest(digest, h) for h in hashes)


def presented_api_key(request: Request) -> str | None:
    """The key sent by the client, or None if it sent none. `Authorization`
    wins when both headers are present; a non-Bearer scheme counts as a wrong
    key rather than no key."""
    authorization = request.headers.get("authorization")
    if authorization is not None:
        scheme, _, key = authorization.partition(" ")
        return key.strip() if scheme.lower() == "bearer" else ""
    return request.headers.get("x-api-key")


def client_ip(request: Request) -> str:
    """Client address, taken from X-Forwarded-For only for the configured
    number of trusted proxies. Entries further left are set by the client and
    can't be trusted."""
    hops = get_settings().trusted_proxy_hops
    forwarded = request.headers.get("x-forwarded-for")
    if hops > 0 and forwarded:
        hosts = [h.strip() for h in forwarded.split(",") if h.strip()]
        if hosts:
            return hosts[max(len(hosts) - hops, 0)]
    return request.client.host if request.client else "unknown"


def error_response(
    status_code: int, detail: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail}, headers=headers)


async def security_headers_middleware(request: Request, call_next: CallNext) -> Response:
    response = await call_next(request)
    response.headers.update(COMMON_HEADERS)
    if request.url.path.startswith("/docs"):
        response.headers["Content-Security-Policy"] = DOCS_CSP
    else:
        response.headers.update(API_HEADERS)
    return response


async def rate_limit_middleware(request: Request, call_next: CallNext) -> Response:
    if not is_api_path(request.url.path):
        return await call_next(request)

    ip = client_ip(request)
    limiter = request.app.state.request_limiter
    decision = limiter.hit(ip)
    headers = {
        "RateLimit-Limit": str(limiter.limit),
        "RateLimit-Remaining": str(decision.remaining),
        "RateLimit-Reset": str(decision.reset),
    }
    if not decision.allowed:
        logger.warning("rate limit exceeded for %s", ip)
        return error_response(
            429, "Too many requests", {**headers, "Retry-After": str(decision.reset)}
        )
    response = await call_next(request)
    response.headers.update(headers)
    return response


async def api_key_middleware(request: Request, call_next: CallNext) -> Response:
    if not is_api_path(request.url.path):
        return await call_next(request)

    ip = client_ip(request)
    failures = request.app.state.auth_failure_limiter
    wait = failures.retry_after(ip)
    if wait:
        return error_response(
            429, "Too many failed authentication attempts", {"Retry-After": str(wait)}
        )

    key = presented_api_key(request)
    if key is None or not is_valid_api_key(key):
        # A request without a key isn't guessing one, so only requests that
        # send a wrong key count towards the lockout.
        if key is not None:
            failures.hit(ip)
            logger.warning(
                "authentication failed for %s %s from %s", request.method, request.url.path, ip
            )
        return error_response(
            401, "Invalid or missing API key", {"WWW-Authenticate": 'Bearer realm="users-api"'}
        )
    return await call_next(request)


class RequestBodyGuard:
    """Rejects writes under /api/ that are not JSON (415) or are larger than
    `max_bytes` (413). The body is buffered so chunked requests without a
    Content-Length are limited too."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in BODY_METHODS
            or not is_api_path(scope["path"])
        ):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        media_type = headers.get("content-type", "").split(";")[0].strip().lower()
        if media_type != "application/json":
            response = error_response(415, "Content-Type must be application/json")
            await response(scope, receive, send)
            return

        too_large = error_response(413, f"Request body is larger than {self.max_bytes} bytes")
        length = headers.get("content-length", "")
        if length.isdigit() and int(length) > self.max_bytes:
            await too_large(scope, receive, send)
            return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                await too_large(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)
