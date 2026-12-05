"""Authentication endpoints: JWT login, isolated guest workspace, and current-user inspection."""

import secrets
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_active_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import auth_rate_limiter, resolve_client_ip
from app.core.security import create_access_token, hash_password
from app.models.user import UserRecord
from app.schemas.user import LoginRequest, TokenResponse, UserResponse
from app.services.auth_service import AuthenticationError, authenticate_user

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Authenticate with email and password and issue a signed JWT access token."""
    client_ip = resolve_client_ip(request, settings)
    allowed, retry_after = auth_rate_limiter.check(
        f"login:{client_ip}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )
    try:
        user = authenticate_user(db=db, email=payload.email, password=payload.password)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    token, expires_in = create_access_token(user.id, settings=settings)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


@router.post("/guest", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def create_guest_session(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Provision an isolated guest ENGINEER workspace with a cryptographically unique identity."""
    client_ip = resolve_client_ip(request, settings)
    allowed, retry_after = auth_rate_limiter.check(
        f"guest:{client_ip}",
        limit=settings.rate_limit_auth_per_minute,
        window_seconds=60,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many guest session requests. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )

    guest_id = str(uuid.uuid4())
    guest_user = UserRecord(
        id=guest_id,
        email=f"guest-{guest_id}@guest.dpr.local",
        hashed_password=hash_password(secrets.token_urlsafe(32)),
        full_name="Guest Workspace",
        role="ENGINEER",
        is_active=True,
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


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_me(
    current_user: UserRecord = Depends(get_current_active_user),
) -> UserResponse:
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)
