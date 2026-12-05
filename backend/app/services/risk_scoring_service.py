"""Deterministic, configurable, provisional operational risk prioritization engine."""

from dataclasses import dataclass

from app.models.validation_result import ValidationResultRecord
from app.schemas.risk import RiskPriority

RISK_MODEL_VERSION = "1.0.0-provisional"
PROVISIONAL_DISCLAIMER = (
    "Operational prioritization scores use provisional heuristics for triage only; "
    "they do not represent official IRC/MoRTH/NHAI compliance or structural safety certification."
)


@dataclass(frozen=True)
class RiskScoringPolicy:
    """Configurable provisional weights and thresholds (not authoritative engineering standards)."""

    model_version: str = RISK_MODEL_VERSION
    severity_weights: tuple[tuple[str, float], ...] = (
        ("FAIL", 35.0),
        ("REVIEW_REQUIRED", 22.0),
        ("ERROR", 18.0),
    )
    category_impacts: tuple[tuple[str, float], ...] = (
        ("structure", 24.0),
        ("drainage", 24.0),
        ("cost", 22.0),
        ("boq", 22.0),
        ("pavement", 20.0),
        ("geometry", 20.0),
        ("chainage", 20.0),
        ("engineering_requirement", 22.0),
    )
    default_category_impact: float = 15.0
    scope_per_doc_weight: float = 5.0
    scope_max_weight: float = 15.0
    recurrence_step_weight: float = 5.0
    recurrence_max_weight: float = 10.0
    critical_threshold: float = 75.0
    high_threshold: float = 55.0
    moderate_threshold: float = 30.0


DEFAULT_SCORING_POLICY = RiskScoringPolicy()


def _extract_confidence(result: ValidationResultRecord) -> float | None:
    attrs = result.attributes or {}
    trace = attrs.get("evaluation_trace") or {}
    ca = attrs.get("confidence_assessment") or trace.get("confidence_assessment") or {}
    if isinstance(ca, dict) and ca.get("min_confidence") is not None:
        return float(ca["min_confidence"])
    confs = [
        float(ref["confidence"])
        for ref in (result.source_references or [])
        if isinstance(ref, dict) and ref.get("confidence") is not None
    ]
    return round(min(confs), 4) if confs else None


def _extract_contributing_doc_ids(result: ValidationResultRecord) -> list[str]:
    attrs = result.attributes or {}
    contrib = attrs.get("contributing_document_ids")
    if isinstance(contrib, list) and contrib:
        return sorted({str(d) for d in contrib if d})
    from_refs = {
        str(r["document_id"])
        for r in (result.source_references or [])
        if isinstance(r, dict) and r.get("document_id")
    }
    if from_refs:
        return sorted(from_refs)
    return [result.document_id]


def score_finding_for_risk(
    result: ValidationResultRecord,
    *,
    review_status: str | None = None,
    recurrence_count: int = 1,
    policy: RiskScoringPolicy = DEFAULT_SCORING_POLICY,
) -> dict:
    """
    Compute a deterministic, fully explainable operational prioritization assessment.

    PASS and NOT_EVALUATED findings return UNASSESSED with score=None.
    Confidence is preserved separately and never reduces operational severity.
    """
    sev_map = dict(policy.severity_weights)
    cat_map = dict(policy.category_impacts)
    contributing_docs = _extract_contributing_doc_ids(result)
    confidence = _extract_confidence(result)
    missing_inputs: list[str] = []
    if confidence is None:
        missing_inputs.append("evidence_confidence")
    if not (result.source_references or []):
        missing_inputs.append("source_references")

    if result.validation_status not in sev_map:
        explanation = {
            "risk_model_version": policy.model_version,
            "is_provisional_heuristic": True,
            "disclaimer": PROVISIONAL_DISCLAIMER,
            "inputs": {
                "validation_status": result.validation_status,
                "validation_category": result.validation_category,
                "review_status": review_status,
                "recurrence_count": recurrence_count,
                "scope_document_count": len(contributing_docs),
            },
            "missing_inputs": missing_inputs,
            "final_score": None,
            "final_level": RiskPriority.UNASSESSED.value,
            "confidence": confidence,
            "limitations": [
                f"Validation status '{result.validation_status}' is non-actionable for risk scoring."
            ],
        }
        return {
            "risk_score": None,
            "risk_level": RiskPriority.UNASSESSED.value,
            "severity_score": None,
            "impact_score": None,
            "recurrence_count": recurrence_count,
            "confidence_score": confidence,
            "scope_count": len(contributing_docs),
            "contributing_docs": contributing_docs,
            "calculation_explanation": explanation,
        }

    sev_score = sev_map[result.validation_status]
    impact_score = cat_map.get(result.validation_category, policy.default_category_impact)
    scope_score = min(policy.scope_max_weight, policy.scope_per_doc_weight * len(contributing_docs))
    rec_score = min(policy.recurrence_max_weight, policy.recurrence_step_weight * max(0, recurrence_count - 1))

    if review_status in {"OPEN", "REOPENED", "REQUIRES_CORRECTION", None}:
        review_mod = 10.0
    elif review_status in {"UNDER_REVIEW", "DEFERRED"}:
        review_mod = 5.0
    elif review_status == "DECISION_RECORDED":
        review_mod = 2.0
    else:  # RESOLVED
        review_mod = 0.0

    total_score = round(sev_score + impact_score + scope_score + rec_score + review_mod, 2)

    if total_score >= policy.critical_threshold:
        level = RiskPriority.CRITICAL.value
    elif total_score >= policy.high_threshold:
        level = RiskPriority.HIGH.value
    elif total_score >= policy.moderate_threshold:
        level = RiskPriority.MODERATE.value
    else:
        level = RiskPriority.LOW.value

    explanation = {
        "risk_model_version": policy.model_version,
        "is_provisional_heuristic": True,
        "disclaimer": PROVISIONAL_DISCLAIMER,
        "inputs": {
            "rule_id": result.rule_id,
            "rule_version": result.rule_version,
            "validation_status": result.validation_status,
            "validation_category": result.validation_category,
            "review_status": review_status,
            "recurrence_count": recurrence_count,
            "scope_document_count": len(contributing_docs),
        },
        "applied_weights": {
            "severity_score": sev_score,
            "impact_score": impact_score,
            "scope_score": scope_score,
            "recurrence_score": rec_score,
            "review_modifier": review_mod,
        },
        "calculation_steps": [
            f"severity({result.validation_status}) = {sev_score}",
            f"impact({result.validation_category}) = {impact_score}",
            f"scope({len(contributing_docs)} docs) = {scope_score}",
            f"recurrence({recurrence_count}) = {rec_score}",
            f"review_modifier({review_status or 'NONE'}) = {review_mod}",
            f"total_score = {total_score}",
        ],
        "missing_inputs": missing_inputs,
        "confidence": confidence,
        "final_score": total_score,
        "final_level": level,
        "limitations": [
            "Confidence is tracked separately and does not alter engineering severity.",
            "Provisional operational weights; not an official engineering safety rating.",
        ],
    }

    return {
        "risk_score": total_score,
        "risk_level": level,
        "severity_score": sev_score,
        "impact_score": impact_score,
        "recurrence_count": recurrence_count,
        "confidence_score": confidence,
        "scope_count": len(contributing_docs),
        "contributing_docs": contributing_docs,
        "calculation_explanation": explanation,
    }
