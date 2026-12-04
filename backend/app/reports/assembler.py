"""Read-only report payload assembler reading persisted Stage 2–5 records."""

from collections import Counter
from datetime import datetime, timezone
from sqlalchemy import asc, select
from sqlalchemy.orm import Session, selectinload

from app.models.document import DocumentRecord
from app.models.observation import ReviewObservationRecord
from app.models.validation_result import ValidationResultRecord
from app.schemas.observation import ObservationStatus, SeverityLevel
from app.schemas.report import (
    ReportDocumentInfo,
    ReportEvidenceItem,
    ReportObservationItem,
    ReportPayload,
    ReportValidationItem,
)
from app.services.document_service import DocumentNotFoundError, validate_uuid

REPORT_DISCLAIMER = (
    "Automated engineering triage report generated from persisted DPR extractions "
    "and deterministic validation rules. Observations do not constitute official "
    "NHAI engineering approval or IRC/MoRTH compliance certification."
)


def assemble_report_payload(
    db: Session,
    document_id: str,
    severity: SeverityLevel | None = None,
    observation_status: ObservationStatus | None = None,
    observation_category: str | None = None,
) -> ReportPayload:
    """Assemble a ReportPayload strictly from persisted database records without mutating state."""
    norm_id = validate_uuid(document_id)
    doc = db.get(DocumentRecord, norm_id)
    if doc is None:
        raise DocumentNotFoundError("Document not found.")

    validations = (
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
    validations_by_id = {v.id: v for v in validations}

    obs_filters = [ReviewObservationRecord.document_id == doc.id]
    applied_filters: dict[str, str] = {}
    if severity is not None:
        obs_filters.append(ReviewObservationRecord.severity == severity.value)
        applied_filters["severity"] = severity.value
    if observation_status is not None:
        obs_filters.append(
            ReviewObservationRecord.observation_status == observation_status.value
        )
        applied_filters["observation_status"] = observation_status.value
    if observation_category and observation_category.strip():
        cat_clean = observation_category.strip()
        obs_filters.append(ReviewObservationRecord.observation_category == cat_clean)
        applied_filters["observation_category"] = cat_clean

    observations = (
        db.execute(
            select(ReviewObservationRecord)
            .where(*obs_filters)
            .options(selectinload(ReviewObservationRecord.evidences))
            .order_by(
                asc(ReviewObservationRecord.severity),
                asc(ReviewObservationRecord.observation_code),
                asc(ReviewObservationRecord.id),
            )
        )
        .scalars()
        .all()
    )

    val_status_counts = {
        k: 0 for k in ("PASS", "FAIL", "REVIEW_REQUIRED", "NOT_EVALUATED", "ERROR")
    }
    for v in validations:
        val_status_counts[v.validation_status] = (
            val_status_counts.get(v.validation_status, 0) + 1
        )
    val_cat_counts = dict(Counter(v.validation_category for v in validations))

    sev_counts = {k: 0 for k in ("CRITICAL", "MAJOR", "MINOR", "ADVISORY")}
    rev_counts = {
        k: 0
        for k in (
            "PENDING_REVIEW",
            "ACCEPTED",
            "REJECTED",
            "NEEDS_CLARIFICATION",
            "RESOLVED",
        )
    }
    for o in observations:
        sev_counts[o.severity] = sev_counts.get(o.severity, 0) + 1
        rev_counts[o.observation_status] = rev_counts.get(o.observation_status, 0) + 1

    obs_items: list[ReportObservationItem] = []
    for o in observations:
        linked_vr = (
            validations_by_id.get(o.validation_result_id)
            if o.validation_result_id
            else None
        )
        ev_items = [
            ReportEvidenceItem(
                id=ev.id,
                document_id=ev.document_id,
                document_name=ev.document_name,
                page_number=ev.page_number,
                source_table_id=ev.source_table_id,
                source_row_index=ev.source_row_index,
                evidence_type=ev.evidence_type,
                evidence_role=ev.evidence_role,
                field_name=ev.field_name,
                raw_value=ev.raw_value,
                normalized_value=ev.normalized_value,
                normalized_unit=ev.normalized_unit,
                source_text=ev.source_text,
                extraction_method=ev.extraction_method,
                extraction_confidence=ev.extraction_confidence,
            )
            for ev in o.evidences
        ]
        obs_items.append(
            ReportObservationItem(
                id=o.id,
                observation_code=o.observation_code,
                title=o.title,
                description=o.description,
                observation_category=o.observation_category,
                severity=o.severity,
                observation_status=o.observation_status,
                rule_id=o.rule_id,
                rule_version=o.rule_version,
                expected_value=linked_vr.expected_value if linked_vr else None,
                observed_value=linked_vr.observed_value if linked_vr else None,
                difference=linked_vr.difference if linked_vr else None,
                technical_basis=o.technical_basis,
                suggested_action=o.suggested_action,
                confidence=o.confidence,
                reviewed_at=o.reviewed_at,
                reviewer_comment=o.reviewer_comment,
                resolution_note=o.resolution_note,
                evidences=ev_items,
            )
        )

    val_items: list[ReportValidationItem] = []
    for v in validations:
        trace = (v.attributes or {}).get("evaluation_trace") or {}
        snap = trace.get("source_snapshot") or (v.attributes or {}).get("source_snapshot") or {}
        refs = v.source_references or []
        ev_doc_ids = sorted({str(r.get("document_id")) for r in refs if r.get("document_id")})
        ev_pages = sorted({int(r["page_number"]) for r in refs if r.get("page_number") is not None})
        val_items.append(
            ReportValidationItem(
                id=v.id,
                project_id=v.project_id or doc.project_id,
                rule_id=v.rule_id,
                rule_name=v.rule_name,
                validation_category=v.validation_category,
                validation_status=v.validation_status,
                summary=v.summary,
                explanation=v.explanation,
                expected_value=v.expected_value,
                observed_value=v.observed_value,
                difference=v.difference,
                tolerance=v.tolerance,
                rule_version=v.rule_version,
                evaluated_at=v.evaluated_at,
                domain=str(trace.get("domain") or v.validation_category),
                evaluation_type=str(trace.get("evaluation_type") or "CONSISTENCY"),
                evaluation_reason=trace.get("evaluation_reason"),
                source_verification_status=str(
                    trace.get("source_verification_status") or "NOT_APPLICABLE"
                ),
                source_id=snap.get("source_id") or (trace.get("source_ids") or [None])[0],
                standard_title=trace.get("standard_title") or snap.get("document_title"),
                standard_edition=trace.get("standard_edition") or snap.get("edition"),
                clause_reference=trace.get("clause_reference") or snap.get("clause_reference"),
                evidence_document_ids=ev_doc_ids,
                evidence_pages=ev_pages,
            )
        )

    return ReportPayload(
        document=ReportDocumentInfo(
            document_id=doc.id,
            project_id=doc.project_id,
            original_filename=doc.original_filename,
            document_type=doc.document_type,
            uploaded_at=doc.uploaded_at,
            page_count=doc.page_count,
            table_count=doc.table_count,
            generated_at=datetime.now(timezone.utc),
            disclaimer=REPORT_DISCLAIMER,
        ),
        validation_counts_by_status=val_status_counts,
        validation_counts_by_category=val_cat_counts,
        severity_counts=sev_counts,
        review_status_counts=rev_counts,
        applied_filters=applied_filters,
        validations=val_items,
        observations=obs_items,
    )
