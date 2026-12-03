"""Stage 5 observation generation, evidence retrieval, and human review workflow service."""

from collections import Counter
from datetime import datetime, timezone
import logging
import math
from sqlalchemy import asc, delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.models.document import DocumentRecord
from app.models.observation import ObservationEvidenceRecord, ReviewObservationRecord
from app.models.validation_result import ValidationResultRecord
from app.observations.observation_factory import build_observation_from_validation
from app.schemas.observation import (
    ObservationDetailResponse,
    ObservationEvidenceResponse,
    ObservationGenerateResponse,
    ObservationListResponse,
    ObservationResponse,
    ObservationReviewRequest,
    ObservationStatus,
    ObservationSummaryResponse,
    SeverityLevel,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    validate_uuid,
)

logger = logging.getLogger(__name__)

ALLOWED_REVIEW_TRANSITIONS: dict[str, set[str]] = {
    ObservationStatus.PENDING_REVIEW.value: {
        ObservationStatus.ACCEPTED.value,
        ObservationStatus.REJECTED.value,
        ObservationStatus.NEEDS_CLARIFICATION.value,
    },
    ObservationStatus.NEEDS_CLARIFICATION.value: {
        ObservationStatus.ACCEPTED.value,
        ObservationStatus.REJECTED.value,
    },
    ObservationStatus.ACCEPTED.value: {
        ObservationStatus.RESOLVED.value,
        ObservationStatus.NEEDS_CLARIFICATION.value,
    },
    ObservationStatus.REJECTED.value: set(),
    ObservationStatus.RESOLVED.value: set(),
}


class InvalidReviewTransitionError(ValueError):
    """Raised when a review status transition is disallowed or missing required notes."""


def _get_document_or_raise(db: Session, document_id: str) -> DocumentRecord:
    normalized_id = validate_uuid(document_id)
    doc = db.get(DocumentRecord, normalized_id)
    if doc is None:
        raise DocumentNotFoundError("Document not found.")
    return doc


def _get_observation_or_raise(
    db: Session,
    document_id: str,
    observation_id: str,
    with_evidences: bool = False,
) -> ReviewObservationRecord:
    doc = _get_document_or_raise(db, document_id)
    norm_obs_id = validate_uuid(observation_id)
    stmt = select(ReviewObservationRecord).where(
        ReviewObservationRecord.id == norm_obs_id,
        ReviewObservationRecord.document_id == doc.id,
    )
    if with_evidences:
        stmt = stmt.options(selectinload(ReviewObservationRecord.evidences))
    obs = db.execute(stmt).scalar_one_or_none()
    if obs is None:
        raise DocumentNotFoundError("Observation not found for this document.")
    return obs


def generate_observations_for_document(
    db: Session,
    document_id: str,
) -> ObservationGenerateResponse:
    """Generate evidence-backed observations idempotently while preserving human decisions."""
    doc = _get_document_or_raise(db, document_id)

    val_results = (
        db.execute(
            select(ValidationResultRecord)
            .where(ValidationResultRecord.document_id == doc.id)
            .order_by(
                asc(ValidationResultRecord.validation_category),
                asc(ValidationResultRecord.rule_id),
                asc(ValidationResultRecord.id),
            )
        )
        .scalars()
        .all()
    )

    existing_obs = (
        db.execute(
            select(ReviewObservationRecord).where(
                ReviewObservationRecord.document_id == doc.id
            )
        )
        .scalars()
        .all()
    )

    reviewed_keys: set[tuple[str, str]] = set()
    preserved_count = 0
    pending_ids_to_replace: list[str] = []

    for obs in existing_obs:
        if obs.observation_status != ObservationStatus.PENDING_REVIEW.value:
            reviewed_keys.add((obs.rule_id, obs.title))
            preserved_count += 1
        else:
            pending_ids_to_replace.append(obs.id)

    candidates = []
    for idx, vr in enumerate(val_results, start=1):
        cand = build_observation_from_validation(
            db=db,
            val_result=vr,
            primary_doc_name=doc.original_filename,
            seq_index=idx,
        )
        if cand is None:
            continue
        if (cand.rule_id, cand.title) in reviewed_keys:
            continue
        candidates.append(cand)

    now = datetime.now(timezone.utc)
    new_obs_records: list[ReviewObservationRecord] = []
    evidences_count = 0

    for cand in candidates:
        obs_rec = ReviewObservationRecord(
            document_id=doc.id,
            validation_result_id=cand.validation_result_id,
            observation_code=cand.observation_code,
            title=cand.title,
            description=cand.description,
            observation_category=cand.observation_category,
            severity=cand.severity,
            observation_status=ObservationStatus.PENDING_REVIEW.value,
            suggested_action=cand.suggested_action,
            technical_basis=cand.technical_basis,
            confidence=cand.confidence,
            rule_id=cand.rule_id,
            rule_version=cand.rule_version,
            created_at=now,
            updated_at=now,
            attributes=cand.attributes,
        )
        for ev in cand.evidences:
            obs_rec.evidences.append(
                ObservationEvidenceRecord(
                    validation_result_id=ev.validation_result_id,
                    source_entity_id=ev.source_entity_id,
                    document_id=ev.document_id,
                    document_name=ev.document_name,
                    page_number=ev.page_number,
                    source_table_id=ev.source_table_id,
                    source_row_index=ev.source_row_index,
                    evidence_type=ev.evidence_type,
                    field_name=ev.field_name,
                    raw_value=ev.raw_value,
                    normalized_value=ev.normalized_value,
                    normalized_unit=ev.normalized_unit,
                    source_text=ev.source_text,
                    extraction_method=ev.extraction_method,
                    extraction_confidence=ev.extraction_confidence,
                    evidence_role=ev.evidence_role,
                )
            )
            evidences_count += 1
        new_obs_records.append(obs_rec)

    try:
        if pending_ids_to_replace:
            db.execute(
                delete(ReviewObservationRecord).where(
                    ReviewObservationRecord.id.in_(pending_ids_to_replace)
                )
            )
        if new_obs_records:
            db.add_all(new_obs_records)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error generating observations for document_id=%s", doc.id)
        raise DatabaseOperationError("Failed to persist review observations.") from exc

    all_after = (
        db.execute(
            select(ReviewObservationRecord).where(
                ReviewObservationRecord.document_id == doc.id
            )
        )
        .scalars()
        .all()
    )

    return ObservationGenerateResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        total_validation_results_inspected=len(val_results),
        observations_generated=len(new_obs_records),
        evidences_created=evidences_count,
        preserved_reviewed_observations=preserved_count,
        counts_by_severity=dict(Counter(o.severity for o in all_after)),
        counts_by_status=dict(Counter(o.observation_status for o in all_after)),
        generated_at=now,
    )


