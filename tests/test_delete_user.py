import uuid

from fastapi.testclient import TestClient

from tests.utils import USERS_URL


def test_delete_user_returns_204_and_removes_it(client: TestClient, make_user) -> None:
    user = make_user()

    response = client.delete(f"{USERS_URL}/{user['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(f"{USERS_URL}/{user['id']}").status_code == 404


def test_delete_user_twice_returns_404(client: TestClient, make_user) -> None:
    user = make_user()
    client.delete(f"{USERS_URL}/{user['id']}")

    response = client.delete(f"{USERS_URL}/{user['id']}")

    assert response.status_code == 404


def test_delete_unknown_user_returns_404(client: TestClient) -> None:
    response = client.delete(f"{USERS_URL}/{uuid.uuid4()}")

    assert response.status_code == 404


def test_deleted_username_can_be_reused(client: TestClient, make_user) -> None:
    user = make_user(username="reusable")
    client.delete(f"{USERS_URL}/{user['id']}")

    make_user(username="reusable")
