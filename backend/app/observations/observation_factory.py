"""Factory converting relevant Stage 4 validation results into Stage 5 observations."""

from sqlalchemy.orm import Session

from app.models.validation_result import ValidationResultRecord
from app.observations.base import ObservationCandidate
from app.observations.evidence_builder import build_evidences_for_validation
from app.observations.severity_classifier import classify_severity
from app.observations.templates import get_suggested_action

ACTIONABLE_VALIDATION_STATUSES = {"FAIL", "REVIEW_REQUIRED"}


def build_observation_from_validation(
    db: Session,
    val_result: ValidationResultRecord,
    primary_doc_name: str,
    seq_index: int,
) -> ObservationCandidate | None:
    """Create an ObservationCandidate for FAIL or REVIEW_REQUIRED validation results."""
    if val_result.validation_status not in ACTIONABLE_VALIDATION_STATUSES:
        return None

    evidences, completeness = build_evidences_for_validation(
        db=db,
        val_result=val_result,
        primary_doc_name=primary_doc_name,
    )

    severity_info = classify_severity(
        rule_id=val_result.rule_id,
        validation_status=val_result.validation_status,
        evidence_completeness=completeness,
    )

    ev_confs = [e.extraction_confidence for e in evidences if e.extraction_confidence > 0]
    avg_conf = round(sum(ev_confs) / len(ev_confs), 3) if ev_confs else 0.5

    val_attrs = val_result.attributes or {}
    if val_result.rule_id == "VAL-REQ-001" and val_attrs.get("standard_name"):
        tech_basis = (
            f"Rule {val_result.rule_id} (v{val_result.rule_version}) evaluating "
            f"{val_attrs.get('standard_name')} {val_attrs.get('clause_reference', '')}."
        ).strip()
    else:
        tech_basis = (
            f"Deterministic consistency rule {val_result.rule_id} (v{val_result.rule_version}) "
            f"in category '{val_result.validation_category}'."
        )

    desc_parts = [val_result.explanation]
    if val_result.expected_value or val_result.observed_value:
        desc_parts.append(
            f"Expected: {val_result.expected_value or 'N/A'} | "
            f"Observed: {val_result.observed_value or 'N/A'}"
            + (f" | Difference: {val_result.difference}" if val_result.difference else "")
        )

    title_prefix = (
        "Review Required: "
        if val_result.validation_status == "REVIEW_REQUIRED"
        else ""
    )
    raw_title = f"{title_prefix}{val_result.summary}"
    title = raw_title[:197] + "..." if len(raw_title) > 200 else raw_title

    return ObservationCandidate(
        validation_result_id=val_result.id,
        observation_code=f"OBS-{val_result.rule_id}-{seq_index:03d}",
        title=title,
        description=" ".join(desc_parts),
        observation_category=val_result.validation_category,
        severity=severity_info.severity,
        suggested_action=get_suggested_action(
            val_result.rule_id,
            val_result.validation_status,
        ),
        technical_basis=tech_basis,
        confidence=avg_conf,
        rule_id=val_result.rule_id,
        rule_version=val_result.rule_version,
        attributes={
            "classification_reason": severity_info.reason,
            "classification_policy_version": severity_info.policy_version,
            "evidence_completeness": completeness,
            "validation_status": val_result.validation_status,
            "requires_officer_review": severity_info.requires_officer_review,
            "review_history": [],
        },
        evidences=evidences,
    )
