"""Conservative cross-document risk correlation service (Phase J)."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.project import ProjectRecord
from app.models.risk_intelligence import ProjectRiskRecord, RiskCorrelationGroupRecord
from app.models.validation_result import ValidationResultRecord
from app.services.document_service import DatabaseOperationError, validate_uuid
from app.services.risk_register_service import RiskNotFoundError

CORRELATION_ALGORITHM_VERSION = "1.0.0-conservative"

_BOQ_ITEM_RE = re.compile(r"\b(?:BOQ|ITEM)\s*[-:#]?\s*([A-Z]*\d+[A-Z0-9./-]*)", re.IGNORECASE)
_CHAINAGE_RE = re.compile(r"\b(?:CH|KM)\s*[:.]?\s*(\d+(?:\+\d{1,3}|\.\d+)?)", re.IGNORECASE)
_STRUCTURE_ID_RE = re.compile(r"\b((?!BOQ[-/]\d)(?!NH[-/]\d)[A-Z]{2,5}[-/]\d+)\b")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _extract_candidate_keys(
    risk: ProjectRiskRecord,
    finding: ValidationResultRecord | None,
) -> dict[str, list[str]]:
    """Extract conservative matching dimensions without speculative fuzzy merging."""
    text_parts = [
        risk.title or "",
        risk.description or "",
    ]
    if finding is not None:
        text_parts.extend([
            finding.summary or "",
            finding.explanation or "",
        ])
        for ref in (finding.source_references or []):
            if isinstance(ref, dict):
                text_parts.append(str(ref.get("snippet") or ref.get("section") or ""))
    combined_text = " ".join(part for part in text_parts if part)

    structures = sorted({m.group(1).upper() for m in _STRUCTURE_ID_RE.finditer(combined_text)})

    boq_items = sorted({m.group(1).upper() for m in _BOQ_ITEM_RE.finditer(combined_text)})
    chainages = sorted({m.group(1).upper() for m in _CHAINAGE_RE.finditer(combined_text)})
    rule_ids = sorted(
        {
            str(ref.get("rule_id")).strip().upper()
            for ref in (risk.source_references or [])
            if isinstance(ref, dict) and ref.get("rule_id")
        }
    )
    if finding is not None and finding.rule_id:
        rule_ids = sorted(set(rule_ids) | {finding.rule_id.strip().upper()})

    return {
        "structures": sorted(set(structures)),
        "boq_items": boq_items,
        "chainages": chainages,
        "rule_ids": rule_ids,
    }


def _make_correlation_key(project_id: str, label: str) -> str:
    digest = hashlib.sha256(f"{project_id}:{label}".encode("utf-8")).hexdigest()[:16]
    return f"corr-{digest}"


def correlate_project_risks(
    db: Session,
    *,
    project: ProjectRecord,
) -> list[RiskCorrelationGroupRecord]:
    """Conservatively group related risks across documents within a single project.

    Never auto-merges ambiguous candidates and never crosses project boundaries.
    """
    try:
        risks = (
            db.query(ProjectRiskRecord)
            .filter(ProjectRiskRecord.project_id == project.id)
            .order_by(ProjectRiskRecord.first_detected_at.asc(), ProjectRiskRecord.id.asc())
            .all()
        )
        finding_ids = [r.validation_result_id for r in risks if r.validation_result_id]
        findings_by_id: dict[str, ValidationResultRecord] = {}
        if finding_ids:
            findings = (
                db.query(ValidationResultRecord)
                .filter(
                    ValidationResultRecord.id.in_(finding_ids),
                    ValidationResultRecord.project_id == project.id,
                )
                .all()
            )
            findings_by_id = {f.id: f for f in findings}

        # Clear existing correlation groups for this project and recompute deterministically
        db.query(RiskCorrelationGroupRecord).filter(
            RiskCorrelationGroupRecord.project_id == project.id
        ).delete(synchronize_session=False)

        if not risks:
            db.commit()
            return []

        now = _utc_now()
        buckets: dict[str, list[tuple[ProjectRiskRecord, dict[str, list[str]]]]] = defaultdict(list)
        ambiguous_risks: list[tuple[ProjectRiskRecord, dict[str, list[str]]]] = []

        for risk in risks:
            finding = findings_by_id.get(risk.validation_result_id or "")
            dims = _extract_candidate_keys(risk, finding)
            strong_keys = (
                [f"STRUCT:{s}" for s in dims["structures"]]
                + [f"BOQ:{b}" for b in dims["boq_items"]]
            )
            if len(strong_keys) > 1:
                ambiguous_risks.append((risk, dims))
            elif len(strong_keys) == 1:
                buckets[f"STRONG|{strong_keys[0]}"].append((risk, dims))
            elif dims["chainages"]:
                buckets[f"CHAINAGE|{dims['chainages'][0]}|{risk.risk_category}"].append((risk, dims))
            elif dims["rule_ids"]:
                buckets[f"RULE|{dims['rule_ids'][0]}|{risk.risk_category}"].append((risk, dims))
            else:
                buckets[f"ISOLATED|{risk.id}"].append((risk, dims))

        created_groups: list[RiskCorrelationGroupRecord] = []

        # 1. Ambiguous candidates: keep explicitly marked AMBIGUOUS_MATCH, never merged
        if ambiguous_risks:
            for risk, dims in ambiguous_risks:
                group = RiskCorrelationGroupRecord(
                    project_id=project.id,
                    correlation_key=_make_correlation_key(project.id, f"AMBIGUOUS:{risk.id}"),
                    match_classification="AMBIGUOUS_MATCH",
                    algorithm_version=CORRELATION_ALGORITHM_VERSION,
                    confidence=0.35,
                    matching_dimensions=["multiple_candidate_identifiers"],
                    matching_rationale=(
                        "Multiple candidate structure/BOQ identifiers detected "
                        f"(structures={dims['structures']}, boq_items={dims['boq_items']}); "
                        "kept separate under conservative non-merging policy."
                    ),
                    related_risk_ids=[risk.id],
                    related_finding_ids=list(risk.source_finding_ids or []),
                    source_document_ids=list(risk.source_document_ids or []),
                    first_observed_at=now,
                    last_observed_at=now,
                )
                db.add(group)
                created_groups.append(group)

        # 2. Grouped buckets
        for bucket_key, items in sorted(buckets.items()):
            risk_ids = [r.id for r, _ in items]
            finding_id_set = sorted(
                {fid for r, _ in items for fid in (r.source_finding_ids or [])}
            )
            doc_id_set = sorted(
                {did for r, _ in items for did in (r.source_document_ids or [])}
            )
            kind = bucket_key.split("|", 1)[0]

            if len(items) == 1 and len(doc_id_set) <= 1:
                classification = "NO_MATCH"
                confidence = 0.0
                dimensions = []
                rationale = "Single-document risk with no cross-document corroboration."
            elif kind == "STRONG" and len(doc_id_set) >= 2:
                classification = "CONFIDENT_MATCH"
                confidence = 0.9
                dimensions = ["explicit_identifier", "cross_document"]
                rationale = (
                    f"Matched across {len(doc_id_set)} documents on explicit identifier "
                    f"({bucket_key.split('|', 1)[1]})."
                )
            elif kind == "STRONG":
                classification = "POSSIBLE_MATCH"
                confidence = 0.7
                dimensions = ["explicit_identifier", "same_document_multiple_findings"]
                rationale = (
                    f"Matched {len(items)} risks on explicit identifier "
                    f"({bucket_key.split('|', 1)[1]}) within {len(doc_id_set)} document(s)."
                )
            elif len(doc_id_set) >= 2:
                classification = "POSSIBLE_MATCH"
                confidence = 0.6
                dimensions = [kind.lower(), "risk_category", "cross_document"]
                rationale = (
                    f"Potential cross-document correlation across {len(doc_id_set)} documents "
                    f"on {bucket_key}; requires engineer verification."
                )
            else:
                classification = "NO_MATCH"
                confidence = 0.2
                dimensions = [kind.lower()]
                rationale = "Insufficient cross-document evidence for confident correlation."

            group = RiskCorrelationGroupRecord(
                project_id=project.id,
                correlation_key=_make_correlation_key(project.id, bucket_key),
                match_classification=classification,
                algorithm_version=CORRELATION_ALGORITHM_VERSION,
                confidence=confidence,
                matching_dimensions=dimensions,
                matching_rationale=rationale,
                related_risk_ids=risk_ids,
                related_finding_ids=finding_id_set,
                source_document_ids=doc_id_set,
                first_observed_at=now,
                last_observed_at=now,
            )
            db.add(group)
            created_groups.append(group)

        db.commit()
        for group in created_groups:
            db.refresh(group)
        return created_groups
    except Exception as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to correlate project risks.") from exc


def list_project_correlations(
    db: Session,
    *,
    project_id: str,
    match_classification: str | None = None,
) -> list[RiskCorrelationGroupRecord]:
    validate_uuid(project_id)
    query = db.query(RiskCorrelationGroupRecord).filter(
        RiskCorrelationGroupRecord.project_id == project_id
    )
    if match_classification:
        query = query.filter(
            RiskCorrelationGroupRecord.match_classification == match_classification.strip().upper()
        )
    return query.order_by(
        RiskCorrelationGroupRecord.confidence.desc(),
        RiskCorrelationGroupRecord.id.asc(),
    ).all()


def get_correlation_group(
    db: Session,
    *,
    project_id: str,
    group_id: str,
) -> RiskCorrelationGroupRecord:
    validate_uuid(project_id)
    validate_uuid(group_id)
    group = (
        db.query(RiskCorrelationGroupRecord)
        .filter(
            RiskCorrelationGroupRecord.id == group_id,
            RiskCorrelationGroupRecord.project_id == project_id,
        )
        .first()
    )
    if group is None:
        raise RiskNotFoundError(f"Correlation group {group_id} not found.")
    return group
