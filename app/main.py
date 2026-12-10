from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from app import __version__
from app.api import health, users
from app.config import get_settings
from app.errors import register_exception_handlers
from app.logging_config import configure_logging
from app.middleware import request_context

DESCRIPTION = """
User management API with full CRUD over `/api/v1/users`.

Errors always come back as `{"detail": ...}`. Validation errors (422) use FastAPI's
standard format with a list of problems per field.
"""


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app = FastAPI(
        title="Users API",
        version=__version__,
        description=DESCRIPTION,
        openapi_tags=[
            {"name": "users", "description": "Create, read, update and delete users"},
            {"name": "health", "description": "Liveness and readiness probes"},
        ],
    )
    app.middleware("http")(request_context)
    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(users.router, prefix="/api/v1")

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/docs")

    return app


app = create_app()
