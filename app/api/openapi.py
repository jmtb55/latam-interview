"""OpenAPI response definitions shared by the routers, so every endpoint
documents its errors, examples and headers the same way in Swagger."""

from typing import Any

from app.schemas import ErrorResponse

Responses = dict[int | str, dict[str, Any]]

EXAMPLE_ID = "3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b"


def header(description: str, type_: str = "integer") -> dict[str, Any]:
    return {"description": description, "schema": {"type": type_}}


RATE_LIMIT_HEADERS = {
    "RateLimit-Limit": header("Requests allowed per client IP per minute."),
    "RateLimit-Remaining": header("Requests left in the current window."),
    "RateLimit-Reset": header("Seconds until the window frees up another request."),
}


def success(description: str, **headers: dict[str, Any]) -> dict[str, Any]:
    return {"description": description, "headers": {**RATE_LIMIT_HEADERS, **headers}}


def error(description: str, detail: str, **headers: dict[str, Any]) -> dict[str, Any]:
    response: dict[str, Any] = {
        "model": ErrorResponse,
        "description": description,
        "content": {"application/json": {"example": {"detail": detail}}},
    }
    if headers:
        response["headers"] = headers
    return response


AUTH_ERRORS: Responses = {
    401: error(
        "Missing or invalid API key.",
        "Invalid or missing API key",
        **{"WWW-Authenticate": header("Authentication scheme to use.", "string")},
    ),
    429: error(
        "Too many requests from this client, or too many wrong API keys.",
        "Too many requests",
        **{"Retry-After": header("Seconds to wait before retrying.")},
    ),
}
NOT_FOUND: Responses = {404: error("No user with that id.", f"User {EXAMPLE_ID} not found")}
CONFLICT: Responses = {
    409: error(
        "Username or email already used by another user.",
        "A user with this username already exists",
    )
}
WRITE_ERRORS: Responses = {
    413: error("Body larger than 16 KB.", "Request body is larger than 16384 bytes"),
    415: error("Body is not JSON.", "Content-Type must be application/json"),
}
