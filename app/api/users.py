"""CRUD endpoints for users. Everything here sits under /api/ and needs an API key."""

import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Path, Query, Request, Response, Security, status

from app.api.deps import UserRepositoryDep
from app.api.openapi import (
    AUTH_ERRORS,
    CONFLICT,
    EXAMPLE_ID,
    NOT_FOUND,
    WRITE_ERRORS,
    header,
    success,
)
from app.models import Role, User
from app.schemas import UserCreate, UserPage, UserRead, UserUpdate
from app.security import api_key_header_scheme, bearer_scheme

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Security(bearer_scheme), Security(api_key_header_scheme)],
    responses=AUTH_ERRORS,
)

CREATE_EXAMPLES: dict[str, Any] = {
    "minimal": {
        "summary": "Only the required fields",
        "description": "`role` defaults to `user` and `active` to `true`.",
        "value": {
            "username": "jperez",
            "email": "juan.perez@example.com",
            "first_name": "Juan",
            "last_name": "Perez",
        },
    },
    "admin": {
        "summary": "Admin user",
        "value": {
            "username": "mgonzalez",
            "email": "maria.gonzalez@example.com",
            "first_name": "Maria",
            "last_name": "Gonzalez",
            "role": "admin",
        },
    },
    "inactive_guest": {
        "summary": "Inactive guest",
        "value": {
            "username": "guest.01",
            "email": "guest01@example.com",
            "first_name": "Ana",
            "last_name": "Rojas",
            "role": "guest",
            "active": False,
        },
    },
}
UPDATE_EXAMPLES: dict[str, Any] = {
    "deactivate": {"summary": "Deactivate a user", "value": {"active": False}},
    "promote": {"summary": "Make a user admin", "value": {"role": "admin"}},
    "rename": {
        "summary": "Change the name",
        "value": {"first_name": "Juan Carlos", "last_name": "Perez Soto"},
    },
}

UserId = Annotated[
    uuid.UUID, Path(description="Id of the user, as returned on creation.", examples=[EXAMPLE_ID])
]
NewUser = Annotated[UserCreate, Body(openapi_examples=CREATE_EXAMPLES)]
UserChanges = Annotated[UserUpdate, Body(openapi_examples=UPDATE_EXAMPLES)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UserRead,
    responses={
        201: success(
            "User created.",
            Location=header("Path of the new user.", "string"),
        ),
        **CONFLICT,
        **WRITE_ERRORS,
    },
    summary="Create a user",
)
def create_user(
    payload: NewUser, repo: UserRepositoryDep, request: Request, response: Response
) -> User:
    """Creates a user. `username` and `email` must be unique (case-insensitive).

    `role` defaults to `user` and `active` to `true`. The `Location` header points
    to the new resource.
    """
    user = repo.create(payload.model_dump())
    response.headers["Location"] = str(request.app.url_path_for("get_user", user_id=user.id))
    logger.info("created user %s", user.id)
    return user


@router.get(
    "",
    response_model=UserPage,
    responses={200: success("A page of users.")},
    summary="List users",
)
def list_users(
    repo: UserRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100, description="Page size.", examples=[20])] = 20,
    offset: Annotated[int, Query(ge=0, description="Number of users to skip.", examples=[0])] = 0,
    role: Annotated[Role | None, Query(description="Only users with this role.")] = None,
    active: Annotated[bool | None, Query(description="Only active or inactive users.")] = None,
) -> UserPage:
    """Returns users ordered by creation date, oldest first. Use `limit` and
    `offset` to page through them; `total` is the count across all pages."""
    users, total = repo.list(limit=limit, offset=offset, role=role, active=active)
    return UserPage(
        items=[UserRead.model_validate(u) for u in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{user_id}",
    response_model=UserRead,
    responses={200: success("The user."), **NOT_FOUND},
    summary="Get a user",
)
def get_user(user_id: UserId, repo: UserRepositoryDep) -> User:
    """Returns a single user by id."""
    return repo.get(user_id)


@router.put(
    "/{user_id}",
    response_model=UserRead,
    responses={200: success("The replaced user."), **NOT_FOUND, **CONFLICT, **WRITE_ERRORS},
    summary="Replace a user",
)
def replace_user(user_id: UserId, payload: NewUser, repo: UserRepositoryDep) -> User:
    """Replaces every editable field. Omitted optional fields go back to their
    defaults (`role=user`, `active=true`)."""
    user = repo.update(user_id, payload.model_dump())
    logger.info("replaced user %s", user.id)
    return user


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    responses={200: success("The updated user."), **NOT_FOUND, **CONFLICT, **WRITE_ERRORS},
    summary="Update a user",
)
def update_user(user_id: UserId, payload: UserChanges, repo: UserRepositoryDep) -> User:
    """Updates only the fields sent in the body. Use `{"active": false}` to deactivate
    a user without deleting it."""
    user = repo.update(user_id, payload.model_dump(exclude_unset=True))
    logger.info("updated user %s fields=%s", user.id, sorted(payload.model_fields_set))
    return user


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={204: success("User deleted. No body."), **NOT_FOUND},
    summary="Delete a user",
)
def delete_user(user_id: UserId, repo: UserRepositoryDep) -> Response:
    """Permanently deletes a user. To keep the record, set `active` to `false`
    with PATCH instead."""
    repo.delete(user_id)
    logger.info("deleted user %s", user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
