import itertools
from typing import Any

USERS_URL = "/api/v1/users"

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
