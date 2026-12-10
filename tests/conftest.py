import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.main import app
from app.ratelimit import SlidingWindowLimiter
from app.security import hash_api_key
from tests.utils import AUTH_HEADER, TEST_API_KEY, USERS_URL, user_payload

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://users:users@localhost:5432/users_test"
)
ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = TEST_DATABASE_URL
    config.attributes["configure_logger"] = False
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    engine = create_engine(TEST_DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def security_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(get_settings(), "api_key_hashes", hash_api_key(TEST_API_KEY))
    # Tests may swap these for stricter limiters; they are put back afterwards.
    original = (app.state.request_limiter, app.state.auth_failure_limiter)
    app.state.request_limiter = SlidingWindowLimiter(1000, 60)
    app.state.auth_failure_limiter = SlidingWindowLimiter(1000, 300)
    yield
    app.state.request_limiter, app.state.auth_failure_limiter = original


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    # Each test runs inside a transaction that is rolled back at the end, so
    # commits made by the app only release a savepoint and nothing leaks between tests.
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        yield session
        session.close()
        transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app, headers=AUTH_HEADER) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(client: TestClient) -> Callable[..., dict[str, Any]]:
    def _make_user(**overrides: Any) -> dict[str, Any]:
        response = client.post(USERS_URL, json=user_payload(**overrides))
        assert response.status_code == 201, response.text
        return response.json()

    return _make_user
