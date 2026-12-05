"""Service layer for project CRUD, document association, and integrity enforcement."""

from datetime import datetime, timezone
import logging
import math
from sqlalchemy import asc, desc, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.project_membership import ProjectMembershipRecord
from app.models.user import UserRecord
from app.schemas.document import DocumentListItem
from app.schemas.project import (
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
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
    validate_uuid,
)

logger = logging.getLogger(__name__)


class ProjectNotFoundError(LookupError):
    """Raised when a project does not exist."""


class ProjectAssociationError(ValueError):
    """Raised when a document-project association violates ownership or consistency rules."""


class ProjectConflictError(ValueError):
    """Raised when a document is already associated with this or another project."""


def _get_project_or_raise(db: Session, project_id: str) -> ProjectRecord:
    norm_id = validate_uuid(project_id)
    proj = db.get(ProjectRecord, norm_id)
    if proj is None:
        raise ProjectNotFoundError("Project not found.")
    return proj


def _get_document_or_raise(db: Session, document_id: str) -> DocumentRecord:
    norm_id = validate_uuid(document_id)
    doc = db.get(DocumentRecord, norm_id)
    if doc is None:
        raise DocumentNotFoundError("Document not found.")
    return doc


def _count_project_documents(db: Session, project_id: str) -> int:
    return (
        db.execute(
            select(func.count())
            .select_from(DocumentRecord)
            .where(DocumentRecord.project_id == project_id)
        ).scalar_one()
        or 0
    )


def _to_project_response(proj: ProjectRecord, doc_count: int) -> ProjectResponse:
    return ProjectResponse(
        id=proj.id,
        owner_user_id=proj.owner_user_id,
        name=proj.name,
        description=proj.description,
        location=proj.location,
        highway_number=proj.highway_number,
        project_metadata=proj.project_metadata,
        document_count=doc_count,
        created_at=proj.created_at,
        updated_at=proj.updated_at,
    )