def list_observations(
    db: Session,
    document_id: str,
    page: int,
    page_size: int,
    severity: SeverityLevel | None = None,
    observation_category: str | None = None,
    observation_status: ObservationStatus | None = None,
    rule_id: str | None = None,
) -> ObservationListResponse:
    """Return paginated, filtered review observations for a document."""
    doc = _get_document_or_raise(db, document_id)

    filters = [ReviewObservationRecord.document_id == doc.id]
    if severity is not None:
        filters.append(ReviewObservationRecord.severity == severity.value)
    if observation_category and observation_category.strip():
        filters.append(ReviewObservationRecord.observation_category == observation_category.strip())
    if observation_status is not None:
        filters.append(ReviewObservationRecord.observation_status == observation_status.value)
    if rule_id and rule_id.strip():
        filters.append(ReviewObservationRecord.rule_id == rule_id.strip())

    total_records = db.execute(
        select(func.count(ReviewObservationRecord.id)).where(*filters)
    ).scalar_one()

    rows = (
        db.execute(
            select(ReviewObservationRecord)
            .where(*filters)
            .order_by(
                asc(ReviewObservationRecord.severity),
                asc(ReviewObservationRecord.rule_id),
                asc(ReviewObservationRecord.id),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return ObservationListResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        items=[ObservationResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_observation_summary(db: Session, document_id: str) -> ObservationSummaryResponse:
    """Return aggregated counts by severity, review status, and category."""
    doc = _get_document_or_raise(db, document_id)
    rows = db.execute(
        select(
            ReviewObservationRecord.severity,
            ReviewObservationRecord.observation_status,
            ReviewObservationRecord.observation_category,
            ReviewObservationRecord.updated_at,
        ).where(ReviewObservationRecord.document_id == doc.id)
    ).all()

    return ObservationSummaryResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        total_observations=len(rows),
        counts_by_severity=dict(Counter(r[0] for r in rows)),
        counts_by_status=dict(Counter(r[1] for r in rows)),
        counts_by_category=dict(Counter(r[2] for r in rows)),
        last_generated_at=max((r[3] for r in rows), default=None),
    )


def get_observation_detail(
    db: Session,
    document_id: str,
    observation_id: str,
) -> ObservationDetailResponse:
    """Return a single observation with its attached evidence records."""
    obs = _get_observation_or_raise(db, document_id, observation_id, with_evidences=True)
    return ObservationDetailResponse.model_validate(obs)


def get_observation_evidences(
    db: Session,
    document_id: str,
    observation_id: str,
) -> list[ObservationEvidenceResponse]:
    """Return all evidence records attached to an observation."""
    obs = _get_observation_or_raise(db, document_id, observation_id, with_evidences=True)
    return [ObservationEvidenceResponse.model_validate(e) for e in obs.evidences]


def review_observation(
    db: Session,
    document_id: str,
    observation_id: str,
    request: ObservationReviewRequest,
) -> ObservationDetailResponse:
    """Apply a validated human officer status transition with audit trail."""
    obs = _get_observation_or_raise(db, document_id, observation_id, with_evidences=True)
    current = obs.observation_status
    target = request.target_status.value

    allowed = ALLOWED_REVIEW_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise InvalidReviewTransitionError(
            f"Transition from '{current}' to '{target}' is not allowed."
        )

    if target == ObservationStatus.RESOLVED.value:
        if not request.resolution_note or not request.resolution_note.strip():
            raise InvalidReviewTransitionError(
                "A resolution_note is required when marking an observation as RESOLVED."
            )

    if target in {ObservationStatus.REJECTED.value, ObservationStatus.NEEDS_CLARIFICATION.value}:
        if not request.reviewer_comment or not request.reviewer_comment.strip():
            raise InvalidReviewTransitionError(
                f"A reviewer_comment is required when transitioning to '{target}'."
            )

    now = datetime.now(timezone.utc)
    attrs = dict(obs.attributes or {})
    history = list(attrs.get("review_history") or [])
    history.append(
        {
            "from_status": current,
            "to_status": target,
            "reviewer_comment": request.reviewer_comment,
            "resolution_note": request.resolution_note,
            "reviewed_at": now.isoformat(),
        }
    )
    attrs["review_history"] = history

    obs.observation_status = target
    obs.reviewed_at = now
    if request.reviewer_comment is not None:
        obs.reviewer_comment = request.reviewer_comment.strip()
    if request.resolution_note is not None:
        obs.resolution_note = request.resolution_note.strip()
    obs.attributes = attrs
    obs.updated_at = now

    try:
        db.commit()
        db.refresh(obs)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error updating review for observation_id=%s", obs.id)
        raise DatabaseOperationError("Failed to persist observation review decision.") from exc

    return ObservationDetailResponse.model_validate(obs)
