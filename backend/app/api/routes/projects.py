"""Project CRUD, document association, and project-scoped validation routes."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import asc, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.database import get_db
from app.models.document import DocumentRecord
from app.schemas.project import (
    ProjectCreate,
    ProjectDeleteResponse,
    ProjectDocumentAssociationResponse,
    ProjectDocumentsListResponse,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdate,
    ProjectValidationRequest,
)
from app.schemas.validation import ValidationRunRequest, ValidationRunResponse
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
    validate_uuid,
)
from app.services.project_service import (
    ProjectAssociationError,
    ProjectConflictError,
    ProjectNotFoundError,
    associate_document_with_project,
    create_project,
    delete_project,
    get_project_detail,
    list_project_documents,
    list_projects,
    remove_document_from_project,
    update_project,
)
from app.validation.validation_service import run_document_validation

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Create a new engineering project."""
    try:
        return create_project(db=db, payload=payload)
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get("", response_model=ProjectListResponse)
def list_projects_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=200),
    db: Session = Depends(get_db),
) -> ProjectListResponse:
    """List projects with pagination and optional search."""
    return list_projects(db=db, page=page, page_size=page_size, search=search)


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project_endpoint(
    project_id: str,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Retrieve project details and document count."""
    try:
        return get_project_detail(db=db, project_id=project_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project_endpoint(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Update project metadata."""
    try:
        return update_project(db=db, project_id=project_id, payload=payload)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.delete("/{project_id}", response_model=ProjectDeleteResponse)
def delete_project_endpoint(
    project_id: str,
    db: Session = Depends(get_db),
) -> ProjectDeleteResponse:
    """Delete a project safely while preserving and unassigning its documents."""
    try:
        return delete_project(db=db, project_id=project_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get("/{project_id}/documents", response_model=ProjectDocumentsListResponse)
def list_project_documents_endpoint(
    project_id: str,
    db: Session = Depends(get_db),
) -> ProjectDocumentsListResponse:
    """List documents associated with a project."""
    try:
        return list_project_documents(db=db, project_id=project_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/{project_id}/documents/{document_id}",
    response_model=ProjectDocumentAssociationResponse,
)
def associate_project_document_endpoint(
    project_id: str,
    document_id: str,
    db: Session = Depends(get_db),
) -> ProjectDocumentAssociationResponse:
    """Associate an existing document with a project."""
    try:
        return associate_document_with_project(
            db=db,
            project_id=project_id,
            document_id=document_id,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (ProjectNotFoundError, DocumentNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.delete(
    "/{project_id}/documents/{document_id}",
    response_model=ProjectDocumentAssociationResponse,
)
def remove_project_document_endpoint(
    project_id: str,
    document_id: str,
    db: Session = Depends(get_db),
) -> ProjectDocumentAssociationResponse:
    """Remove a document association from a project without deleting the document."""
    try:
        return remove_document_from_project(
            db=db,
            project_id=project_id,
            document_id=document_id,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (ProjectNotFoundError, DocumentNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.post("/{project_id}/validate", response_model=ValidationRunResponse)
async def validate_project_documents_endpoint(
    project_id: str,
    request: ProjectValidationRequest | None = Body(default=None),
    db: Session = Depends(get_db),
) -> ValidationRunResponse:
    """Run Stage 4 cross-document validation across all (or selected) documents in a project."""
    try:
        norm_proj_id = validate_uuid(project_id)
        get_project_detail(db=db, project_id=norm_proj_id)
        project_docs = (
            db.execute(
                select(DocumentRecord)
                .where(DocumentRecord.project_id == norm_proj_id)
                .order_by(asc(DocumentRecord.uploaded_at), asc(DocumentRecord.id))
            )
            .scalars()
            .all()
        )
        if not project_docs:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Project has no associated documents to validate.",
            )

        req = request or ProjectValidationRequest()
        primary_id = req.primary_document_id or project_docs[0].id
        val_req = ValidationRunRequest(
            project_id=norm_proj_id,
            related_document_ids=req.related_document_ids,
            explicit_requirements=req.explicit_requirements,
        )
        return await run_in_threadpool(
            run_document_validation,
            db,
            primary_id,
            val_req,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (ProjectNotFoundError, DocumentNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
