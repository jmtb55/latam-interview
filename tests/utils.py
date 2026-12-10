import itertools
from typing import Any

USERS_URL = "/api/v1/users"
TEST_API_KEY = "test-api-key"
AUTH_HEADER = {"Authorization": f"Bearer {TEST_API_KEY}"}

_counter = itertools.count(1)


def user_payload(**overrides: Any) -> dict[str, Any]:
    n = next(_counter)
    payload = {
        "username": f"user{n}",
        "email": f"user{n}@example.com",
        "first_name": "Test",
        "last_name": f"User{n}",
    }
    payload.update(overrides)
    return payload
