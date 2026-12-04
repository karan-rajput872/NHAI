"""Shared extraction-quality and confidence policy for deterministic Stage 4 validation."""

from dataclasses import dataclass, field

from app.models.extracted_entity import ExtractedEntityRecord

UNCERTAIN_STATUSES = {"ambiguous", "partial", "needs_ocr", "error"}


@dataclass
class ConfidenceAssessment:
    """Summary of entity extraction reliability for a validation finding."""

    reliable_entity_ids: list[str] = field(default_factory=list)
    uncertain_entity_ids: list[str] = field(default_factory=list)
    ocr_derived_entity_ids: list[str] = field(default_factory=list)
    min_confidence: float | None = None
    has_uncertain_inputs: bool = False
    downgrade_fail_to_review: bool = False
    reason: str | None = None

    def to_dict(self) -> dict:
        return {
            "reliable_count": len(self.reliable_entity_ids),
            "uncertain_count": len(self.uncertain_entity_ids),
            "uncertain_entity_ids": self.uncertain_entity_ids,
            "ocr_derived_count": len(self.ocr_derived_entity_ids),
            "min_confidence": self.min_confidence,
            "downgraded_to_review": self.downgrade_fail_to_review,
            "policy_reason": self.reason,
        }


def assess_finding_confidence(
    source_entity_ids: list[str],
    entities_by_id: dict[str, ExtractedEntityRecord],
    *,
    rule_kind: str,
    validation_status: str,
    min_confidence: float = 0.65,
) -> ConfidenceAssessment:
    """
    Evaluate whether a finding's supporting entities are sufficiently reliable.
    Prevents low-confidence OCR or ambiguous/partial entities from producing a
    definitive FAIL without independent reliable evidence.
    """
    if not source_entity_ids:
        return ConfidenceAssessment()

    reliable_ids: list[str] = []
    uncertain_ids: list[str] = []
    ocr_ids: list[str] = []
    confs: list[float] = []

    for eid in source_entity_ids:
        ent = entities_by_id.get(eid)
        if ent is None:
            continue
        conf = float(ent.confidence)
        confs.append(conf)
        attrs = ent.attributes or {}
        if attrs.get("ocr_derived") or "ocr" in (ent.extraction_method or "").lower():
            ocr_ids.append(eid)

        if ent.extraction_status in UNCERTAIN_STATUSES or conf < min_confidence:
            uncertain_ids.append(eid)
        else:
            reliable_ids.append(eid)

    min_conf = round(min(confs), 4) if confs else None
    has_uncertain = len(uncertain_ids) > 0

    downgrade = False
    reason = None
    if validation_status == "FAIL" and has_uncertain:
        # Cross-source discrepancy rules require at least 2 independent reliable entities
        # to sustain a definitive FAIL; single-entity rules require the entity itself to be reliable.
        if rule_kind == "CONSISTENCY":
            if len(reliable_ids) < 2:
                downgrade = True
        else:
            if len(reliable_ids) < 1:
                downgrade = True

        if downgrade:
            reason = (
                f"Downgraded FAIL to REVIEW_REQUIRED: {len(uncertain_ids)} supporting entity(s) "
                f"have uncertain status or confidence below {min_confidence:.2f}"
                + (" (includes OCR-derived text)." if ocr_ids else ".")
            )

    return ConfidenceAssessment(
        reliable_entity_ids=reliable_ids,
        uncertain_entity_ids=uncertain_ids,
        ocr_derived_entity_ids=ocr_ids,
        min_confidence=min_conf,
        has_uncertain_inputs=has_uncertain,
        downgrade_fail_to_review=downgrade,
        reason=reason,
    )
