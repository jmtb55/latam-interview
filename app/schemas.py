import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

from app.models import Role


def _normalize(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


Username = Annotated[
    str,
    BeforeValidator(_normalize),
    StringConstraints(min_length=3, max_length=32, pattern=r"^[a-z0-9_.-]+$"),
    Field(description="3-32 chars: letters, digits, '.', '_' or '-'. Stored in lowercase."),
]
Email = Annotated[
    EmailStr,
    BeforeValidator(_normalize),
    Field(max_length=254, description="Stored in lowercase."),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

USER_EXAMPLE = {
    "username": "jperez",
    "email": "juan.perez@example.com",
    "first_name": "Juan",
    "last_name": "Perez",
    "role": "user",
    "active": True,
}


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [USER_EXAMPLE]})

    username: Username
    email: Email
    first_name: Name
    last_name: Name
    role: Role = Role.USER
    active: bool = True


class UserUpdate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"role": "admin"}, {"active": False}]},
    )

    username: Username | None = None
    email: Email | None = None
    first_name: Name | None = None
    last_name: Name | None = None
    role: Role | None = None
    active: bool | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        nulls = sorted(f for f in self.model_fields_set if getattr(self, f) is None)
        if nulls:
            raise ValueError(f"fields cannot be null: {', '.join(nulls)}")
        return self


class UserRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b",
                    **USER_EXAMPLE,
                    "created_at": "2026-01-15T12:00:00Z",
                    "updated_at": "2026-01-15T12:00:00Z",
                }
            ]
        },
    )

    id: uuid.UUID
    username: str
    email: str
    first_name: str
    last_name: str
    role: Role
    active: bool
    created_at: datetime
    updated_at: datetime


class UserPage(BaseModel):
    items: list[UserRead]
    total: int
    limit: int
    offset: int


class ErrorResponse(BaseModel):
    detail: str
