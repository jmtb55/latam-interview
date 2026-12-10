from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import SessionDep

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", summary="Liveness check")
def liveness() -> dict[str, str]:
    """Returns 200 while the process is up. Does not touch the database."""
    return {"status": "ok"}


@router.get(
    "/ready",
    summary="Readiness check",
    responses={503: {"description": "Database is not reachable"}},
)
def readiness(session: SessionDep) -> JSONResponse:
    """Returns 200 when the database answers a simple query, 503 otherwise."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "down"})
    return JSONResponse(content={"status": "ok", "database": "up"})
