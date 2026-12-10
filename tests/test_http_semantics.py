from fastapi.testclient import TestClient

from tests.utils import USERS_URL, user_payload


class TestTrailingSlash:
    def test_list_with_trailing_slash_is_served_without_redirect(self, client: TestClient) -> None:
        response = client.get(f"{USERS_URL}/", follow_redirects=False)

        assert response.status_code == 200
        assert "location" not in response.headers

    def test_create_with_trailing_slash(self, client: TestClient) -> None:
        response = client.post(f"{USERS_URL}/", json=user_payload(), follow_redirects=False)

        assert response.status_code == 201

    def test_item_routes_with_trailing_slash(self, client: TestClient, make_user) -> None:
        user = make_user()
        url = f"{USERS_URL}/{user['id']}/"

        assert client.get(url, follow_redirects=False).status_code == 200
        assert client.patch(url, json={"role": "guest"}, follow_redirects=False).status_code == 200
        assert client.delete(url, follow_redirects=False).status_code == 204

    def test_trailing_slash_still_needs_a_key(self, client: TestClient) -> None:
        del client.headers["Authorization"]

        assert client.get(f"{USERS_URL}/", follow_redirects=False).status_code == 401

    def test_bare_api_prefix_needs_a_key(self, client: TestClient) -> None:
        del client.headers["Authorization"]

        assert client.get("/api", follow_redirects=False).status_code == 401
        assert client.get("/api/", follow_redirects=False).status_code == 401

    def test_health_with_trailing_slash(self, client: TestClient) -> None:
        assert client.get("/health/", follow_redirects=False).status_code == 200


class TestHead:
    def test_head_matches_get_without_body(self, client: TestClient, make_user) -> None:
        make_user()
        get = client.get(USERS_URL)

        head = client.head(USERS_URL)

        assert head.status_code == 200
        assert head.content == b""
        assert head.headers["content-length"] == get.headers["content-length"]
        assert head.headers["content-type"] == "application/json"

    def test_head_on_health(self, client: TestClient) -> None:
        response = client.head("/health")

        assert response.status_code == 200
        assert response.content == b""

    def test_head_needs_a_key_under_api(self, client: TestClient) -> None:
        del client.headers["Authorization"]

        assert client.head(USERS_URL).status_code == 401
