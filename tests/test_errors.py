import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db import get_session
from app.main import app
from app.repository import UserRepository
from tests.utils import AUTH_HEADER, USERS_URL


def test_database_outage_returns_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args, **kwargs):
        raise OperationalError("SELECT", {}, Exception("server closed the connection"))

    monkeypatch.setattr(UserRepository, "get", fail)

    response = client.get(f"{USERS_URL}/{uuid.uuid4()}")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_unexpected_error_returns_generic_500(session, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(UserRepository, "get", boom)
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app, headers=AUTH_HEADER, raise_server_exceptions=False) as client:
            response = client.get(f"{USERS_URL}/{uuid.uuid4()}")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "secret" not in response.text
