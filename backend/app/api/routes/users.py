"""Administrator-only user management endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.database import get_db
from app.core.security import PasswordPolicyError
from app.models.user import UserRecord
from app.schemas.user import (
    UserCreateRequest,
    UserListResponse,
    UserResponse,
    UserUpdateRequest,
)
from app.services.auth_service import (
    UserConflictError,
    UserNotFoundError,
    UserValidationError,
    create_user,
    get_user,
    list_users,
    update_user,
)
from app.services.document_service import InvalidIdentifierError, validate_uuid

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_endpoint(
    payload: UserCreateRequest,
    _admin: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create a new user account (ADMIN only)."""
    try:
        return create_user(db=db, payload=payload)
    except (PasswordPolicyError, UserValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except UserConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("", response_model=UserListResponse, status_code=status.HTTP_200_OK)
def list_users_endpoint(
    _admin: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserListResponse:
    """List all user accounts (ADMIN only)."""
    return list_users(db=db)


@router.get("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_user_endpoint(
    user_id: str,
    _admin: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Inspect a user account by ID (ADMIN only)."""
    try:
        clean_id = validate_uuid(user_id)
        return get_user(db=db, user_id=clean_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{user_id}", response_model=UserResponse, status_code=status.HTTP_200_OK)
def update_user_endpoint(
    user_id: str,
    payload: UserUpdateRequest,
    _admin: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update a user's role, status, or display name (ADMIN only)."""
    try:
        clean_id = validate_uuid(user_id)
        return update_user(db=db, user_id=clean_id, payload=payload)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except UserValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except UserNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
