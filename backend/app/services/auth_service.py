"""Authentication and administrator-controlled user provisioning service."""

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import logging
import secrets
import smtplib
import uuid
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import (
    PasswordPolicyError,
    generate_opaque_token,
    hash_opaque_token,
    hash_password,
    verify_password,
)
from app.models.auth_session import (
    AuthActionTokenRecord,
    ExternalIdentityRecord,
    RefreshSessionRecord,
)
from app.models.user import USER_ROLES, UserRecord
from app.schemas.user import (
    RegisterRequest,
    UserCreateRequest,
    UserListResponse,
    UserResponse,
    UserUpdateRequest,
)

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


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


def _send_auth_email_if_configured(
    settings: Settings,
    *,
    to_email: str,
    subject: str,
    body_text: str,
) -> bool:
    """Send an authentication email via SMTP when configured; never log tokens."""
    if not settings.smtp_configured:
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email.strip()
    msg["To"] = to_email
    msg.set_content(body_text)

    try:
        with smtplib.SMTP(settings.smtp_host.strip(), settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_username.strip() and settings.smtp_password:
                server.login(settings.smtp_username.strip(), settings.smtp_password)
            server.send_message(msg)
        return True
    except Exception:
        logger.warning("Failed to deliver authentication email via SMTP.")
        return False


def register_user(
    db: Session,
    payload: RegisterRequest,
    settings: Settings,
) -> tuple[UserRecord, str | None, bool]:
    """Register a new ENGINEER user with Argon2id hashing and optional email verification token."""
    full_name = (payload.full_name or "").strip()
    if len(full_name) < 2:
        raise UserValidationError("Please enter your full name.")
    if not payload.accept_terms:
        raise UserValidationError("You must accept the terms and privacy policy to create an account.")
    if payload.password != payload.confirm_password:
        raise UserValidationError("The passwords do not match.")

    try:
        norm_email = normalize_email(payload.email)
    except UserValidationError as exc:
        raise UserValidationError("Please enter a valid email address.") from exc

    existing = db.execute(
        select(UserRecord).where(UserRecord.email == norm_email)
    ).scalar_one_or_none()
    if existing is not None:
        raise UserConflictError("This email address is already registered.")

    try:
        pw_hash = hash_password(payload.password)
    except PasswordPolicyError as exc:
        raise UserValidationError(str(exc)) from exc

    user = UserRecord(
        email=norm_email,
        hashed_password=pw_hash,
        full_name=full_name,
        role="ENGINEER",
        is_active=True,
        has_password=True,
        auth_provider="local",
        email_verified=not settings.email_verification_required,
        is_guest=False,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise UserConflictError("This email address is already registered.") from exc
    db.refresh(user)

    raw_verify_token: str | None = None
    email_sent = False
    if settings.email_verification_required:
        raw_verify_token = create_action_token(
            db,
            user_id=user.id,
            token_type="email_verification",
            ttl=timedelta(hours=settings.email_verification_expire_hours),
        )
        verify_url = f"{settings.frontend_base_url.rstrip('/')}/verify-email?token={raw_verify_token}"
        email_sent = _send_auth_email_if_configured(
            settings,
            to_email=user.email,
            subject="Verify your DPR Intelligence email address",
            body_text=(
                f"Hello {user.full_name or 'Engineer'},\n\n"
                f"Verify your DPR Intelligence account by opening:\n{verify_url}\n\n"
                f"This link expires in {settings.email_verification_expire_hours} hours."
            ),
        )
    return user, raw_verify_token, email_sent


def create_refresh_session(
    db: Session,
    user: UserRecord,
    *,
    remember_me: bool,
    user_agent: str | None,
    settings: Settings,
    family_id: str | None = None,
) -> tuple[RefreshSessionRecord, str, int]:
    """Create a persistent hashed refresh session and return (record, raw_token, ttl_seconds)."""
    raw_token = generate_opaque_token()
    ttl_days = settings.remember_me_expire_days if remember_me else settings.refresh_token_expire_days
    ttl_seconds = ttl_days * 86400
    now = _utc_now()
    session_rec = RefreshSessionRecord(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=hash_opaque_token(raw_token),
        token_family_id=family_id or str(uuid.uuid4()),
        remember_me=remember_me,
        user_agent=(user_agent or "")[:255] or None,
        created_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
        last_used_at=now,
    )
    db.add(session_rec)
    db.commit()
    db.refresh(session_rec)
    return session_rec, raw_token, ttl_seconds


def rotate_refresh_session(
    db: Session,
    raw_refresh_token: str,
    *,
    user_agent: str | None,
    settings: Settings,
) -> tuple[UserRecord, RefreshSessionRecord, str, int]:
    """Validate and rotate an opaque refresh token; detect reuse and revoke token family."""
    token_hash = hash_opaque_token(raw_refresh_token)
    existing = db.execute(
        select(RefreshSessionRecord).where(RefreshSessionRecord.token_hash == token_hash)
    ).scalar_one_or_none()
    if existing is None:
        raise AuthenticationError("Invalid or expired session.")

    now = _utc_now()
    if existing.revoked_at is not None or existing.replaced_by_session_id is not None:
        # Refresh-token reuse detected: revoke the entire token family immediately.
        family_rows = (
            db.execute(
                select(RefreshSessionRecord).where(
                    RefreshSessionRecord.token_family_id == existing.token_family_id,
                    RefreshSessionRecord.revoked_at.is_(None),
                )
            )
            .scalars()
            .all()
        )
        for row in family_rows:
            row.revoked_at = now
        db.commit()
        raise AuthenticationError("Session was revoked due to token reuse. Please sign in again.")

    if _ensure_utc(existing.expires_at) <= now:
        existing.revoked_at = now
        db.commit()
        raise AuthenticationError("Session has expired. Please sign in again.")

    user = db.get(UserRecord, existing.user_id)
    if user is None or not user.is_active:
        existing.revoked_at = now
        db.commit()
        raise AuthenticationError("Authenticated user account is inactive or missing.")

    new_id = str(uuid.uuid4())
    raw_new_token = generate_opaque_token()
    ttl_days = settings.remember_me_expire_days if existing.remember_me else settings.refresh_token_expire_days
    ttl_seconds = ttl_days * 86400
    new_rec = RefreshSessionRecord(
        id=new_id,
        user_id=user.id,
        token_hash=hash_opaque_token(raw_new_token),
        token_family_id=existing.token_family_id,
        remember_me=existing.remember_me,
        user_agent=(user_agent or existing.user_agent or "")[:255] or None,
        created_at=now,
        expires_at=now + timedelta(seconds=ttl_seconds),
        last_used_at=now,
    )
    existing.revoked_at = now
    existing.replaced_by_session_id = new_id
    existing.last_used_at = now
    db.add(new_rec)
    db.commit()
    db.refresh(new_rec)
    return user, new_rec, raw_new_token, ttl_seconds


def revoke_refresh_session(db: Session, raw_refresh_token: str) -> None:
    """Revoke a single refresh session by its raw opaque token."""
    token_hash = hash_opaque_token(raw_refresh_token)
    rec = db.execute(
        select(RefreshSessionRecord).where(RefreshSessionRecord.token_hash == token_hash)
    ).scalar_one_or_none()
    if rec is not None and rec.revoked_at is None:
        rec.revoked_at = _utc_now()
        db.commit()


def revoke_all_user_sessions(
    db: Session,
    user_id: str,
    *,
    exclude_session_id: str | None = None,
) -> int:
    """Revoke all active refresh sessions for a user."""
    now = _utc_now()
    rows = (
        db.execute(
            select(RefreshSessionRecord).where(
                RefreshSessionRecord.user_id == user_id,
                RefreshSessionRecord.revoked_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    count = 0
    for row in rows:
        if exclude_session_id and row.id == exclude_session_id:
            continue
        row.revoked_at = now
        count += 1
    db.commit()
    return count


def list_user_sessions(db: Session, user_id: str) -> list[RefreshSessionRecord]:
    """List non-revoked, unexpired refresh sessions for a user."""
    now = _utc_now()
    rows = (
        db.execute(
            select(RefreshSessionRecord)
            .where(
                RefreshSessionRecord.user_id == user_id,
                RefreshSessionRecord.revoked_at.is_(None),
            )
            .order_by(RefreshSessionRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [r for r in rows if _ensure_utc(r.expires_at) > now]


def revoke_session_by_id(db: Session, user_id: str, session_id: str) -> bool:
    """Revoke a specific session belonging to user_id."""
    rec = db.get(RefreshSessionRecord, session_id)
    if rec is None or rec.user_id != user_id:
        return False
    if rec.revoked_at is None:
        rec.revoked_at = _utc_now()
        db.commit()
    return True


def authenticate_or_register_google(
    db: Session,
    claims: dict,
) -> UserRecord:
    """Authenticate or register a user from verified Google OIDC claims with safe linking."""
    sub = str(claims.get("sub") or "").strip()
    raw_email = str(claims.get("email") or "").strip()
    if not sub or not raw_email:
        raise AuthenticationError("Google credential is missing required identity claims.")

    norm_email = normalize_email(raw_email)
    ext = db.execute(
        select(ExternalIdentityRecord).where(
            ExternalIdentityRecord.provider == "google",
            ExternalIdentityRecord.provider_subject == sub,
        )
    ).scalar_one_or_none()

    now = _utc_now()
    if ext is not None:
        user = db.get(UserRecord, ext.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("User account is inactive or unavailable.")
        user.last_login_at = now
        if claims.get("email_verified") is True and not user.email_verified:
            user.email_verified = True
        db.commit()
        db.refresh(user)
        return user

    # Safe linking: only link to an existing account when Google verified the email claim.
    existing_user = db.execute(
        select(UserRecord).where(UserRecord.email == norm_email)
    ).scalar_one_or_none()

    if existing_user is not None:
        if not existing_user.is_active:
            raise AuthenticationError("User account is inactive.")
        if claims.get("email_verified") is not True:
            raise AuthenticationError("Google email must be verified to link an existing account.")
        ext_link = ExternalIdentityRecord(
            user_id=existing_user.id,
            provider="google",
            provider_subject=sub,
            email=norm_email,
        )
        existing_user.email_verified = True
        existing_user.last_login_at = now
        db.add(ext_link)
        db.commit()
        db.refresh(existing_user)
        return existing_user

    display_name = str(claims.get("name") or "").strip() or norm_email.split("@", 1)[0]
    new_user = UserRecord(
        email=norm_email,
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        full_name=display_name[:200],
        role="ENGINEER",
        is_active=True,
        has_password=False,
        auth_provider="google",
        email_verified=True,
        is_guest=False,
        last_login_at=now,
    )
    db.add(new_user)
    db.flush()
    db.add(
        ExternalIdentityRecord(
            user_id=new_user.id,
            provider="google",
            provider_subject=sub,
            email=norm_email,
        )
    )
    db.commit()
    db.refresh(new_user)
    return new_user


def link_google_identity(db: Session, user: UserRecord, claims: dict) -> ExternalIdentityRecord:
    """Link a verified Google identity to an already-authenticated user account."""
    if user.is_guest:
        raise UserValidationError("Guest workspaces cannot link external accounts.")
    sub = str(claims.get("sub") or "").strip()
    raw_email = str(claims.get("email") or "").strip()
    norm_email = normalize_email(raw_email) if raw_email else None

    existing_sub = db.execute(
        select(ExternalIdentityRecord).where(
            ExternalIdentityRecord.provider == "google",
            ExternalIdentityRecord.provider_subject == sub,
        )
    ).scalar_one_or_none()
    if existing_sub is not None:
        if existing_sub.user_id == user.id:
            return existing_sub
        raise UserConflictError("This Google account is already linked to another user.")

    rec = ExternalIdentityRecord(
        user_id=user.id,
        provider="google",
        provider_subject=sub,
        email=norm_email,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def unlink_google_identity(db: Session, user: UserRecord) -> bool:
    """Unlink Google identity if the user has a password login method remaining."""
    if not user.has_password:
        raise UserValidationError(
            "Set an account password before unlinking Google so you do not lose access."
        )
    ext = db.execute(
        select(ExternalIdentityRecord).where(
            ExternalIdentityRecord.user_id == user.id,
            ExternalIdentityRecord.provider == "google",
        )
    ).scalar_one_or_none()
    if ext is None:
        return False
    db.delete(ext)
    db.commit()
    return True


def create_action_token(
    db: Session,
    *,
    user_id: str,
    token_type: str,
    ttl: timedelta,
) -> str:
    """Create a hashed single-use action token and return the raw token."""
    raw = generate_opaque_token()
    now = _utc_now()
    rec = AuthActionTokenRecord(
        id=str(uuid.uuid4()),
        user_id=user_id,
        token_type=token_type,
        token_hash=hash_opaque_token(raw),
        expires_at=now + ttl,
        created_at=now,
    )
    db.add(rec)
    db.commit()
    return raw


def request_password_reset(
    db: Session,
    email: str,
    settings: Settings,
) -> tuple[str | None, bool]:
    """Generate a single-use password reset token if account exists; never reveal existence."""
    try:
        norm_email = normalize_email(email)
    except UserValidationError:
        return None, False

    user = db.execute(
        select(UserRecord).where(UserRecord.email == norm_email)
    ).scalar_one_or_none()
    if user is None or not user.is_active or user.is_guest:
        return None, False

    raw = create_action_token(
        db,
        user_id=user.id,
        token_type="password_reset",
        ttl=timedelta(minutes=settings.password_reset_expire_minutes),
    )
    reset_url = f"{settings.frontend_base_url.rstrip('/')}/reset-password?token={raw}"
    sent = _send_auth_email_if_configured(
        settings,
        to_email=user.email,
        subject="Reset your DPR Intelligence password",
        body_text=(
            f"Hello {user.full_name or 'Engineer'},\n\n"
            f"Use the following link to reset your password:\n{reset_url}\n\n"
            f"This link expires in {settings.password_reset_expire_minutes} minutes."
        ),
    )
    return raw, sent


def confirm_password_reset(
    db: Session,
    *,
    token: str,
    new_password: str,
    confirm_password: str,
) -> None:
    """Validate single-use reset token, update password, and revoke all active sessions."""
    if new_password != confirm_password:
        raise UserValidationError("The passwords do not match.")
    try:
        pw_hash = hash_password(new_password)
    except PasswordPolicyError as exc:
        raise UserValidationError(str(exc)) from exc

    token_hash = hash_opaque_token(token)
    rec = db.execute(
        select(AuthActionTokenRecord).where(
            AuthActionTokenRecord.token_hash == token_hash,
            AuthActionTokenRecord.token_type == "password_reset",
        )
    ).scalar_one_or_none()
    now = _utc_now()
    if rec is None or rec.used_at is not None or _ensure_utc(rec.expires_at) <= now:
        raise AuthenticationError("Invalid or expired password reset token.")

    user = db.get(UserRecord, rec.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account is unavailable.")

    user.hashed_password = pw_hash
    user.has_password = True
    rec.used_at = now
    db.commit()
    revoke_all_user_sessions(db, user.id)


def verify_email_by_token(db: Session, token: str) -> UserRecord:
    """Validate single-use email verification token and mark user.email_verified = True."""
    token_hash = hash_opaque_token(token)
    rec = db.execute(
        select(AuthActionTokenRecord).where(
            AuthActionTokenRecord.token_hash == token_hash,
            AuthActionTokenRecord.token_type == "email_verification",
        )
    ).scalar_one_or_none()
    now = _utc_now()
    if rec is None or rec.used_at is not None or _ensure_utc(rec.expires_at) <= now:
        raise AuthenticationError("Invalid or expired email verification token.")

    user = db.get(UserRecord, rec.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account is unavailable.")

    user.email_verified = True
    rec.used_at = now
    db.commit()
    db.refresh(user)
    return user


def resend_verification_email(
    db: Session,
    user: UserRecord,
    settings: Settings,
) -> tuple[str | None, bool]:
    """Generate and optionally send a fresh email verification token for an unverified user."""
    if user.email_verified or user.is_guest:
        return None, False
    raw = create_action_token(
        db,
        user_id=user.id,
        token_type="email_verification",
        ttl=timedelta(hours=settings.email_verification_expire_hours),
    )
    verify_url = f"{settings.frontend_base_url.rstrip('/')}/verify-email?token={raw}"
    sent = _send_auth_email_if_configured(
        settings,
        to_email=user.email,
        subject="Verify your DPR Intelligence email address",
        body_text=(
            f"Hello {user.full_name or 'Engineer'},\n\n"
            f"Verify your DPR Intelligence account by opening:\n{verify_url}\n\n"
            f"This link expires in {settings.email_verification_expire_hours} hours."
        ),
    )
    return raw, sent


def update_user_profile(db: Session, user: UserRecord, full_name: str) -> UserRecord:
    """Update the authenticated user's display name."""
    cleaned = (full_name or "").strip()
    if len(cleaned) < 2:
        raise UserValidationError("Please enter your full name.")
    user.full_name = cleaned[:200]
    db.commit()
    db.refresh(user)
    return user


def change_user_password(
    db: Session,
    user: UserRecord,
    *,
    current_password: str | None,
    new_password: str,
    confirm_password: str,
) -> None:
    """Change password (verifying current password if user.has_password is True) and revoke sessions."""
    if user.is_guest:
        raise UserValidationError("Guest workspaces cannot set a permanent password.")
    if user.has_password:
        if not current_password or not verify_password(current_password, user.hashed_password):
            raise AuthenticationError("Current password is incorrect.")
    if new_password != confirm_password:
        raise UserValidationError("The passwords do not match.")
    try:
        pw_hash = hash_password(new_password)
    except PasswordPolicyError as exc:
        raise UserValidationError(str(exc)) from exc

    user.hashed_password = pw_hash
    user.has_password = True
    db.commit()
    revoke_all_user_sessions(db, user.id)
