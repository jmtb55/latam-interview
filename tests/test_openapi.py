from typing import Any

import pytest
from fastapi.testclient import TestClient

USERS = "/api/v1/users"
USER = "/api/v1/users/{user_id}"


@pytest.fixture(scope="module")
def spec() -> dict[str, Any]:
    from app.main import app

    with TestClient(app) as client:
        return client.get("/openapi.json").json()


def test_operation_ids_are_readable(spec: dict[str, Any]) -> None:
    ids = {op["operationId"] for path in spec["paths"].values() for op in path.values()}

    assert ids == {
        "create_user",
        "list_users",
        "get_user",
        "replace_user",
        "update_user",
        "delete_user",
        "liveness",
        "readiness",
    }


def test_every_user_operation_documents_auth_errors(spec: dict[str, Any]) -> None:
    for path in (USERS, USER):
        for operation in spec["paths"][path].values():
            assert {"401", "429"} <= set(operation["responses"])
            assert operation["security"] == [{"ApiKey": []}, {"ApiKeyHeader": []}]


def test_create_documents_examples_and_headers(spec: dict[str, Any]) -> None:
    create = spec["paths"][USERS]["post"]

    examples = create["requestBody"]["content"]["application/json"]["examples"]
    assert set(examples) == {"minimal", "admin", "inactive_guest"}
    headers = create["responses"]["201"]["headers"]
    assert {"Location", "RateLimit-Limit", "RateLimit-Remaining", "RateLimit-Reset"} <= set(headers)
    assert {"409", "413", "415", "422"} <= set(create["responses"])


def test_patch_documents_examples(spec: dict[str, Any]) -> None:
    patch = spec["paths"][USER]["patch"]

    examples = patch["requestBody"]["content"]["application/json"]["examples"]
    assert set(examples) == {"deactivate", "promote", "rename"}


@pytest.mark.parametrize(
    ("path", "method", "status"),
    [
        (USER, "get", "404"),
        (USER, "put", "409"),
        (USERS, "get", "401"),
        (USERS, "get", "429"),
    ],
)
def test_error_responses_have_examples(
    spec: dict[str, Any], path: str, method: str, status: str
) -> None:
    response = spec["paths"][path][method]["responses"][status]

    assert response["content"]["application/json"]["example"]["detail"]


def test_429_documents_retry_after(spec: dict[str, Any]) -> None:
    response = spec["paths"][USERS]["get"]["responses"]["429"]

    assert "Retry-After" in response["headers"]


def test_path_parameter_is_described(spec: dict[str, Any]) -> None:
    param = spec["paths"][USER]["get"]["parameters"][0]

    assert param["name"] == "user_id"
    assert param["description"]
    assert param["schema"]["format"] == "uuid"


def test_user_fields_have_descriptions(spec: dict[str, Any]) -> None:
    fields = spec["components"]["schemas"]["UserCreate"]["properties"]

    for name in ("username", "email", "first_name", "last_name", "role", "active"):
        assert fields[name].get("description"), name


def test_health_endpoints_document_their_body(spec: dict[str, Any]) -> None:
    ready = spec["paths"]["/health/ready"]["get"]["responses"]

    assert ready["200"]["content"]["application/json"]["example"] == {
        "status": "ok",
        "database": "up",
    }
    assert ready["503"]["content"]["application/json"]["example"]["database"] == "down"
