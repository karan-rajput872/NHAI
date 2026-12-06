"""Pydantic schemas for authentication, JWT responses, and user administration."""

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

UserRole = Literal["ADMIN", "ENGINEER", "REVIEWER"]


class LoginRequest(BaseModel):
    """Email and password credentials for JWT login."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class RegisterRequest(BaseModel):
    """Self-service account registration payload."""

    full_name: str = Field(..., min_length=2, max_length=200)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    accept_terms: bool = True


class GoogleAuthRequest(BaseModel):
    """Google OIDC ID token payload for login/registration/linking."""

    id_token: str = Field(..., min_length=20)
    remember_me: bool = True


class RefreshTokenRequest(BaseModel):
    """Opaque refresh token rotation payload."""

    refresh_token: str = Field(..., min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    """Optional refresh token to revoke on logout."""

    refresh_token: str | None = Field(default=None, max_length=512)


class ForgotPasswordRequest(BaseModel):
    """Password recovery request payload."""

    email: str = Field(..., min_length=3, max_length=255)


class ResetPasswordRequest(BaseModel):
    """Single-use password reset confirmation payload."""

    token: str = Field(..., min_length=16, max_length=512)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    """Single-use email verification token payload."""

    token: str = Field(..., min_length=16, max_length=512)


class ProfileUpdateRequest(BaseModel):
    """Self-service profile update payload (email changes require separate verification)."""

    full_name: str = Field(..., min_length=2, max_length=200)


class ChangePasswordRequest(BaseModel):
    """Self-service password change or password creation payload."""

    current_password: str | None = Field(default=None, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)


class UserResponse(BaseModel):
    """Public-safe user representation (never includes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str | None = None
    role: UserRole
    is_active: bool
    has_password: bool = True
    auth_provider: str = "local"
    email_verified: bool = False
    is_guest: bool = False
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    """Bearer JWT access token + optional persistent refresh token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str | None = None
    refresh_expires_in: int | None = None
    remember_me: bool = False
    user: UserResponse


class SessionItemResponse(BaseModel):
    """Sanitized active session metadata (never exposes token hashes)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    remember_me: bool
    user_agent: str | None = None
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None = None


class SessionListResponse(BaseModel):
    """List of active refresh sessions for the current user."""

    items: list[SessionItemResponse]
    total_records: int


class ActionStatusResponse(BaseModel):
    """Generic safe status response for email/password/session actions."""

    status: str
    message: str
    email_delivery_configured: bool | None = None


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
