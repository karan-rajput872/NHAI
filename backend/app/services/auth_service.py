"""Authentication and administrator-controlled user provisioning service."""

from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.models.user import USER_ROLES, UserRecord
from app.schemas.user import UserCreateRequest, UserListResponse, UserResponse, UserUpdateRequest


class AuthenticationError(Exception):
    """Raised on invalid credentials or inactive user login attempt."""


class UserConflictError(Exception):
    """Raised when an account with the normalized email already exists."""


class UserNotFoundError(Exception):
    """Raised when a requested user ID does not exist."""


class UserValidationError(ValueError):
    """Raised when user email or role input is invalid."""


def normalize_email(raw_email: str) -> str:
    """Normalize email addresses consistently before storage and lookup."""
    cleaned = (raw_email or "").strip().lower()
    if not cleaned or "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
        raise UserValidationError("A valid email address is required.")
    return cleaned


def authenticate_user(db: Session, email: str, password: str) -> UserRecord:
    """Verify email and password without leaking whether the email exists."""
    try:
        norm_email = normalize_email(email)
    except UserValidationError as exc:
        raise AuthenticationError("Invalid email or password.") from exc

    user = db.execute(
        select(UserRecord).where(UserRecord.email == norm_email)
    ).scalar_one_or_none()

    if user is None or not verify_password(password, user.hashed_password):
        raise AuthenticationError("Invalid email or password.")

    if not user.is_active:
        raise AuthenticationError("User account is inactive.")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return user


def create_user(db: Session, payload: UserCreateRequest) -> UserResponse:
    """Create a new user account with Argon2id password hashing."""
    norm_email = normalize_email(payload.email)
    if payload.role not in USER_ROLES:
        raise UserValidationError(f"Unsupported role '{payload.role}'.")

    existing = db.execute(
        select(UserRecord).where(UserRecord.email == norm_email)
    ).scalar_one_or_none()
    if existing is not None:
        raise UserConflictError(f"A user with email '{norm_email}' already exists.")

    record = UserRecord(
        email=norm_email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip() if payload.full_name else None,
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError(f"A user with email '{norm_email}' already exists.") from exc
    db.refresh(record)
    return UserResponse.model_validate(record)


def list_users(db: Session) -> UserListResponse:
    """Return all users ordered by creation timestamp."""
    rows = (
        db.execute(select(UserRecord).order_by(UserRecord.created_at.asc()))
        .scalars()
        .all()
    )
    return UserListResponse(
        items=[UserResponse.model_validate(r) for r in rows],
        total_records=len(rows),
    )


def get_user(db: Session, user_id: str) -> UserResponse:
    """Return a single user by ID."""
    user = db.get(UserRecord, user_id)
    if user is None:
        raise UserNotFoundError(f"User '{user_id}' was not found.")
    return UserResponse.model_validate(user)


def update_user(db: Session, user_id: str, payload: UserUpdateRequest) -> UserResponse:
    """Update user role, activation status, or display name (administrator-only)."""
    user = db.get(UserRecord, user_id)
    if user is None:
        raise UserNotFoundError(f"User '{user_id}' was not found.")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip() or None
    if payload.role is not None:
        if payload.role not in USER_ROLES:
            raise UserValidationError(f"Unsupported role '{payload.role}'.")
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


def count_admins(db: Session) -> int:
    """Count existing ADMIN accounts."""
    return int(
        db.execute(
            select(func.count()).select_from(UserRecord).where(UserRecord.role == "ADMIN")
        ).scalar_one()
    )
