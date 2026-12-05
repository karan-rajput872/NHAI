"""Project CRUD, document association, and project-scoped validation routes."""

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import asc, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth import get_current_active_user, require_admin, require_engineer_or_admin
from app.core.authorization import (
    accessible_project_ids,
    require_document_access,
    require_project_access,
)
from app.core.database import get_db
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.user import UserRecord
from app.schemas.extraction import ProjectExtractedEntityItem, ProjectExtractionResponse
from app.schemas.project import (
    OwnershipTransferRequest,
    ProjectCreate,
    ProjectDeleteResponse,
    ProjectDocumentAssociationResponse,
    ProjectDocumentsListResponse,
    ProjectListResponse,
    ProjectMembershipCreate,
    ProjectMembershipListResponse,
    ProjectMembershipResponse,
    ProjectResponse,
    ProjectUpdate,
    ProjectValidationRequest,
)
from app.schemas.validation import (
    ProjectReviewRequiredResponse,
    ProjectValidationListResponse,
    ProjectValidationSummaryResponse,
    ValidationCategory,
    ValidationRunRequest,
    ValidationRunResponse,
    ValidationStatus,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
    validate_uuid,
)
from app.services.extraction_service import run_document_extraction
from app.services.project_service import (
    ProjectAssociationError,
    ProjectConflictError,
    ProjectNotFoundError,
    add_project_member,
    associate_document_with_project,
    create_project,
    delete_project,
    get_project_detail,
    list_project_documents,
    list_project_members,
    list_projects,
    remove_document_from_project,
    remove_project_member,
    transfer_project_ownership,
    update_project,
)
from app.validation.validation_service import (
    get_project_validation_summary,
    list_project_review_required_findings,
    list_project_validation_results,
    run_document_validation,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(
    payload: ProjectCreate,
    current_user: UserRecord = Depends(require_engineer_or_admin),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Create a new engineering project owned by the authenticated user."""
    try:
        return create_project(db=db, payload=payload, owner_user_id=current_user.id)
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
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectListResponse:
    """List authorized projects with pagination and optional search."""
    allowed_ids = accessible_project_ids(db, current_user)
    return list_projects(
        db=db,
        page=page,
        page_size=page_size,
        search=search,
        allowed_project_ids=allowed_ids,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Retrieve project details and document count."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return get_project_detail(db=db, project_id=proj.id)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project_endpoint(
    project_id: str,
    payload: ProjectUpdate,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Update project metadata (owner ENGINEER or ADMIN only)."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        return update_project(db=db, project_id=proj.id, payload=payload)
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.delete("/{project_id}", response_model=ProjectDeleteResponse)
def delete_project_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectDeleteResponse:
    """Delete a project safely while preserving and unassigning its documents."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        return delete_project(db=db, project_id=proj.id)
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get("/{project_id}/documents", response_model=ProjectDocumentsListResponse)
def list_project_documents_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectDocumentsListResponse:
    """List documents associated with an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return list_project_documents(db=db, project_id=proj.id)


@router.post(
    "/{project_id}/documents/{document_id}",
    response_model=ProjectDocumentAssociationResponse,
)
def associate_project_document_endpoint(
    project_id: str,
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectDocumentAssociationResponse:
    """Associate an existing authorized document with an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=True)
    doc = require_document_access(db, current_user, document_id, write=True)
    try:
        return associate_document_with_project(
            db=db,
            project_id=proj.id,
            document_id=doc.id,
        )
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
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectDocumentAssociationResponse:
    """Remove a document association from a project without deleting the document."""
    proj = require_project_access(db, current_user, project_id, write=True)
    doc = require_document_access(db, current_user, document_id, write=True)
    try:
        return remove_document_from_project(
            db=db,
            project_id=proj.id,
            document_id=doc.id,
        )
    except ProjectAssociationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get("/{project_id}/members", response_model=ProjectMembershipListResponse)
def list_project_members_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectMembershipListResponse:
    """List explicit project memberships (owner ENGINEER or ADMIN)."""
    proj = require_project_access(db, current_user, project_id, write=True)
    return list_project_members(db=db, project_id=proj.id)


@router.post("/{project_id}/members", response_model=ProjectMembershipResponse, status_code=status.HTTP_201_CREATED)
def add_project_member_endpoint(
    project_id: str,
    payload: ProjectMembershipCreate,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectMembershipResponse:
    """Grant explicit project membership to a user (owner ENGINEER or ADMIN)."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        return add_project_member(db=db, project_id=proj.id, payload=payload)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/{project_id}/members/{user_id}")
def remove_project_member_endpoint(
    project_id: str,
    user_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> dict:
    """Revoke explicit project membership (owner ENGINEER or ADMIN)."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        return remove_project_member(db=db, project_id=proj.id, user_id=user_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{project_id}/transfer-ownership", response_model=ProjectResponse)
def transfer_project_ownership_endpoint(
    project_id: str,
    payload: OwnershipTransferRequest,
    _admin: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Administratively transfer project ownership to another active user."""
    try:
        clean_proj_id = validate_uuid(project_id)
        return transfer_project_ownership(
            db=db,
            project_id=clean_proj_id,
            new_owner_user_id=payload.new_owner_user_id,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ProjectNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ProjectAssociationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/{project_id}/validate", response_model=ValidationRunResponse)
async def validate_project_documents_endpoint(
    project_id: str,
    request: ProjectValidationRequest | None = Body(default=None),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ValidationRunResponse:
    """Run Stage 4 cross-document validation across all (or selected) documents in an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        norm_proj_id = proj.id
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
        require_document_access(db, current_user, primary_id, write=False)
        for rel_id in req.related_document_ids:
            require_document_access(db, current_user, rel_id, write=False)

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


@router.get("/{project_id}/validations", response_model=ProjectValidationListResponse)
def list_project_validations_endpoint(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    validation_category: ValidationCategory | None = Query(None),
    validation_status: ValidationStatus | None = Query(None),
    rule_id: str | None = Query(None, max_length=64),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectValidationListResponse:
    """List all validation results scoped to an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return list_project_validation_results(
        db=db,
        project_id=proj.id,
        page=page,
        page_size=page_size,
        validation_category=validation_category,
        validation_status=validation_status,
        rule_id=rule_id,
    )


@router.get("/{project_id}/validations/summary", response_model=ProjectValidationSummaryResponse)
def get_project_validation_summary_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectValidationSummaryResponse:
    """Return aggregated validation counts across all documents in an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return get_project_validation_summary(db=db, project_id=proj.id)


@router.get("/{project_id}/validations/review-required", response_model=ProjectReviewRequiredResponse)
def list_project_review_required_endpoint(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectReviewRequiredResponse:
    """List REVIEW_REQUIRED findings across all documents in an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return list_project_review_required_findings(
        db=db,
        project_id=proj.id,
        page=page,
        page_size=page_size,
    )


def _build_project_extraction_response(db: Session, proj) -> ProjectExtractionResponse:
    project_docs = (
        db.execute(
            select(DocumentRecord)
            .where(DocumentRecord.project_id == proj.id)
            .order_by(asc(DocumentRecord.uploaded_at), asc(DocumentRecord.id))
        )
        .scalars()
        .all()
    )
    doc_name_map = {doc.id: doc.original_filename for doc in project_docs}
    doc_ids = list(doc_name_map.keys())
    entities: list[ExtractedEntityRecord] = []
    if doc_ids:
        entities = (
            db.execute(
                select(ExtractedEntityRecord)
                .where(ExtractedEntityRecord.document_id.in_(doc_ids))
                .order_by(
                    asc(ExtractedEntityRecord.document_id),
                    asc(ExtractedEntityRecord.page_number),
                    asc(ExtractedEntityRecord.created_at),
                )
            )
            .scalars()
            .all()
        )
    docs_with_entities = {e.document_id for e in entities}
    updated_at = max((e.updated_at for e in entities), default=None)
    items = [
        ProjectExtractedEntityItem(
            **{
                "id": e.id,
                "document_id": e.document_id,
                "original_filename": doc_name_map.get(e.document_id, e.document_id),
                "entity_type": e.entity_type,
                "entity_subtype": e.entity_subtype,
                "field_name": e.field_name,
                "raw_value": e.raw_value,
                "normalized_value": e.normalized_value,
                "normalized_unit": e.normalized_unit,
                "attributes": e.attributes,
                "page_number": e.page_number,
                "source_table_id": e.source_table_id,
                "source_row_index": e.source_row_index,
                "source_text": e.source_text,
                "extraction_method": e.extraction_method,
                "confidence": e.confidence,
                "extraction_status": e.extraction_status,
                "created_at": e.created_at,
                "updated_at": e.updated_at,
            }
        )
        for e in entities
    ]
    return ProjectExtractionResponse(
        project_id=proj.id,
        project_name=proj.name,
        total_documents=len(project_docs),
        documents_extracted=len(docs_with_entities),
        total_entities=len(items),
        updated_at=updated_at,
        items=items,
    )


@router.get("/{project_id}/extraction", response_model=ProjectExtractionResponse)
def get_project_extraction_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectExtractionResponse:
    """List structured engineering entities extracted across all documents in an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return _build_project_extraction_response(db, proj)


@router.post("/{project_id}/extract", response_model=ProjectExtractionResponse)
async def run_project_extraction_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectExtractionResponse:
    """Run Stage 3 structured extraction across all documents in an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=True)
    project_docs = (
        db.execute(
            select(DocumentRecord)
            .where(DocumentRecord.project_id == proj.id)
            .order_by(asc(DocumentRecord.uploaded_at), asc(DocumentRecord.id))
        )
        .scalars()
        .all()
    )
    for doc in project_docs:
        await run_in_threadpool(run_document_extraction, db, doc.id)
    return _build_project_extraction_response(db, proj)
