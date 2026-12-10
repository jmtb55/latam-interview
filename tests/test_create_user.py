import uuid

import pytest
from fastapi.testclient import TestClient

from app.repository import UserRepository
from tests.utils import USERS_URL, user_payload


def test_create_user_returns_201_with_body_and_location(client: TestClient) -> None:
    payload = user_payload(username="jperez", email="juan.perez@example.com")

    response = client.post(USERS_URL, json=payload)

    assert response.status_code == 201
    body = response.json()
    uuid.UUID(body["id"])
    assert body["username"] == "jperez"
    assert body["email"] == "juan.perez@example.com"
    assert body["first_name"] == payload["first_name"]
    assert body["last_name"] == payload["last_name"]
    assert body["created_at"] == body["updated_at"]
    assert response.headers["location"] == f"{USERS_URL}/{body['id']}"


def test_create_user_defaults_role_and_active(client: TestClient) -> None:
    body = client.post(USERS_URL, json=user_payload()).json()

    assert body["role"] == "user"
    assert body["active"] is True


@pytest.mark.parametrize("role", ["admin", "user", "guest"])
def test_create_user_accepts_every_role(client: TestClient, role: str) -> None:
    response = client.post(USERS_URL, json=user_payload(role=role, active=False))

    assert response.status_code == 201
    assert response.json()["role"] == role
    assert response.json()["active"] is False


def test_create_user_normalizes_username_and_email(client: TestClient) -> None:
    payload = user_payload(username="  JPerez ", email="Juan.Perez@Example.COM")

    body = client.post(USERS_URL, json=payload).json()

    assert body["username"] == "jperez"
    assert body["email"] == "juan.perez@example.com"


def test_create_user_strips_names(client: TestClient) -> None:
    body = client.post(USERS_URL, json=user_payload(first_name="  Ana ", last_name=" Diaz")).json()

    assert body["first_name"] == "Ana"
    assert body["last_name"] == "Diaz"


def test_create_user_duplicate_username_returns_409(client: TestClient, make_user) -> None:
    make_user(username="taken")

    response = client.post(USERS_URL, json=user_payload(username="TAKEN"))

    assert response.status_code == 409
    assert "username" in response.json()["detail"]


def test_create_user_duplicate_email_returns_409(client: TestClient, make_user) -> None:
    make_user(email="taken@example.com")

    response = client.post(USERS_URL, json=user_payload(email="Taken@example.com"))

    assert response.status_code == 409
    assert "email" in response.json()["detail"]


def test_create_user_conflict_caught_by_database_constraint(
    client: TestClient, make_user, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_user(username="racer")
    monkeypatch.setattr(UserRepository, "_check_unique", lambda *args, **kwargs: None)

    response = client.post(USERS_URL, json=user_payload(username="racer"))

    assert response.status_code == 409


@pytest.mark.parametrize("field", ["username", "email", "first_name", "last_name"])
def test_create_user_missing_required_field_returns_422(client: TestClient, field: str) -> None:
    payload = user_payload()
    del payload[field]

    response = client.post(USERS_URL, json=payload)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("username", "ab"),
        ("username", "a" * 33),
        ("username", "has space"),
        ("username", "bad!chars"),
        ("email", "not-an-email"),
        ("email", "missing@tld"),
        ("first_name", ""),
        ("first_name", "   "),
        ("last_name", "x" * 101),
        ("role", "superuser"),
        ("active", "maybe"),
    ],
)
def test_create_user_invalid_value_returns_422(client: TestClient, field: str, value) -> None:
    response = client.post(USERS_URL, json=user_payload(**{field: value}))

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == field


@pytest.mark.parametrize("field", ["id", "created_at", "is_superuser"])
def test_create_user_rejects_unknown_or_read_only_fields(client: TestClient, field: str) -> None:
    response = client.post(USERS_URL, json=user_payload(**{field: "x"}))

    assert response.status_code == 422


def test_create_user_rejects_malformed_json(client: TestClient) -> None:
    response = client.post(
        USERS_URL, content='{"username": ', headers={"content-type": "application/json"}
    )

    assert response.status_code == 422
