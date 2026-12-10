import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.ratelimit import SlidingWindowLimiter
from tests.utils import USERS_URL, user_payload


@pytest.fixture
def limited(monkeypatch: pytest.MonkeyPatch) -> None:
    app.state.request_limiter = SlidingWindowLimiter(3, 60)


def chunks(data: bytes, size: int = 1024) -> Iterator[bytes]:
    for i in range(0, len(data), size):
        yield data[i : i + size]


class TestRateLimit:
    def test_requests_over_the_limit_get_429(self, client: TestClient, limited: None) -> None:
        for _ in range(3):
            assert client.get(USERS_URL).status_code == 200

        response = client.get(USERS_URL)

        assert response.status_code == 429
        assert response.json() == {"detail": "Too many requests"}
        assert 0 < int(response.headers["retry-after"]) <= 60

    def test_responses_advertise_the_limit(self, client: TestClient, limited: None) -> None:
        first = client.get(USERS_URL)
        second = client.get(USERS_URL)

        assert first.headers["ratelimit-limit"] == "3"
        assert first.headers["ratelimit-remaining"] == "2"
        assert second.headers["ratelimit-remaining"] == "1"
        assert 0 < int(second.headers["ratelimit-reset"]) <= 60

    def test_429_includes_limit_headers(self, client: TestClient, limited: None) -> None:
        for _ in range(3):
            client.get(USERS_URL)

        response = client.get(USERS_URL)

        assert response.headers["ratelimit-remaining"] == "0"
        assert response.headers["retry-after"] == response.headers["ratelimit-reset"]

    def test_health_is_not_rate_limited(self, client: TestClient, limited: None) -> None:
        for _ in range(5):
            assert client.get("/health").status_code == 200

    def test_spoofed_forwarded_for_does_not_bypass_limit(
        self, client: TestClient, limited: None, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)
        for i in range(3):
            client.get(USERS_URL, headers={"X-Forwarded-For": f"10.0.0.{i}, 198.51.100.7"})

        response = client.get(USERS_URL, headers={"X-Forwarded-For": "10.0.0.99, 198.51.100.7"})

        assert response.status_code == 429

    def test_forwarded_for_is_ignored_without_trusted_proxies(
        self, client: TestClient, limited: None
    ) -> None:
        for i in range(3):
            client.get(USERS_URL, headers={"X-Forwarded-For": f"198.51.100.{i}"})

        response = client.get(USERS_URL, headers={"X-Forwarded-For": "198.51.100.200"})

        assert response.status_code == 429


class TestRequestBody:
    def test_body_over_the_limit_returns_413(self, client: TestClient) -> None:
        payload = user_payload(first_name="x" * (get_settings().max_body_bytes + 1))

        response = client.post(USERS_URL, json=payload)

        assert response.status_code == 413

    def test_chunked_body_over_the_limit_returns_413(self, client: TestClient) -> None:
        body = json.dumps(user_payload(last_name="y" * 20_000)).encode()

        response = client.post(
            USERS_URL, content=chunks(body), headers={"content-type": "application/json"}
        )

        assert response.status_code == 413

    def test_chunked_body_under_the_limit_is_accepted(self, client: TestClient) -> None:
        body = json.dumps(user_payload()).encode()

        response = client.post(
            USERS_URL, content=chunks(body, 16), headers={"content-type": "application/json"}
        )

        assert response.status_code == 201

    @pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded"])
    def test_non_json_content_type_returns_415(self, client: TestClient, content_type: str) -> None:
        response = client.post(
            USERS_URL, content=json.dumps(user_payload()), headers={"content-type": content_type}
        )

        assert response.status_code == 415

    def test_missing_content_type_returns_415(self, client: TestClient) -> None:
        response = client.post(USERS_URL, content=json.dumps(user_payload()).encode())

        assert response.status_code == 415

    def test_json_with_charset_is_accepted(self, client: TestClient) -> None:
        response = client.post(
            USERS_URL,
            content=json.dumps(user_payload()),
            headers={"content-type": "application/json; charset=utf-8"},
        )

        assert response.status_code == 201

    def test_reads_are_not_checked_for_content_type(self, client: TestClient, make_user) -> None:
        user = make_user()

        assert client.get(f"{USERS_URL}/{user['id']}").status_code == 200
        assert client.delete(f"{USERS_URL}/{user['id']}").status_code == 204
