import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Role = Literal[
    "founder", "collaborator", "researcher", "mentor", "investor", "supplier"
]
AgeGroup = Literal["adult", "minor"]


# A pragmatic address check: one "@", no whitespace, a dotted domain. Delivery is never
# attempted, so stricter RFC validation would add a dependency without adding safety.
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$",
    ),
]


def _clean_email(value: str) -> str:
    return value.strip().lower()


class RegisterRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=256)
    display_name: str = Field(min_length=1, max_length=80)
    role: Role = "founder"
    age_group: AgeGroup

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return _clean_email(value)

    @field_validator("display_name")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("display_name must not be blank")
        return value


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return _clean_email(value)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class RecoveryRequest(BaseModel):
    email: Email
    recovery_code: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _lower(cls, value: str) -> str:
        return _clean_email(value)


class RolesUpdateRequest(BaseModel):
    primary_role: Role
    roles: list[Role] = Field(min_length=1, max_length=6)


class AccountDeleteRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    primary_role: Role
    roles: list[Role]
    age_group: AgeGroup
    created_at: datetime


class SessionResponse(BaseModel):
    user: UserResponse
    csrf_token: str
    # Present only on registration and after a recovery: shown once, never retrievable.
    recovery_code: str | None = None
