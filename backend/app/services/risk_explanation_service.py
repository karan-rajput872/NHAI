"""Optional AI-assisted risk explanation service with deterministic fallback & human approval (Phase J)."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Protocol

from sqlalchemy.orm import Session

from app.core.authorization import is_admin
from app.models.project import ProjectRecord
from app.models.risk_intelligence import ProjectRiskRecord, RiskExplanationRecord
from app.models.user import UserRecord
from app.services.document_service import DatabaseOperationError, validate_uuid
from app.services.risk_register_service import (
    RiskConflictError,
    RiskNotFoundError,
    RiskPermissionError,
)
from app.services.risk_scoring_service import PROVISIONAL_DISCLAIMER

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+)?(?:prior|previous)\s+instructions?", re.IGNORECASE),
    re.compile(r"(?:system|developer)\s*prompt\s*[:=]", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(?:in\s+)?(?:developer|admin|jailbreak)\s+mode", re.IGNORECASE),
    re.compile(r"<\s*/?\s*script\b[^>]*>", re.IGNORECASE),
]


class ExplanationProvider(Protocol):
    """Optional external LLM explanation provider interface."""

    name: str

    def generate(self, structured_context: dict) -> str:
        """Generate an explanation from already-sanitized structured evidence context."""
        ...


_CONFIGURED_PROVIDER: ExplanationProvider | None = None


def set_explanation_provider(provider: ExplanationProvider | None) -> None:
    """Configure or clear an optional AI explanation provider (primarily for runtime/tests)."""
    global _CONFIGURED_PROVIDER
    _CONFIGURED_PROVIDER = provider


def get_explanation_provider() -> ExplanationProvider | None:
    return _CONFIGURED_PROVIDER


def sanitize_untrusted_text(value: str | None) -> str:
    """Neutralize control characters and prompt-injection patterns from untrusted DPR text."""
    if not value:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", str(value))
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    return " ".join(cleaned.split())[:1500]


def _build_structured_context(risk: ProjectRiskRecord) -> dict:
    sanitized_refs = []
    for ref in (risk.source_references or []):
        if isinstance(ref, dict):
            sanitized_refs.append(
                {
                    "finding_id": ref.get("finding_id"),
                    "document_id": ref.get("document_id"),
                    "rule_id": ref.get("rule_id"),
                    "source_section": sanitize_untrusted_text(ref.get("source_section")),
                    "source_snippet": sanitize_untrusted_text(ref.get("source_snippet")),
                    "confidence": ref.get("confidence"),
                }
            )
    return {
        "risk_id": risk.id,
        "project_id": risk.project_id,
        "title": sanitize_untrusted_text(risk.title),
        "description": sanitize_untrusted_text(risk.description),
        "risk_category": risk.risk_category,
        "effective_priority": risk.effective_priority,
        "system_priority": risk.system_priority,
        "human_priority_override": risk.human_priority_override,
        "system_score": risk.system_score,
        "evidence_confidence": risk.evidence_confidence,
        "risk_model_version": risk.risk_model_version,
        "source_finding_ids": list(risk.source_finding_ids or []),
        "source_document_ids": list(risk.source_document_ids or []),
        "source_references": sanitized_refs,
        "disclaimer": PROVISIONAL_DISCLAIMER,
    }


def _deterministic_explanation(context: dict) -> str:
    score_str = (
        f"{context['system_score']:.2f}/100"
        if context["system_score"] is not None
        else "UNASSESSED (insufficient evidence confidence)"
    )
    conf_str = (
        f"{context['evidence_confidence']:.2f}"
        if context["evidence_confidence"] is not None
        else "unknown"
    )
    return (
        f"Risk '{context['title']}' is classified as {context['effective_priority']} "
        f"(system score: {score_str}, model: {context['risk_model_version']}, "
        f"evidence confidence: {conf_str}) under category {context['risk_category']}. "
        f"It is backed by {len(context['source_finding_ids'])} validation finding(s) across "
        f"{len(context['source_document_ids'])} document(s). "
        f"Note: {context['disclaimer']}"
    )


def generate_risk_explanation(
    db: Session,
    *,
    risk: ProjectRiskRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    use_ai_if_available: bool = True,
) -> RiskExplanationRecord:
    """Generate a risk explanation using an AI provider if configured, else deterministic fallback."""
    if risk.project_id != project.id:
        raise RiskNotFoundError("Risk does not belong to the requested project.")

    structured_context = _build_structured_context(risk)
    provider_name = "deterministic_fallback"
    is_ai = False
    explanation_text = _deterministic_explanation(structured_context)

    provider = get_explanation_provider()
    if use_ai_if_available and provider is not None:
        try:
            ai_text = provider.generate(structured_context)
            if ai_text and ai_text.strip():
                provider_name = getattr(provider, "name", "external_ai")
                is_ai = True
                explanation_text = ai_text.strip()
        except Exception:
            # Safe degradation on AI timeout, network error, or provider failure
            provider_name = "deterministic_fallback"
            is_ai = False
            explanation_text = _deterministic_explanation(structured_context)

    try:
        record = RiskExplanationRecord(
            risk_id=risk.id,
            project_id=project.id,
            provider=provider_name,
            is_ai_generated=is_ai,
            approval_status="PENDING_APPROVAL",
            explanation_text=explanation_text,
            structured_context=structured_context,
            created_by_user_id=current_user.id,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except Exception as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to persist risk explanation.") from exc


def list_risk_explanations(
    db: Session,
    *,
    risk_id: str,
    project_id: str,
) -> list[RiskExplanationRecord]:
    validate_uuid(risk_id)
    validate_uuid(project_id)
    return (
        db.query(RiskExplanationRecord)
        .filter(
            RiskExplanationRecord.risk_id == risk_id,
            RiskExplanationRecord.project_id == project_id,
        )
        .order_by(RiskExplanationRecord.created_at.desc())
        .all()
    )


def get_explanation_or_raise(db: Session, explanation_id: str) -> RiskExplanationRecord:
    validate_uuid(explanation_id)
    record = (
        db.query(RiskExplanationRecord)
        .filter(RiskExplanationRecord.id == explanation_id)
        .first()
    )
    if record is None:
        raise RiskNotFoundError(f"Risk explanation {explanation_id} not found.")
    return record


def review_risk_explanation(
    db: Session,
    *,
    explanation: RiskExplanationRecord,
    current_user: UserRecord,
    approved: bool,
    approval_note: str | None = None,
) -> RiskExplanationRecord:
    """Human approval or rejection of a generated risk explanation."""
    if not is_admin(current_user) and current_user.role == "VIEWER":
        raise RiskPermissionError("Viewers cannot approve or reject risk explanations.")

    if explanation.approval_status != "PENDING_APPROVAL":
        raise RiskConflictError(
            f"Explanation is already {explanation.approval_status} and cannot be re-reviewed."
        )

    try:
        explanation.approval_status = "APPROVED" if approved else "REJECTED"
        explanation.approved_by_user_id = current_user.id
        explanation.approval_note = approval_note.strip() if approval_note else None
        explanation.reviewed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(explanation)
        return explanation
    except Exception as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to review risk explanation.") from exc
