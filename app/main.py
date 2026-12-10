"""Application factory: settings, logging, middleware and routers."""

import logging

from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app import __version__
from app.api import health, users
from app.config import get_settings
from app.errors import register_exception_handlers
from app.logging_config import configure_logging
from app.middleware import NormalizeRequest, request_context
from app.ratelimit import SlidingWindowLimiter
from app.security import (
    RequestBodyGuard,
    api_key_middleware,
    rate_limit_middleware,
    security_headers_middleware,
)

logger = logging.getLogger(__name__)

DESCRIPTION = """
User management API with full CRUD over `/api/v1/users`.

Every request under `/api/` needs an API key, sent as `Authorization: Bearer <key>`
(or `X-API-Key: <key>`). Use the **Authorize** button to try the endpoints here.

Errors always come back as `{"detail": ...}`. Validation errors (422) use FastAPI's
standard format with a list of problems per field.
"""


def create_app() -> FastAPI:
    """Builds the app from the current settings. Tests call it again with
    different settings."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    docs = settings.docs_enabled
    app = FastAPI(
        title="Users API",
        version=__version__,
        description=DESCRIPTION,
        redirect_slashes=False,
        generate_unique_id_function=lambda route: route.name,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
        openapi_tags=[
            {"name": "users", "description": "Create, read, update and delete users"},
            {"name": "health", "description": "Liveness and readiness probes"},
        ],
    )
    app.state.request_limiter = SlidingWindowLimiter(
        settings.rate_limit_requests, settings.rate_limit_window_seconds
    )
    app.state.auth_failure_limiter = SlidingWindowLimiter(
        settings.auth_failure_limit, settings.auth_failure_window_seconds
    )
    if not settings.api_key_hashes.strip():
        logger.warning("API_KEY_HASHES is empty, every request under /api/ will be rejected")

    # Last added runs first: request_context -> normalize -> security headers
    # -> rate limit -> API key -> body checks -> routes.
    app.add_middleware(RequestBodyGuard, max_bytes=settings.max_body_bytes)
    app.middleware("http")(api_key_middleware)
    app.middleware("http")(rate_limit_middleware)
    app.middleware("http")(security_headers_middleware)
    app.add_middleware(NormalizeRequest)
    app.middleware("http")(request_context)
    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(users.router, prefix="/api/v1")

    if docs:

        @app.get("/", include_in_schema=False)
        def root() -> RedirectResponse:
            return RedirectResponse("/docs")

    return app


app = create_app()
