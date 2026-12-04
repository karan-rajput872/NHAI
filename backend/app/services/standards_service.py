"""Service layer for the versioned standards register and source verification."""

from datetime import datetime, timezone
import logging
import math
from sqlalchemy import asc, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.standard_source import StandardSourceRecord
from app.schemas.standards import (
    SourceVerificationStatus,
    StandardSourceCreate,
    StandardSourceDeprecateRequest,
    StandardSourceListResponse,
    StandardSourceResponse,
    StandardSourceUpdate,
    StandardSourceVerifyRequest,
)
from app.services.document_service import DatabaseOperationError, validate_uuid

logger = logging.getLogger(__name__)

SUBSTANTIVE_FIELDS = {
    "authority",
    "document_title",
    "document_code",
    "edition",
    "revision",
    "publication_year",
    "clause_reference",
    "page_reference",
    "requirement_summary",
    "source_uri",
    "source_sha256",
    "applicability_conditions",
}


class StandardSourceNotFoundError(LookupError):
    """Raised when a standard source record cannot be found."""


class StandardSourceConflictError(ValueError):
    """Raised on duplicate source_code registration."""


class StandardVerificationError(ValueError):
    """Raised when a verification or deprecation transition is invalid."""


def _get_source_or_raise(db: Session, source_id: str) -> StandardSourceRecord:
    norm_id = validate_uuid(source_id)
    src = db.get(StandardSourceRecord, norm_id)
    if src is None:
        raise StandardSourceNotFoundError("Standard source not found.")
    return src


