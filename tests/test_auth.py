import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.ratelimit import SlidingWindowLimiter
from app.security import hash_api_key
from tests.utils import TEST_API_KEY, USERS_URL, user_payload


@pytest.fixture
def anon(client: TestClient) -> TestClient:
    del client.headers["Authorization"]
    return client


def test_missing_key_returns_401(anon: TestClient) -> None:
    response = anon.get(USERS_URL)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid or missing API key"}
    assert response.headers["www-authenticate"].startswith("Bearer")


@pytest.mark.parametrize(
    "authorization",
    [
        "Bearer wrong-key",
        "Bearer ",
        f"Basic {TEST_API_KEY}",
        TEST_API_KEY,
        f"Bearer {TEST_API_KEY}x",
    ],
)
def test_invalid_authorization_returns_401(anon: TestClient, authorization: str) -> None:
    response = anon.get(USERS_URL, headers={"Authorization": authorization})

    assert response.status_code == 401


def test_scheme_is_case_insensitive(anon: TestClient) -> None:
    response = anon.get(USERS_URL, headers={"Authorization": f"bearer {TEST_API_KEY}"})

    assert response.status_code == 200


def test_x_api_key_header_is_accepted(anon: TestClient) -> None:
    response = anon.get(USERS_URL, headers={"X-API-Key": TEST_API_KEY})

    assert response.status_code == 200


def test_wrong_x_api_key_returns_401_and_counts(anon: TestClient) -> None:
    app.state.auth_failure_limiter = SlidingWindowLimiter(1, 300)

    assert anon.get(USERS_URL, headers={"X-API-Key": "guess"}).status_code == 401
    assert anon.get(USERS_URL, headers={"X-API-Key": TEST_API_KEY}).status_code == 429


def test_authorization_header_wins_over_x_api_key(anon: TestClient) -> None:
    response = anon.get(
        USERS_URL, headers={"Authorization": "Bearer wrong", "X-API-Key": TEST_API_KEY}
    )

    assert response.status_code == 401


def test_key_in_query_string_is_not_accepted(anon: TestClient) -> None:
    response = anon.get(USERS_URL, params={"api_key": TEST_API_KEY})

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", USERS_URL),
        ("POST", USERS_URL),
        ("GET", f"{USERS_URL}/{uuid.uuid4()}"),
        ("PUT", f"{USERS_URL}/{uuid.uuid4()}"),
        ("PATCH", f"{USERS_URL}/{uuid.uuid4()}"),
        ("DELETE", f"{USERS_URL}/{uuid.uuid4()}"),
        ("GET", "/api/v1/unknown"),
        ("GET", "/api/v2/users"),
    ],
)
def test_every_api_path_requires_key(anon: TestClient, method: str, path: str) -> None:
    response = anon.request(method, path, json=user_payload())

    assert response.status_code == 401


def test_unauthenticated_write_is_rejected_before_reading_the_body(anon: TestClient) -> None:
    response = anon.post(USERS_URL, content=b"not json", headers={"content-type": "text/plain"})

    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/health", "/health/ready", "/docs", "/openapi.json"])
def test_public_paths_do_not_need_key(anon: TestClient, path: str) -> None:
    assert anon.get(path).status_code == 200


def test_any_configured_key_is_accepted(anon: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    hashes = f"{hash_api_key('old-key')}, {hash_api_key('new-key')}"
    monkeypatch.setattr(get_settings(), "api_key_hashes", hashes)

    for key in ("old-key", "new-key"):
        response = anon.get(USERS_URL, headers={"Authorization": f"Bearer {key}"})
        assert response.status_code == 200


def test_no_configured_keys_rejects_everything(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "api_key_hashes", "")

    assert client.get(USERS_URL).status_code == 401


def test_rejected_key_is_not_logged(anon: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    anon.get(USERS_URL, headers={"Authorization": "Bearer leaked-secret-value"})

    assert "authentication failed" in caplog.text
    assert "leaked-secret-value" not in caplog.text


def test_repeated_wrong_keys_lock_out_the_client(anon: TestClient) -> None:
    app.state.auth_failure_limiter = SlidingWindowLimiter(3, 300)
    for _ in range(3):
        assert anon.get(USERS_URL, headers={"Authorization": "Bearer guess"}).status_code == 401

    response = anon.get(USERS_URL, headers={"Authorization": f"Bearer {TEST_API_KEY}"})

    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_requests_without_a_key_do_not_count_towards_lockout(anon: TestClient) -> None:
    app.state.auth_failure_limiter = SlidingWindowLimiter(3, 300)
    for _ in range(10):
        assert anon.get(USERS_URL).status_code == 401

    response = anon.get(USERS_URL, headers={"Authorization": f"Bearer {TEST_API_KEY}"})

    assert response.status_code == 200


def test_lockout_is_per_client(anon: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "trusted_proxy_hops", 1)
    app.state.auth_failure_limiter = SlidingWindowLimiter(1, 300)
    valid = f"Bearer {TEST_API_KEY}"
    anon.get(USERS_URL, headers={"Authorization": "Bearer guess", "X-Forwarded-For": "203.0.113.1"})

    locked = anon.get(USERS_URL, headers={"Authorization": valid, "X-Forwarded-For": "203.0.113.1"})
    other = anon.get(USERS_URL, headers={"Authorization": valid, "X-Forwarded-For": "203.0.113.2"})

    assert locked.status_code == 429
    assert other.status_code == 200


def test_openapi_documents_the_api_key_scheme(anon: TestClient) -> None:
    spec = anon.get("/openapi.json").json()

    assert spec["components"]["securitySchemes"]["ApiKey"]["scheme"] == "bearer"
    assert spec["components"]["securitySchemes"]["ApiKeyHeader"]["name"] == "X-API-Key"
    assert spec["paths"]["/api/v1/users"]["get"]["security"] == [
        {"ApiKey": []},
        {"ApiKeyHeader": []},
    ]
