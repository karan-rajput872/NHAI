"""REST endpoints for the versioned standards register and gated source verification."""

import hmac
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_active_user, require_admin, require_engineer_or_admin
from app.core.authorization import require_document_access
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import UserRecord
from app.schemas.standards import (
    SourceVerificationStatus,
    StandardSourceCreate,
    StandardSourceDeprecateRequest,
    StandardSourceListResponse,
    StandardSourceResponse,
    StandardSourceUpdate,
    StandardSourceVerifyRequest,
)
from app.services.document_service import DatabaseOperationError, InvalidIdentifierError, validate_uuid
from app.services.standards_service import (
    StandardSourceConflictError,
    StandardSourceNotFoundError,
    StandardVerificationError,
    deprecate_standard_source,
    get_standard_source,
    list_standard_sources,
    register_standard_source,
    update_standard_source,
    verify_standard_source,
)

from app.validation.domain_readiness import compute_domain_readiness

router = APIRouter(prefix="/standards", tags=["standards"])


def _require_admin_verification_gate(
    x_standards_admin_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    """Block public unauthenticated source verification unless explicitly enabled & authorized."""
    if not settings.standards_admin_verification_enabled or not settings.standards_admin_token.strip():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrative source verification is disabled on this API instance.",
        )
    if not x_standards_admin_token or not hmac.compare_digest(
        x_standards_admin_token.strip(),
        settings.standards_admin_token.strip(),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing administrative verification token.",
        )


@router.post("", response_model=StandardSourceResponse, status_code=status.HTTP_201_CREATED)
def create_standard_endpoint(
    payload: StandardSourceCreate,
    _user: UserRecord = Depends(require_engineer_or_admin),
    db: Session = Depends(get_db),
) -> StandardSourceResponse:
    """Register a standard source in SOURCE_UNVERIFIED state."""
    try:
        return register_standard_source(db=db, payload=payload)
    except StandardSourceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.get("", response_model=StandardSourceListResponse)
def list_standards_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    authority: str | None = Query(None, max_length=64),
    document_code: str | None = Query(None, max_length=128),
    edition: str | None = Query(None, max_length=64),
    verification_status: SourceVerificationStatus | None = Query(None),
    publication_year: int | None = Query(None, ge=1900, le=2100),
    _user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> StandardSourceListResponse:
    """List registered engineering standard sources with filtering and pagination."""
    return list_standard_sources(
        db=db,
        page=page,
        page_size=page_size,
        authority=authority,
        document_code=document_code,
        edition=edition,
        verification_status=verification_status,
        publication_year=publication_year,
    )


@router.get("/readiness")
def get_compliance_domain_readiness(
    document_id: str | None = Query(default=None),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Return structured compliance readiness across the 6 engineering domains."""
    norm_doc_id = None
    if document_id is not None:
        doc = require_document_access(db, current_user, document_id, write=False)
        norm_doc_id = doc.id
    return {
        "document_id": norm_doc_id,
        "domains": compute_domain_readiness(db=db, document_id=norm_doc_id),
    }


@router.get("/{source_id}", response_model=StandardSourceResponse)
def get_standard_endpoint(
    source_id: str,
    _user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> StandardSourceResponse:
    """Retrieve a single standard source record."""
    try:
        return get_standard_source(db=db, source_id=source_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StandardSourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{source_id}", response_model=StandardSourceResponse)
def update_standard_endpoint(
    source_id: str,
    payload: StandardSourceUpdate,
    _user: UserRecord = Depends(require_engineer_or_admin),
    db: Session = Depends(get_db),
) -> StandardSourceResponse:
    """Update a standard source; substantive edits reset VERIFIED status."""
    try:
        return update_standard_source(db=db, source_id=source_id, payload=payload)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StandardSourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StandardVerificationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/{source_id}/verify", response_model=StandardSourceResponse)
def verify_standard_endpoint(
    source_id: str,
    payload: StandardSourceVerifyRequest,
    _admin: UserRecord = Depends(require_admin),
    _gate: None = Depends(_require_admin_verification_gate),
    db: Session = Depends(get_db),
) -> StandardSourceResponse:
    """Administratively verify a standard source (disabled by default on public API)."""
    try:
        return verify_standard_source(db=db, source_id=source_id, payload=payload)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StandardSourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StandardVerificationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc


@router.post("/{source_id}/deprecate", response_model=StandardSourceResponse)
def deprecate_standard_endpoint(
    source_id: str,
    payload: StandardSourceDeprecateRequest,
    _admin: UserRecord = Depends(require_admin),
    _gate: None = Depends(_require_admin_verification_gate),
    db: Session = Depends(get_db),
) -> StandardSourceResponse:
    """Administratively deprecate a standard source while preserving historical evaluations."""
    try:
        return deprecate_standard_source(db=db, source_id=source_id, payload=payload)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except StandardSourceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StandardVerificationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