def create_project(
    db: Session,
    payload: ProjectCreate,
    owner_user_id: str | None = None,
) -> ProjectResponse:
    """Create and persist a new infrastructure project."""
    now = datetime.now(timezone.utc)
    proj = ProjectRecord(
        owner_user_id=owner_user_id,
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
        location=payload.location.strip() if payload.location else None,
        highway_number=payload.highway_number.strip() if payload.highway_number else None,
        project_metadata=payload.project_metadata,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(proj)
        db.commit()
        db.refresh(proj)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while creating project")
        raise DatabaseOperationError("Failed to create project.") from exc

    return _to_project_response(proj, 0)


def list_projects(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    allowed_project_ids: list[str] | None = None,
) -> ProjectListResponse:
    """List projects with pagination and optional name/location/highway search."""
    stmt = select(ProjectRecord)
    if allowed_project_ids is not None:
        if not allowed_project_ids:
            return ProjectListResponse(
                items=[],
                total_records=0,
                page=page,
                page_size=page_size,
                total_pages=0,
            )
        stmt = stmt.where(ProjectRecord.id.in_(allowed_project_ids))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            ProjectRecord.name.ilike(pattern)
            | ProjectRecord.location.ilike(pattern)
            | ProjectRecord.highway_number.ilike(pattern)
        )

    total_records = (
        db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
    )
    total_pages = math.ceil(total_records / page_size) if total_records > 0 else 0
    offset = (page - 1) * page_size

    rows = (
        db.execute(
            stmt.order_by(desc(ProjectRecord.created_at)).offset(offset).limit(page_size)
        )
        .scalars()
        .all()
    )

    counts_by_proj: dict[str, int] = {}
    if rows:
        proj_ids = [p.id for p in rows]
        count_rows = db.execute(
            select(DocumentRecord.project_id, func.count(DocumentRecord.id))
            .where(DocumentRecord.project_id.in_(proj_ids))
            .group_by(DocumentRecord.project_id)
        ).all()
        counts_by_proj = {pid: cnt for pid, cnt in count_rows if pid is not None}

    items = [_to_project_response(p, counts_by_proj.get(p.id, 0)) for p in rows]
    return ProjectListResponse(
        items=items,
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_project_detail(db: Session, project_id: str) -> ProjectResponse:
    """Retrieve a single project by ID with its document count."""
    proj = _get_project_or_raise(db, project_id)
    doc_count = _count_project_documents(db, proj.id)
    return _to_project_response(proj, doc_count)


def update_project(
    db: Session,
    project_id: str,
    payload: ProjectUpdate,
) -> ProjectResponse:
    """Update project metadata transactionally."""
    proj = _get_project_or_raise(db, project_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(proj, field, value)
    proj.updated_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(proj)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while updating project_id=%s", proj.id)
        raise DatabaseOperationError("Failed to update project.") from exc

    return _to_project_response(proj, _count_project_documents(db, proj.id))


def delete_project(db: Session, project_id: str) -> ProjectDeleteResponse:
    """Delete a project safely while unassigning and preserving all associated documents."""
    proj = _get_project_or_raise(db, project_id)
    try:
        unassign_res = db.execute(
            update(DocumentRecord)
            .where(DocumentRecord.project_id == proj.id)
            .values(project_id=None)
        )
        unassigned = int(unassign_res.rowcount or 0)
        db.delete(proj)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while deleting project_id=%s", proj.id)
        raise DatabaseOperationError("Failed to delete project.") from exc

    return ProjectDeleteResponse(
        project_id=proj.id,
        deleted=True,
        unassigned_documents=unassigned,
        message=(
            f"Project deleted safely; {unassigned} associated document(s) were preserved and unassigned."
        ),
    )


def list_project_documents(db: Session, project_id: str) -> ProjectDocumentsListResponse:
    """List all documents belonging to a project."""
    proj = _get_project_or_raise(db, project_id)
    docs = (
        db.execute(
            select(DocumentRecord)
            .where(DocumentRecord.project_id == proj.id)
            .order_by(asc(DocumentRecord.uploaded_at), asc(DocumentRecord.id))
        )
        .scalars()
        .all()
    )
    return ProjectDocumentsListResponse(
        project_id=proj.id,
        project_name=proj.name,
        items=[DocumentListItem.model_validate(d) for d in docs],
        total_records=len(docs),
    )


def associate_document_with_project(
    db: Session,
    project_id: str,
    document_id: str,
) -> ProjectDocumentAssociationResponse:
    """Associate an existing document with a project (single-project ownership enforced)."""
    proj = _get_project_or_raise(db, project_id)
    doc = _get_document_or_raise(db, document_id)

    if doc.project_id == proj.id:
        raise ProjectConflictError("Document is already associated with this project.")

    if doc.project_id is not None and doc.project_id != proj.id:
        raise ProjectConflictError(
            "Document is already associated with another project. Remove existing association first."
        )

    doc.project_id = proj.id
    doc.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(
            "Database error associating document_id=%s with project_id=%s",
            doc.id,
            proj.id,
        )
        raise DatabaseOperationError("Failed to associate document with project.") from exc

    return ProjectDocumentAssociationResponse(
        project_id=proj.id,
        document_id=doc.id,
        associated=True,
        message=f"Document '{doc.original_filename}' associated with project '{proj.name}'.",
    )


def remove_document_from_project(
    db: Session,
    project_id: str,
    document_id: str,
) -> ProjectDocumentAssociationResponse:
    """Remove a document's association with a project without deleting the document."""
    proj = _get_project_or_raise(db, project_id)
    doc = _get_document_or_raise(db, document_id)

    if doc.project_id != proj.id:
        raise ProjectAssociationError(
            "Document is not associated with the specified project."
        )

    doc.project_id = None
    doc.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(
            "Database error removing document_id=%s from project_id=%s",
            doc.id,
            proj.id,
        )
        raise DatabaseOperationError("Failed to remove document association.") from exc

    return ProjectDocumentAssociationResponse(
        project_id=proj.id,
        document_id=doc.id,
        associated=False,
        message=f"Document '{doc.original_filename}' removed from project '{proj.name}'.",
    )


def list_project_members(db: Session, project_id: str) -> ProjectMembershipListResponse:
    """List explicit project memberships for a project."""
    proj = _get_project_or_raise(db, project_id)
    rows = (
        db.execute(
            select(ProjectMembershipRecord)
            .where(ProjectMembershipRecord.project_id == proj.id)
            .order_by(ProjectMembershipRecord.created_at.asc())
        )
        .scalars()
        .all()
    )
    return ProjectMembershipListResponse(
        project_id=proj.id,
        items=[ProjectMembershipResponse.model_validate(r) for r in rows],
        total_records=len(rows),
    )


def add_project_member(
    db: Session,
    project_id: str,
    payload: ProjectMembershipCreate,
) -> ProjectMembershipResponse:
    """Grant or update explicit project membership for a user."""
    proj = _get_project_or_raise(db, project_id)
    clean_uid = validate_uuid(payload.user_id)
    user = db.get(UserRecord, clean_uid)
    if user is None:
        raise ProjectAssociationError(f"User '{clean_uid}' was not found.")

    existing = db.execute(
        select(ProjectMembershipRecord).where(
            ProjectMembershipRecord.project_id == proj.id,
            ProjectMembershipRecord.user_id == clean_uid,
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.membership_role = payload.membership_role
        db.commit()
        db.refresh(existing)
        return ProjectMembershipResponse.model_validate(existing)

    rec = ProjectMembershipRecord(
        project_id=proj.id,
        user_id=clean_uid,
        membership_role=payload.membership_role,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return ProjectMembershipResponse.model_validate(rec)


def remove_project_member(db: Session, project_id: str, user_id: str) -> dict:
    """Revoke explicit project membership for a user."""
    proj = _get_project_or_raise(db, project_id)
    clean_uid = validate_uuid(user_id)
    existing = db.execute(
        select(ProjectMembershipRecord).where(
            ProjectMembershipRecord.project_id == proj.id,
            ProjectMembershipRecord.user_id == clean_uid,
        )
    ).scalar_one_or_none()
    if existing is None:
        raise ProjectAssociationError(f"Membership for user '{clean_uid}' on project '{proj.id}' was not found.")
    db.delete(existing)
    db.commit()
    return {"project_id": proj.id, "user_id": clean_uid, "removed": True}


def transfer_project_ownership(db: Session, project_id: str, new_owner_user_id: str) -> ProjectResponse:
    """Transfer project ownership to another active user (administrator-only)."""
    proj = _get_project_or_raise(db, project_id)
    clean_uid = validate_uuid(new_owner_user_id)
    target_user = db.get(UserRecord, clean_uid)
    if target_user is None or not target_user.is_active:
        raise ProjectAssociationError(f"Active target owner '{clean_uid}' was not found.")
    proj.owner_user_id = clean_uid
    proj.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(proj)
    return _to_project_response(proj, _count_project_documents(db, proj.id))
