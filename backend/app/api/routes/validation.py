"""Stage 4 cross-document consistency and engineering validation API routes."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.schemas.validation import (
    ValidationCategory,
    ValidationListResponse,
    ValidationResultResponse,
    ValidationRunRequest,
    ValidationRunResponse,
    ValidationStatus,
    ValidationSummaryResponse,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
)
from app.services.project_service import ProjectAssociationError, ProjectNotFoundError
from app.validation.validation_service import (
    get_validation_result,
    get_validation_summary,
    list_validation_results,
    run_document_validation,
)

router = APIRouter(prefix="/documents", tags=["validation"])


@router.post(
    "/{document_id}/validate",
    response_model=ValidationRunResponse,
    status_code=status.HTTP_200_OK,
)
async def validate_document(
    document_id: str,
    request: ValidationRunRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> ValidationRunResponse:
    """Execute Stage 4 validation rules over extracted entities of a document."""
    try:
        return await run_in_threadpool(
            run_document_validation,
            db,
            document_id,
            request,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (DocumentNotFoundError, ProjectNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get(
    "/{document_id}/validations",
    response_model=ValidationListResponse,
)
def get_document_validations(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    validation_category: ValidationCategory | None = Query(None),
    validation_status: ValidationStatus | None = Query(None),
    rule_id: str | None = Query(None, max_length=64),
    db: Session = Depends(get_db),
) -> ValidationListResponse:
    """List validation results for a document with filtering and pagination."""
    try:
        return list_validation_results(
            db=db,
            document_id=document_id,
            page=page,
            page_size=page_size,
            validation_category=validation_category,
            validation_status=validation_status,
            rule_id=rule_id,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (DocumentNotFoundError, ProjectNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/{document_id}/validations/summary",
    response_model=ValidationSummaryResponse,
)
def get_document_validation_summary(
    document_id: str,
    db: Session = Depends(get_db),
) -> ValidationSummaryResponse:
    """Return aggregated validation status and category counts for a document."""
    try:
        return get_validation_summary(db=db, document_id=document_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (DocumentNotFoundError, ProjectNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/{document_id}/validations/{validation_id}",
    response_model=ValidationResultResponse,
)
def get_document_validation_detail(
    document_id: str,
    validation_id: str,
    db: Session = Depends(get_db),
) -> ValidationResultResponse:
    """Return a single validation result with full provenance."""
    try:
        return get_validation_result(
            db=db,
            document_id=document_id,
            validation_id=validation_id,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except (DocumentNotFoundError, ProjectNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
