import uuid

import pytest
from fastapi.testclient import TestClient

from tests.utils import USERS_URL, user_payload


class TestPatch:
    def test_updates_only_sent_fields(self, client: TestClient, make_user) -> None:
        user = make_user()

        response = client.patch(f"{USERS_URL}/{user['id']}", json={"role": "admin"})

        assert response.status_code == 200
        body = response.json()
        assert body["role"] == "admin"
        for field in ("username", "email", "first_name", "last_name", "active", "created_at"):
            assert body[field] == user[field]

    def test_bumps_updated_at(self, client: TestClient, make_user) -> None:
        user = make_user()

        body = client.patch(f"{USERS_URL}/{user['id']}", json={"first_name": "New"}).json()

        assert body["updated_at"] > user["updated_at"]
        assert body["created_at"] == user["created_at"]

    def test_change_is_persisted(self, client: TestClient, make_user) -> None:
        user = make_user()

        client.patch(f"{USERS_URL}/{user['id']}", json={"active": False})

        assert client.get(f"{USERS_URL}/{user['id']}").json()["active"] is False

    def test_normalizes_username_and_email(self, client: TestClient, make_user) -> None:
        user = make_user()

        body = client.patch(
            f"{USERS_URL}/{user['id']}", json={"username": "NewName", "email": "New@Example.com"}
        ).json()

        assert body["username"] == "newname"
        assert body["email"] == "new@example.com"

    def test_keeping_own_username_is_not_a_conflict(self, client: TestClient, make_user) -> None:
        user = make_user()

        response = client.patch(
            f"{USERS_URL}/{user['id']}",
            json={"username": user["username"], "email": user["email"]},
        )

        assert response.status_code == 200

    @pytest.mark.parametrize("field", ["username", "email"])
    def test_taking_another_users_value_returns_409(
        self, client: TestClient, make_user, field: str
    ) -> None:
        other = make_user()
        user = make_user()

        response = client.patch(f"{USERS_URL}/{user['id']}", json={field: other[field]})

        assert response.status_code == 409

    def test_unknown_user_returns_404(self, client: TestClient) -> None:
        response = client.patch(f"{USERS_URL}/{uuid.uuid4()}", json={"role": "guest"})

        assert response.status_code == 404

    @pytest.mark.parametrize(
        "body",
        [
            {},
            {"username": None},
            {"active": None},
            {"role": "root"},
            {"email": "nope"},
            {"id": str(uuid.uuid4())},
            {"updated_at": "2020-01-01T00:00:00Z"},
        ],
    )
    def test_invalid_body_returns_422(self, client: TestClient, make_user, body: dict) -> None:
        user = make_user()

        response = client.patch(f"{USERS_URL}/{user['id']}", json=body)

        assert response.status_code == 422


class TestPut:
    def test_replaces_all_fields(self, client: TestClient, make_user) -> None:
        user = make_user(role="admin", active=False)
        replacement = user_payload(first_name="Maria", last_name="Lopez")

        response = client.put(f"{USERS_URL}/{user['id']}", json=replacement)

        assert response.status_code == 200
        body = response.json()
        assert body["id"] == user["id"]
        assert body["username"] == replacement["username"]
        assert body["email"] == replacement["email"]
        assert body["first_name"] == "Maria"
        assert body["last_name"] == "Lopez"
        assert body["role"] == "user"
        assert body["active"] is True
        assert body["created_at"] == user["created_at"]
        assert body["updated_at"] > user["updated_at"]

    def test_missing_required_field_returns_422(self, client: TestClient, make_user) -> None:
        user = make_user()

        response = client.put(f"{USERS_URL}/{user['id']}", json={"role": "guest"})

        assert response.status_code == 422

    def test_unknown_user_returns_404(self, client: TestClient) -> None:
        response = client.put(f"{USERS_URL}/{uuid.uuid4()}", json=user_payload())

        assert response.status_code == 404

    def test_conflict_with_other_user_returns_409(self, client: TestClient, make_user) -> None:
        other = make_user()
        user = make_user()

        response = client.put(f"{USERS_URL}/{user['id']}", json=user_payload(email=other["email"]))

        assert response.status_code == 409
