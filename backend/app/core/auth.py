"""FastAPI authentication and role-based authorization dependencies."""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import TokenValidationError, decode_access_token
from app.models.user import UserRecord

_bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserRecord:
    """Decode Bearer JWT and load the corresponding active user from the database."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Authentication credentials were not provided.")

    try:
        payload = decode_access_token(credentials.credentials, settings=settings)
    except TokenValidationError as exc:
        raise _unauthorized(str(exc)) from exc

    user = db.get(UserRecord, payload["sub"])
    if user is None:
        raise _unauthorized("Authenticated user account was not found.")
    if not user.is_active:
        raise _unauthorized("Authenticated user account is inactive.")
    return user


def get_current_active_user(
    current_user: UserRecord = Depends(get_current_user),
) -> UserRecord:
    """Explicit alias ensuring active authenticated user."""
    if not current_user.is_active:
        raise _unauthorized("Authenticated user account is inactive.")
    return current_user


def require_roles(*allowed_roles: str):
    """Return a FastAPI dependency enforcing that the user holds one of the allowed roles."""

    def _dependency(
        current_user: UserRecord = Depends(get_current_active_user),
    ) -> UserRecord:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return _dependency


require_admin = require_roles("ADMIN")
require_engineer_or_admin = require_roles("ADMIN", "ENGINEER")
