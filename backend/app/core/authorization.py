"""Centralized resource-level authorization and ownership enforcement policies."""

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.project_membership import ProjectMembershipRecord
from app.models.user import UserRecord


def _forbidden(detail: str = "You do not have permission to access this resource.") -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def is_admin(user: UserRecord) -> bool:
    """Return True when the authenticated user holds the ADMIN role."""
    return user.role == "ADMIN"


def get_project_membership(
    db: Session,
    project_id: str,
    user_id: str,
) -> ProjectMembershipRecord | None:
    """Return the explicit membership record for a user on a project, if any."""
    return db.execute(
        select(ProjectMembershipRecord).where(
            ProjectMembershipRecord.project_id == project_id,
            ProjectMembershipRecord.user_id == user_id,
        )
    ).scalar_one_or_none()


def authorize_project_read(
    db: Session,
    user: UserRecord,
    project: ProjectRecord,
) -> ProjectRecord:
    """Enforce read access on a project (ADMIN, owner ENGINEER, or explicit member)."""
    if is_admin(user):
        return project

    # Unassigned legacy records (owner_user_id IS NULL) are restricted to ADMIN unless explicitly assigned via membership.
    if user.role == "ENGINEER" and project.owner_user_id == user.id:
        return project

    if get_project_membership(db, project.id, user.id) is not None:
        return project

    raise _forbidden()


def authorize_project_write(
    user: UserRecord,
    project: ProjectRecord,
) -> ProjectRecord:
    """Enforce write/manage access on a project (ADMIN or owner ENGINEER only)."""
    if is_admin(user):
        return project
    if user.role == "ENGINEER" and project.owner_user_id == user.id:
        return project
    raise _forbidden("You do not have permission to modify this project.")


def authorize_document_read(
    db: Session,
    user: UserRecord,
    doc: DocumentRecord,
) -> DocumentRecord:
    """Enforce read access on a document (ADMIN, owner ENGINEER, or authorized project member/owner)."""
    if is_admin(user):
        return doc

    if user.role == "ENGINEER" and doc.owner_user_id == user.id:
        return doc

    if doc.project_id is not None:
        project = db.get(ProjectRecord, doc.project_id)
        if project is not None:
            if user.role == "ENGINEER" and project.owner_user_id == user.id:
                return doc
            if get_project_membership(db, project.id, user.id) is not None:
                return doc

    raise _forbidden()


def authorize_document_write(
    db: Session,
    user: UserRecord,
    doc: DocumentRecord,
) -> DocumentRecord:
    """Enforce write/process/extract/validate/delete access on a document (ADMIN or owner ENGINEER)."""
    if is_admin(user):
        return doc

    if user.role == "ENGINEER":
        if doc.owner_user_id == user.id:
            return doc
        if doc.project_id is not None:
            project = db.get(ProjectRecord, doc.project_id)
            if project is not None and project.owner_user_id == user.id:
                return doc

    raise _forbidden("You do not have permission to modify this document.")


def authorize_document_observation_review(
    db: Session,
    user: UserRecord,
    doc: DocumentRecord,
) -> DocumentRecord:
    """Allow observation review by ADMIN, owning ENGINEER, or assigned REVIEWER on the document's project."""
    if is_admin(user):
        return doc

    if user.role == "ENGINEER":
        if doc.owner_user_id == user.id:
            return doc
        if doc.project_id is not None:
            project = db.get(ProjectRecord, doc.project_id)
            if project is not None and project.owner_user_id == user.id:
                return doc

    if user.role == "REVIEWER" and doc.project_id is not None:
        if get_project_membership(db, doc.project_id, user.id) is not None:
            return doc

    raise _forbidden("You do not have permission to review observations for this document.")


def accessible_project_ids(db: Session, user: UserRecord) -> list[str] | None:
    """Return list of accessible project IDs for non-admins, or None for ADMIN (all projects)."""
    if is_admin(user):
        return None
    member_pids = set(
        db.execute(
            select(ProjectMembershipRecord.project_id).where(
                ProjectMembershipRecord.user_id == user.id
            )
        ).scalars().all()
    )
    if user.role == "ENGINEER":
        owned_pids = set(
            db.execute(
                select(ProjectRecord.id).where(ProjectRecord.owner_user_id == user.id)
            ).scalars().all()
        )
        return list(owned_pids | member_pids)
    return list(member_pids)


def require_project_access(
    db: Session,
    user: UserRecord,
    project_id: str,
    *,
    write: bool = False,
) -> ProjectRecord:
    """Validate UUID, load ProjectRecord (404 if missing), and enforce read/write access (403)."""
    import uuid as _uuid

    try:
        clean_id = str(_uuid.UUID(project_id.strip()))
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid identifier format: '{project_id}'.",
        ) from exc

    project = db.get(ProjectRecord, clean_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{clean_id}' was not found.",
        )
    return authorize_project_write(user, project) if write else authorize_project_read(db, user, project)


def require_document_access(
    db: Session,
    user: UserRecord,
    document_id: str,
    *,
    write: bool = False,
    observation_review: bool = False,
) -> DocumentRecord:
    """Validate UUID, load DocumentRecord (404 if missing), and enforce read/write/review access (403)."""
    import uuid as _uuid

    try:
        clean_id = str(_uuid.UUID(document_id.strip()))
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid identifier format: '{document_id}'.",
        ) from exc

    doc = db.get(DocumentRecord, clean_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{clean_id}' was not found.",
        )
    if observation_review:
        return authorize_document_observation_review(db, user, doc)
    if write:
        return authorize_document_write(db, user, doc)
    return authorize_document_read(db, user, doc)


def build_accessible_document_clause(db: Session, user: UserRecord):
    """Return a SQLAlchemy WHERE clause scoping DocumentRecord queries for non-admins, or None for ADMIN."""
    if is_admin(user):
        return None
    proj_ids = accessible_project_ids(db, user) or []
    if user.role == "ENGINEER":
        if proj_ids:
            return or_(
                DocumentRecord.owner_user_id == user.id,
                DocumentRecord.project_id.in_(proj_ids),
            )
        return DocumentRecord.owner_user_id == user.id
    if proj_ids:
        return DocumentRecord.project_id.in_(proj_ids)
    return DocumentRecord.id == "__no_accessible_documents__"
