import uuid

from fastapi.testclient import TestClient

from tests.utils import USERS_URL


def test_get_user_returns_user(client: TestClient, make_user) -> None:
    user = make_user()

    response = client.get(f"{USERS_URL}/{user['id']}")

    assert response.status_code == 200
    assert response.json() == user


def test_get_user_unknown_id_returns_404(client: TestClient) -> None:
    missing = uuid.uuid4()

    response = client.get(f"{USERS_URL}/{missing}")

    assert response.status_code == 404
    assert response.json() == {"detail": f"User {missing} not found"}


def test_get_user_malformed_id_returns_422(client: TestClient) -> None:
    response = client.get(f"{USERS_URL}/not-a-uuid")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "user_id"]
