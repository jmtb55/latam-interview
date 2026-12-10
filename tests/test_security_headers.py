import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app
from tests.utils import USERS_URL

API_CSP = "default-src 'none'; frame-ancestors 'none'"
COMMON = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "strict-transport-security": "max-age=63072000; includeSubDomains",
}


@pytest.mark.parametrize("path", [USERS_URL, "/health", f"{USERS_URL}/not-a-uuid"])
def test_api_responses_have_security_headers(client: TestClient, path: str) -> None:
    response = client.get(path)

    for name, value in COMMON.items():
        assert response.headers[name] == value
    assert response.headers["content-security-policy"] == API_CSP
    assert response.headers["cache-control"] == "no-store"


def test_error_responses_have_security_headers(client: TestClient) -> None:
    response = client.get(USERS_URL, headers={"Authorization": "Bearer nope"})

    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"


def test_docs_csp_allows_swagger_assets_only(client: TestClient) -> None:
    response = client.get("/docs")

    csp = response.headers["content-security-policy"]
    assert "https://cdn.jsdelivr.net" in csp
    assert "frame-ancestors 'none'" in csp
    assert response.headers["x-frame-options"] == "DENY"


def test_redoc_is_disabled(client: TestClient) -> None:
    assert client.get("/redoc").status_code == 404


def test_docs_can_be_turned_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "docs_enabled", False)

    with TestClient(create_app()) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/", follow_redirects=False).status_code == 404
