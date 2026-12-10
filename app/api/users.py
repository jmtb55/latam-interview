import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, Security, status

from app.api.deps import UserRepositoryDep
from app.models import Role, User
from app.schemas import ErrorResponse, UserCreate, UserPage, UserRead, UserUpdate
from app.security import bearer_scheme

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Security(bearer_scheme)],
    responses={
        401: {"model": ErrorResponse, "description": "Missing or invalid API key"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
    },
)

NOT_FOUND = {404: {"model": ErrorResponse, "description": "User not found"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Username or email already in use"}}
WRITE = {
    413: {"model": ErrorResponse, "description": "Request body too large"},
    415: {"model": ErrorResponse, "description": "Content-Type is not application/json"},
}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UserRead,
    responses={**CONFLICT, **WRITE},
    summary="Create a user",
)
def create_user(
    payload: UserCreate, repo: UserRepositoryDep, request: Request, response: Response
) -> User:
    """Creates a user. `username` and `email` must be unique (case-insensitive).

    `role` defaults to `user` and `active` to `true`. The `Location` header points
    to the new resource.
    """
    user = repo.create(payload.model_dump())
    response.headers["Location"] = str(request.app.url_path_for("get_user", user_id=user.id))
    logger.info("created user %s", user.id)
    return user


@router.get("", response_model=UserPage, summary="List users")
def list_users(
    repo: UserRepositoryDep,
    limit: Annotated[int, Query(ge=1, le=100, description="Page size")] = 20,
    offset: Annotated[int, Query(ge=0, description="Number of users to skip")] = 0,
    role: Annotated[Role | None, Query(description="Filter by role")] = None,
    active: Annotated[bool | None, Query(description="Filter by active flag")] = None,
) -> UserPage:
    """Returns users ordered by creation date, oldest first, with offset pagination."""
    users, total = repo.list(limit=limit, offset=offset, role=role, active=active)
    return UserPage(
        items=[UserRead.model_validate(u) for u in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{user_id}", response_model=UserRead, responses=NOT_FOUND, summary="Get a user")
def get_user(user_id: uuid.UUID, repo: UserRepositoryDep) -> User:
    """Returns a single user by id."""
    return repo.get(user_id)


@router.put(
    "/{user_id}",
    response_model=UserRead,
    responses={**NOT_FOUND, **CONFLICT, **WRITE},
    summary="Replace a user",
)
def replace_user(user_id: uuid.UUID, payload: UserCreate, repo: UserRepositoryDep) -> User:
    """Replaces every editable field. Omitted optional fields go back to their
    defaults (`role=user`, `active=true`)."""
    user = repo.update(user_id, payload.model_dump())
    logger.info("replaced user %s", user.id)
    return user


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    responses={**NOT_FOUND, **CONFLICT, **WRITE},
    summary="Update a user",
)
def update_user(user_id: uuid.UUID, payload: UserUpdate, repo: UserRepositoryDep) -> User:
    """Updates only the fields sent in the body. Use `{"active": false}` to deactivate
    a user without deleting it."""
    user = repo.update(user_id, payload.model_dump(exclude_unset=True))
    logger.info("updated user %s fields=%s", user.id, sorted(payload.model_fields_set))
    return user


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=NOT_FOUND,
    summary="Delete a user",
)
def delete_user(user_id: uuid.UUID, repo: UserRepositoryDep) -> Response:
    """Permanently deletes a user."""
    repo.delete(user_id)
    logger.info("deleted user %s", user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
