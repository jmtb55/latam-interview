"""Probes used by Cloud Run. Public, no API key needed."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import SessionDep
from app.schemas import HealthStatus

router = APIRouter(prefix="/health", tags=["health"])


@router.get(
    "",
    response_model=HealthStatus,
    response_model_exclude_none=True,
    summary="Liveness check",
    responses={200: {"content": {"application/json": {"example": {"status": "ok"}}}}},
)
def liveness() -> HealthStatus:
    """Returns 200 while the process is up. Does not touch the database."""
    return HealthStatus(status="ok")


@router.get(
    "/ready",
    response_model=HealthStatus,
    summary="Readiness check",
    responses={
        200: {"content": {"application/json": {"example": {"status": "ok", "database": "up"}}}},
        503: {
            "model": HealthStatus,
            "description": "The database is not reachable.",
            "content": {
                "application/json": {"example": {"status": "unavailable", "database": "down"}}
            },
        },
    },
)
def readiness(session: SessionDep) -> JSONResponse:
    """Returns 200 when the database answers a simple query, 503 otherwise.
    Used as the Cloud Run startup probe."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "down"})
    return JSONResponse(content={"status": "ok", "database": "up"})
