"""Authentication, registration, Google OIDC, persistent sessions, recovery, and profile routes."""

import secrets
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_active_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter, resolve_client_ip
from app.core.security import (
    TokenValidationError,
    create_access_token,
    hash_password,
    verify_google_id_token,
)
from app.models.user import UserRecord
from app.schemas.user import (
    ActionStatusResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    GoogleAuthRequest,
    LoginRequest,
    LogoutRequest,
    ProfileUpdateRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionItemResponse,
    SessionListResponse,
    TokenResponse,
    UserResponse,
    VerifyEmailRequest,
)
from app.services.auth_service import (
    AuthenticationError,
    UserConflictError,
    UserValidationError,
    authenticate_or_register_google,
    authenticate_user,
    change_user_password,
    confirm_password_reset,
    create_refresh_session,
    link_google_identity,
    list_user_sessions,
    register_user,
    request_password_reset,
    resend_verification_email,
    revoke_all_user_sessions,
    revoke_refresh_session,
    revoke_session_by_id,
    rotate_refresh_session,
    unlink_google_identity,
    update_user_profile,
    verify_email_by_token,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _check_rate_limit(request: Request, settings: Settings, bucket: str) -> None:
    client_ip = resolve_client_ip(request, settings)
    allowed, retry_after = auth_rate_limiter.check(
        f"{bucket}:{client_ip}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )


def _issue_session_tokens(
    db: Session,
    user: UserRecord,
    *,
    remember_me: bool,
    request: Request,
    settings: Settings,
) -> TokenResponse:
    access_token, expires_in = create_access_token(user.id, settings=settings)
    user_agent = request.headers.get("user-agent")
    _sess, refresh_token, refresh_expires_in = create_refresh_session(
        db,
        user,
        remember_me=remember_me,
        user_agent=user_agent,
        settings=settings,
    )
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        refresh_token=refresh_token,
        refresh_expires_in=refresh_expires_in,
        remember_me=remember_me,
        user=UserResponse.model_validate(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Create a registered ENGINEER account with Argon2id password hashing."""
    _check_rate_limit(request, settings, "register")
    try:
        user, _raw_verify_token, _email_sent = register_user(db, payload, settings)
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UserConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return _issue_session_tokens(
        db,
        user,
        remember_me=False,
        request=request,
        settings=settings,
    )


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate with email and password and issue JWT + persistent refresh token."""
    _check_rate_limit(request, settings, "login")
    try:
        user = authenticate_user(db=db, email=payload.email, password=payload.password)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if settings.email_verification_required and not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before signing in.",
        )

    return _issue_session_tokens(
        db,
        user,
        remember_me=payload.remember_me,
        request=request,
        settings=settings,
    )


@router.post("/google", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def google_sign_in(
    payload: GoogleAuthRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Verify a Google OIDC ID token and authenticate or register the user."""
    _check_rate_limit(request, settings, "google")
    try:
        claims = verify_google_id_token(payload.id_token, settings=settings)
        user = authenticate_or_register_google(db, claims)
    except (TokenValidationError, AuthenticationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return _issue_session_tokens(
        db,
        user,
        remember_me=payload.remember_me,
        request=request,
        settings=settings,
    )


@router.post("/guest", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def create_guest_session(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Provision an isolated guest ENGINEER workspace with a cryptographically unique identity."""
    _check_rate_limit(request, settings, "guest")

    guest_id = str(uuid.uuid4())
    guest_user = UserRecord(
        id=guest_id,
        email=f"guest-{guest_id}@guest.dpr.local",
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        full_name="Guest Workspace",
        role="ENGINEER",
        is_active=True,
        has_password=False,
        auth_provider="guest",
        email_verified=False,
        is_guest=True,
    )
    db.add(guest_user)
    db.commit()
    db.refresh(guest_user)

    token, expires_in = create_access_token(guest_user.id, settings=settings)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserResponse.model_validate(guest_user),
    )


@router.post("/refresh", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def refresh_session(
    payload: RefreshTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Rotate a persistent refresh token and return a fresh access + refresh token pair."""
    _check_rate_limit(request, settings, "refresh")
    try:
        user, new_sess, raw_new_token, refresh_ttl = rotate_refresh_session(
            db,
            payload.refresh_token,
            user_agent=request.headers.get("user-agent"),
            settings=settings,
        )
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    access_token, expires_in = create_access_token(user.id, settings=settings)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=expires_in,
        refresh_token=raw_new_token,
        refresh_expires_in=refresh_ttl,
        remember_me=new_sess.remember_me,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def logout(
    payload: LogoutRequest | None = None,
    db: Session = Depends(get_db),
) -> ActionStatusResponse:
    """Revoke the supplied refresh session if provided."""
    if payload and payload.refresh_token:
        revoke_refresh_session(db, payload.refresh_token)
    return ActionStatusResponse(status="ok", message="Signed out successfully.")


@router.post("/logout-all", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def logout_all_sessions(
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ActionStatusResponse:
    """Revoke all active persistent sessions for the authenticated user."""
    revoked = revoke_all_user_sessions(db, current_user.id)
    return ActionStatusResponse(
        status="ok",
        message=f"Revoked {revoked} active session(s).",
    )


@router.get("/sessions", response_model=SessionListResponse, status_code=status.HTTP_200_OK)
def get_my_sessions(
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> SessionListResponse:
    """List active persistent sessions for the authenticated user."""
    rows = list_user_sessions(db, current_user.id)
    return SessionListResponse(
        items=[SessionItemResponse.model_validate(r) for r in rows],
        total_records=len(rows),
    )


@router.delete("/sessions/{session_id}", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def delete_my_session(
    session_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ActionStatusResponse:
    """Revoke a specific persistent session owned by the authenticated user."""
    if not revoke_session_by_id(db, current_user.id, session_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
    return ActionStatusResponse(status="ok", message="Session revoked.")


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_me(
    current_user: UserRecord = Depends(get_current_active_user),
) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def patch_me(
    payload: ProfileUpdateRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update the authenticated user's display name."""
    try:
        updated = update_user_profile(db, current_user, payload.full_name)
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return UserResponse.model_validate(updated)


@router.post("/change-password", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def change_password_endpoint(
    payload: ChangePasswordRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ActionStatusResponse:
    """Change or set the authenticated user's password and revoke existing refresh sessions."""
    try:
        change_user_password(
            db,
            current_user,
            current_password=payload.current_password,
            new_password=payload.new_password,
            confirm_password=payload.confirm_password,
        )
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ActionStatusResponse(
        status="ok",
        message="Password updated. Other persistent sessions have been revoked.",
    )


@router.post("/forgot-password", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def forgot_password_endpoint(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActionStatusResponse:
    """Initiate password recovery without revealing whether the email exists."""
    _check_rate_limit(request, settings, "forgot_password")
    _raw, sent = request_password_reset(db, payload.email, settings)
    return ActionStatusResponse(
        status="ok",
        message="If an account with that email exists, password recovery instructions have been processed.",
        email_delivery_configured=settings.smtp_configured and (sent or True),
    )


@router.post("/reset-password", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def reset_password_endpoint(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActionStatusResponse:
    """Complete password recovery using a single-use reset token."""
    _check_rate_limit(request, settings, "reset_password")
    try:
        confirm_password_reset(
            db,
            token=payload.token,
            new_password=payload.new_password,
            confirm_password=payload.confirm_password,
        )
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ActionStatusResponse(
        status="ok",
        message="Password has been reset. You can now sign in with your new password.",
    )


@router.post("/verify-email", response_model=UserResponse, status_code=status.HTTP_200_OK)
def verify_email_endpoint(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserResponse:
    """Verify an account's email address using a single-use verification token."""
    _check_rate_limit(request, settings, "verify_email")
    try:
        user = verify_email_by_token(db, payload.token)
    except AuthenticationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return UserResponse.model_validate(user)


@router.post("/resend-verification", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def resend_verification_endpoint(
    request: Request,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActionStatusResponse:
    """Generate a new email verification token for the current unverified user."""
    _check_rate_limit(request, settings, "resend_verification")
    _raw, sent = resend_verification_email(db, current_user, settings)
    return ActionStatusResponse(
        status="ok",
        message=(
            "Verification email dispatched."
            if sent
            else "Verification token generated; SMTP email delivery is not configured on this server."
        ),
        email_delivery_configured=settings.smtp_configured,
    )


@router.post("/google/link", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def link_google_endpoint(
    payload: GoogleAuthRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ActionStatusResponse:
    """Link a verified Google account to the currently authenticated user."""
    try:
        claims = verify_google_id_token(payload.id_token, settings=settings)
        link_google_identity(db, current_user, claims)
    except TokenValidationError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UserConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return ActionStatusResponse(status="ok", message="Google account linked successfully.")


@router.delete("/google/link", response_model=ActionStatusResponse, status_code=status.HTTP_200_OK)
def unlink_google_endpoint(
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ActionStatusResponse:
    """Unlink Google account if a password login method remains configured."""
    try:
        removed = unlink_google_identity(db, current_user)
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not removed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No Google account is linked.")
    return ActionStatusResponse(status="ok", message="Google account unlinked.")
