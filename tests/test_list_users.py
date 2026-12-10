import pytest
from fastapi.testclient import TestClient

from tests.utils import USERS_URL


def test_list_users_empty(client: TestClient) -> None:
    response = client.get(USERS_URL)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_list_users_returns_users_oldest_first(client: TestClient, make_user) -> None:
    created = [make_user() for _ in range(3)]

    body = client.get(USERS_URL).json()

    assert body["total"] == 3
    assert [u["id"] for u in body["items"]] == [u["id"] for u in created]


def test_list_users_paginates(client: TestClient, make_user) -> None:
    created = [make_user() for _ in range(5)]

    body = client.get(USERS_URL, params={"limit": 2, "offset": 2}).json()

    assert body["total"] == 5
    assert body["limit"] == 2
    assert body["offset"] == 2
    assert [u["id"] for u in body["items"]] == [u["id"] for u in created[2:4]]


def test_list_users_offset_past_end_returns_empty_page(client: TestClient, make_user) -> None:
    make_user()

    body = client.get(USERS_URL, params={"offset": 10}).json()

    assert body["items"] == []
    assert body["total"] == 1


def test_list_users_filters_by_role(client: TestClient, make_user) -> None:
    admin = make_user(role="admin")
    make_user(role="guest")
    make_user()

    body = client.get(USERS_URL, params={"role": "admin"}).json()

    assert body["total"] == 1
    assert body["items"][0]["id"] == admin["id"]


def test_list_users_filters_by_active(client: TestClient, make_user) -> None:
    make_user(active=True)
    inactive = make_user(active=False)

    body = client.get(USERS_URL, params={"active": "false"}).json()

    assert body["total"] == 1
    assert body["items"][0]["id"] == inactive["id"]


def test_list_users_combines_filters(client: TestClient, make_user) -> None:
    make_user(role="admin", active=True)
    target = make_user(role="admin", active=False)
    make_user(role="guest", active=False)

    body = client.get(USERS_URL, params={"role": "admin", "active": False}).json()

    assert [u["id"] for u in body["items"]] == [target["id"]]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"limit": "ten"},
        {"role": "owner"},
        {"active": "sometimes"},
    ],
)
def test_list_users_invalid_query_returns_422(client: TestClient, params: dict) -> None:
    response = client.get(USERS_URL, params=params)

    assert response.status_code == 422
