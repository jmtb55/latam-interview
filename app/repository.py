"""Database access for users. Raises domain errors that errors.py turns into
HTTP responses, so the routers stay free of SQL and status codes."""

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.errors import UserConflictError, UserNotFoundError
from app.models import Role, User, utcnow


class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, user_id: uuid.UUID) -> User:
        user = self.session.get(User, user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        return user

    def list(
        self,
        *,
        limit: int,
        offset: int,
        role: Role | None = None,
        active: bool | None = None,
    ) -> tuple[list[User], int]:
        query = select(User)
        if role is not None:
            query = query.where(User.role == role)
        if active is not None:
            query = query.where(User.active == active)

        total = self.session.scalar(select(func.count()).select_from(query.subquery())) or 0
        users = self.session.scalars(
            query.order_by(User.created_at, User.id).limit(limit).offset(offset)
        ).all()
        return list(users), total

    def create(self, data: dict[str, Any]) -> User:
        self._check_unique(data)
        now = utcnow()
        user = User(**data, created_at=now, updated_at=now)
        self.session.add(user)
        self._commit()
        return user

    def update(self, user_id: uuid.UUID, changes: dict[str, Any]) -> User:
        user = self.get(user_id)
        self._check_unique(changes, exclude_id=user.id)
        for field, value in changes.items():
            setattr(user, field, value)
        self._commit()
        return user

    def delete(self, user_id: uuid.UUID) -> None:
        user = self.get(user_id)
        self.session.delete(user)
        self.session.commit()

    def _check_unique(self, data: dict[str, Any], exclude_id: uuid.UUID | None = None) -> None:
        for field in ("username", "email"):
            if data.get(field) is None:
                continue
            query = select(User.id).where(getattr(User, field) == data[field])
            if exclude_id is not None:
                query = query.where(User.id != exclude_id)
            if self.session.scalar(query) is not None:
                raise UserConflictError(f"A user with this {field} already exists")

    def _commit(self) -> None:
        # The pre-check above can race with a concurrent request; the unique
        # constraints are the real guarantee.
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise UserConflictError("Username or email already exists") from exc
