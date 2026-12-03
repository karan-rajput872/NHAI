"""Build structured evidence records from persisted validation results and extracted entities."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.validation_result import ValidationResultRecord
from app.observations.base import EvidenceCandidate


def build_evidences_for_validation(
    db: Session,
    val_result: ValidationResultRecord,
    primary_doc_name: str,
) -> tuple[list[EvidenceCandidate], str]:
    """Construct EvidenceCandidate items from real persisted references without fabrication."""
    raw_refs: list[dict] = list(val_result.source_references or [])
    if not raw_refs:
        missing = EvidenceCandidate(
            validation_result_id=val_result.id,
            source_entity_id=None,
            document_id=val_result.document_id,
            document_name=primary_doc_name,
            page_number=None,
            source_table_id=None,
            source_row_index=None,
            evidence_type="missing_evidence",
            field_name="source_references",
            raw_value=val_result.observed_value or "Not recorded",
            normalized_value=None,
            normalized_unit=None,
            source_text="No source entity references were recorded for this validation result.",
            extraction_method="validation_output",
            extraction_confidence=0.0,
            evidence_role="SUPPORTING",
        )
        return [missing], "incomplete"

    entity_ids = [r.get("entity_id") for r in raw_refs if r.get("entity_id")]
    doc_ids = {r.get("document_id") or val_result.document_id for r in raw_refs}

    entities_by_id: dict[str, ExtractedEntityRecord] = {}
    if entity_ids:
        rows = (
            db.execute(
                select(ExtractedEntityRecord).where(
                    ExtractedEntityRecord.id.in_(entity_ids)
                )
            )
            .scalars()
            .all()
        )
        entities_by_id = {e.id: e for e in rows}

    docs_by_id: dict[str, str] = {val_result.document_id: primary_doc_name}
    if doc_ids:
        doc_rows = db.execute(
            select(DocumentRecord.id, DocumentRecord.original_filename).where(
                DocumentRecord.id.in_(list(doc_ids))
            )
        ).all()
        for did, dname in doc_rows:
            docs_by_id[did] = dname

    evidences: list[EvidenceCandidate] = []
    incomplete = False

    for ref in raw_refs:
        eid = ref.get("entity_id")
        ent = entities_by_id.get(eid) if eid else None
        did = (ent.document_id if ent else None) or ref.get("document_id") or val_result.document_id
        dname = docs_by_id.get(did, primary_doc_name)

        page_num = ent.page_number if ent else ref.get("page_number")
        tbl_id = ent.source_table_id if ent else ref.get("source_table_id")
        row_idx = ent.source_row_index if ent else ref.get("source_row_index")
        field_name = (ent.field_name if ent else None) or ref.get("field_name") or "unknown"
        raw_val = (ent.raw_value if ent else None) or ref.get("raw_value") or ""
        norm_val = ent.normalized_value if ent else ref.get("normalized_value")
        norm_unit = ent.normalized_unit if ent else ref.get("normalized_unit")
        src_text = (ent.source_text if ent else None) or ref.get("source_text") or raw_val
        method = ent.extraction_method if ent else "validation_source_reference"
        conf = float(ent.confidence) if ent else 0.5
        ev_type = "table_extraction" if tbl_id else "text_extraction"

        if page_num is None or not src_text:
            incomplete = True

        if val_result.rule_id == "VAL-REQ-001":
            role = "REQUIREMENT"
        elif val_result.validation_status == "FAIL":
            role = "CONTRADICTING"
        elif val_result.validation_status == "REVIEW_REQUIRED":
            role = "OBSERVED"
        else:
            role = "SUPPORTING"

        evidences.append(
            EvidenceCandidate(
                validation_result_id=val_result.id,
                source_entity_id=ent.id if ent else eid,
                document_id=did,
                document_name=dname,
                page_number=page_num,
                source_table_id=tbl_id,
                source_row_index=row_idx,
                evidence_type=ev_type,
                field_name=field_name,
                raw_value=raw_val,
                normalized_value=norm_val,
                normalized_unit=norm_unit,
                source_text=src_text,
                extraction_method=method,
                extraction_confidence=conf,
                evidence_role=role,
            )
        )

    completeness = "incomplete" if incomplete else "complete"
    return evidences, completeness
