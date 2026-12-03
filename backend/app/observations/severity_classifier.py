"""Deterministic, policy-based severity classification (triage aid only)."""

from app.observations.base import SeverityClassification

POLICY_VERSION = "1.0.0"

KNOWN_DISCREPANCY_RULES = {
    "VAL-CH-001",
    "VAL-CH-002",
    "VAL-GEO-001",
    "VAL-PAV-001",
    "VAL-STR-001",
    "VAL-BOQ-001",
    "VAL-BOQ-002",
    "VAL-COST-001",
}


def classify_severity(
    rule_id: str,
    validation_status: str,
    evidence_completeness: str,
) -> SeverityClassification:
    """Assign triage severity using an explicit policy without inventing safety thresholds."""
    if validation_status == "REVIEW_REQUIRED":
        if rule_id in {"VAL-BOQ-001", "VAL-BOQ-002"}:
            return SeverityClassification(
                severity="MINOR",
                reason="Incomplete or duplicate BOQ inputs require engineering verification.",
                policy_version=POLICY_VERSION,
                requires_officer_review=True,
            )
        return SeverityClassification(
            severity="ADVISORY",
            reason="Ambiguous or unlabelled extracted data requires human clarification; not classified as a confirmed violation.",
            policy_version=POLICY_VERSION,
            requires_officer_review=True,
        )

    if validation_status == "FAIL":
        if evidence_completeness != "complete":
            return SeverityClassification(
                severity="MINOR",
                reason="Validation failed, but supporting evidence is incomplete; downgraded conservatively for officer review.",
                policy_version=POLICY_VERSION,
                requires_officer_review=True,
            )

        if rule_id == "VAL-REQ-001":
            return SeverityClassification(
                severity="CRITICAL",
                reason="Explicitly supplied standard requirement clause failed with complete supporting evidence.",
                policy_version=POLICY_VERSION,
                requires_officer_review=True,
            )

        if rule_id in KNOWN_DISCREPANCY_RULES:
            return SeverityClassification(
                severity="MAJOR",
                reason="Confirmed deterministic discrepancy across extracted DPR sources with complete evidence.",
                policy_version=POLICY_VERSION,
                requires_officer_review=True,
            )

        return SeverityClassification(
            severity="ADVISORY",
            reason="No approved severity mapping exists for this rule; assigned conservative ADVISORY triage.",
            policy_version=POLICY_VERSION,
            requires_officer_review=True,
        )

    return SeverityClassification(
        severity="ADVISORY",
        reason="Default conservative triage classification.",
        policy_version=POLICY_VERSION,
        requires_officer_review=True,
    )
