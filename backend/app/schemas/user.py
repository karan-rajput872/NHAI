"""Pydantic schemas for authentication, JWT responses, and user administration."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

UserRole = Literal["ADMIN", "ENGINEER", "REVIEWER"]


class LoginRequest(BaseModel):
    """Email and password credentials for JWT login."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    """Public-safe user representation (never includes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str | None = None
    role: UserRole
    is_active: bool
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    """Bearer JWT access token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class UserCreateRequest(BaseModel):
    """Administrator-only user creation payload."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=200)
    role: UserRole = "ENGINEER"
    is_active: bool = True


class UserUpdateRequest(BaseModel):
    """Administrator-only user role/status/profile update payload."""

    full_name: str | None = Field(default=None, max_length=200)
    role: UserRole | None = None
    is_active: bool | None = None


class UserListResponse(BaseModel):
    """Paginated list of users for administrator inspection."""

    items: list[UserResponse]
    total_records: int