def register_standard_source(
    db: Session,
    payload: StandardSourceCreate,
) -> StandardSourceResponse:
    """Register a standard source in SOURCE_UNVERIFIED state (never auto-verified)."""
    now = datetime.now(timezone.utc)
    record = StandardSourceRecord(
        source_code=payload.source_code,
        authority=payload.authority,
        document_title=payload.document_title,
        document_code=payload.document_code,
        edition=payload.edition.strip() if payload.edition else None,
        revision=payload.revision.strip() if payload.revision else None,
        publication_year=payload.publication_year,
        clause_reference=payload.clause_reference.strip() if payload.clause_reference else None,
        page_reference=payload.page_reference.strip() if payload.page_reference else None,
        requirement_summary=payload.requirement_summary,
        source_uri=payload.source_uri.strip() if payload.source_uri else None,
        source_sha256=payload.source_sha256.strip() if payload.source_sha256 else None,
        verification_status=SourceVerificationStatus.SOURCE_UNVERIFIED.value,
        applicability_conditions=payload.applicability_conditions,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except IntegrityError as exc:
        db.rollback()
        raise StandardSourceConflictError(
            f"Standard source code '{payload.source_code}' is already registered."
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error registering standard source")
        raise DatabaseOperationError("Failed to register standard source.") from exc

    return StandardSourceResponse.model_validate(record)


def list_standard_sources(
    db: Session,
    page: int = 1,
    page_size: int = 20,
    authority: str | None = None,
    document_code: str | None = None,
    edition: str | None = None,
    verification_status: SourceVerificationStatus | None = None,
    publication_year: int | None = None,
) -> StandardSourceListResponse:
    """List registered standard sources with filtering and pagination."""
    stmt = select(StandardSourceRecord)
    if authority and authority.strip():
        stmt = stmt.where(StandardSourceRecord.authority.ilike(authority.strip()))
    if document_code and document_code.strip():
        stmt = stmt.where(StandardSourceRecord.document_code.ilike(f"%{document_code.strip()}%"))
    if edition and edition.strip():
        stmt = stmt.where(StandardSourceRecord.edition == edition.strip())
    if verification_status is not None:
        stmt = stmt.where(StandardSourceRecord.verification_status == verification_status.value)
    if publication_year is not None:
        stmt = stmt.where(StandardSourceRecord.publication_year == publication_year)

    total_records = (
        db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one() or 0
    )
    total_pages = math.ceil(total_records / page_size) if total_records > 0 else 0
    offset = (page - 1) * page_size

    rows = (
        db.execute(
            stmt.order_by(
                asc(StandardSourceRecord.document_code),
                asc(StandardSourceRecord.source_code),
            )
            .offset(offset)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return StandardSourceListResponse(
        items=[StandardSourceResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_standard_source(db: Session, source_id: str) -> StandardSourceResponse:
    """Retrieve a standard source by ID."""
    return StandardSourceResponse.model_validate(_get_source_or_raise(db, source_id))


def update_standard_source(
    db: Session,
    source_id: str,
    payload: StandardSourceUpdate,
) -> StandardSourceResponse:
    """Update a standard source; substantive edits reset VERIFIED status to SOURCE_UNVERIFIED."""
    src = _get_source_or_raise(db, source_id)
    if src.verification_status == SourceVerificationStatus.DEPRECATED.value:
        raise StandardVerificationError(
            "Deprecated standard sources cannot be modified; register a new version instead."
        )

    updates = payload.model_dump(exclude_unset=True)
    substantive_changed = any(k in SUBSTANTIVE_FIELDS for k in updates)
    for field, value in updates.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(src, field, value)

    if substantive_changed and src.verification_status != SourceVerificationStatus.SOURCE_UNVERIFIED.value:
        src.verification_status = SourceVerificationStatus.SOURCE_UNVERIFIED.value
        src.verified_by = None
        src.verified_at = None
        src.verification_notes = "Reset to SOURCE_UNVERIFIED after substantive metadata edit."

    src.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(src)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error updating standard source_id=%s", src.id)
        raise DatabaseOperationError("Failed to update standard source.") from exc

    return StandardSourceResponse.model_validate(src)


def verify_standard_source(
    db: Session,
    source_id: str,
    payload: StandardSourceVerifyRequest,
) -> StandardSourceResponse:
    """Transition a source to VERIFIED or PARTIAL only when required provenance metadata exists."""
    src = _get_source_or_raise(db, source_id)
    if src.verification_status == SourceVerificationStatus.DEPRECATED.value:
        raise StandardVerificationError("Cannot verify a deprecated standard source.")

    if payload.target_status == SourceVerificationStatus.VERIFIED.value:
        missing: list[str] = []
        if not (src.edition or src.publication_year):
            missing.append("edition or publication_year")
        if not (src.clause_reference or src.page_reference):
            missing.append("clause_reference or page_reference")
        if not (src.source_uri or src.source_sha256):
            missing.append("source_uri or source_sha256")
        if missing:
            raise StandardVerificationError(
                f"Cannot mark source VERIFIED; missing required provenance: {', '.join(missing)}."
            )

    now = datetime.now(timezone.utc)
    src.verification_status = payload.target_status
    src.verified_by = payload.verifier_id
    src.verified_at = now
    src.verification_notes = payload.verification_notes
    src.updated_at = now

    try:
        db.commit()
        db.refresh(src)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error verifying standard source_id=%s", src.id)
        raise DatabaseOperationError("Failed to verify standard source.") from exc

    return StandardSourceResponse.model_validate(src)


def deprecate_standard_source(
    db: Session,
    source_id: str,
    payload: StandardSourceDeprecateRequest,
) -> StandardSourceResponse:
    """Mark a standard source as DEPRECATED while preserving it for historical results."""
    src = _get_source_or_raise(db, source_id)
    if src.verification_status == SourceVerificationStatus.DEPRECATED.value:
        raise StandardVerificationError("Standard source is already deprecated.")

    now = datetime.now(timezone.utc)
    src.verification_status = SourceVerificationStatus.DEPRECATED.value
    src.verification_notes = f"Deprecated: {payload.reason}"
    src.updated_at = now

    try:
        db.commit()
        db.refresh(src)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error deprecating standard source_id=%s", src.id)
        raise DatabaseOperationError("Failed to deprecate standard source.") from exc

    return StandardSourceResponse.model_validate(src)
