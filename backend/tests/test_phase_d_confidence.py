"""Phase D6 tests for confidence-aware validation and uncertainty downgrading."""

import io
from pathlib import Path
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pymupdf
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import ValidationContext
from app.validation.boq_rules import BOQArithmeticRule
from app.validation.chainage_rules import ChainageRangeConsistencyRule
from app.validation.geometry_rules import RoadGeometryConsistencyRule
from app.validation.registry import RuleRegistry


def _ent(
    doc_id: str,
    ent_id: str,
    entity_type: str,
    field_name: str,
    raw_value: str,
    normalized_value: str,
    normalized_unit: str,
    *,
    entity_subtype: str | None = None,
    attributes: dict | None = None,
    confidence: float = 0.9,
    extraction_status: str = "extracted",
    extraction_method: str = "regex_labeled_text",
) -> ExtractedEntityRecord:
    return ExtractedEntityRecord(
        id=ent_id,
        document_id=doc_id,
        entity_type=entity_type,
        entity_subtype=entity_subtype,
        field_name=field_name,
        raw_value=raw_value,
        normalized_value=normalized_value,
        normalized_unit=normalized_unit,
        attributes=attributes,
        page_number=1,
        source_text=raw_value,
        extraction_method=extraction_method,
        confidence=confidence,
        extraction_status=extraction_status,
    )


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "phase_d6.db"
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp"

    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return Settings(
            database_url=f"sqlite:///{db_path.as_posix()}",
            upload_storage_dir=str(upload_dir),
            temp_upload_dir=str(temp_dir),
            max_upload_size_mb=5,
        )

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    return TestClient(app), engine, SessionFactory


def test_low_confidence_ocr_conflict_downgrades_fail_to_review() -> None:
    registry = RuleRegistry([RoadGeometryConsistencyRule()])
    ctx = ValidationContext(
        primary_document_id="doc-1",
        compared_document_ids=["doc-1"],
        min_entity_confidence=0.65,
    )
    entities = [
        _ent("doc-1", "e-native", "road_geometry", "carriageway_width", "7.0 m", "7", "metres", confidence=0.90),
        _ent(
            "doc-1",
            "e-ocr",
            "road_geometry",
            "carriageway_width",
            "10.5 m",
            "10.5",
            "metres",
            attributes={"ocr_derived": True, "ocr_confidence": 0.42},
            confidence=0.42,
            extraction_method="ocr_region_text",
        ),
    ]

    results = registry.run_all(entities, ctx)
    assert len(results) == 1
    rf = results[0]
    assert rf.validation_status == "REVIEW_REQUIRED"
    trace = (rf.attributes or {}).get("evaluation_trace") or {}
    assert trace.get("evaluation_reason") == "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION"
    ca = trace.get("confidence_assessment") or {}
    assert ca.get("downgraded_to_review") is True
    assert ca.get("uncertain_entity_ids") == ["e-ocr"]
    assert ca.get("ocr_derived_count") == 1
    assert "Downgraded FAIL to REVIEW_REQUIRED" in (rf.explanation or "")


def test_ambiguous_or_partial_entity_does_not_produce_definitive_fail() -> None:
    registry = RuleRegistry([RoadGeometryConsistencyRule()])
    ctx = ValidationContext(primary_document_id="doc-1", compared_document_ids=["doc-1"])
    entities = [
        _ent("doc-1", "e-ok", "road_geometry", "design_speed", "100 kmph", "100", "km/h", confidence=0.90),
        _ent(
            "doc-1",
            "e-ambig",
            "road_geometry",
            "design_speed",
            "80 kmph",
            "80",
            "km/h",
            confidence=0.88,
            extraction_status="ambiguous",
        ),
    ]

    results = registry.run_all(entities, ctx)
    assert len(results) == 1
    assert results[0].validation_status == "REVIEW_REQUIRED"
    trace = (results[0].attributes or {}).get("evaluation_trace") or {}
    assert trace.get("confidence_assessment", {}).get("uncertain_count", 0) >= 1


def test_two_independent_reliable_entities_still_produce_fail() -> None:
    registry = RuleRegistry([RoadGeometryConsistencyRule()])
    ctx = ValidationContext(primary_document_id="doc-1", compared_document_ids=["doc-1"])
    entities = [
        _ent("doc-1", "e-1", "road_geometry", "carriageway_width", "7.0 m", "7", "metres", confidence=0.92),
        _ent("doc-1", "e-2", "road_geometry", "carriageway_width", "10.5 m", "10.5", "metres", confidence=0.89),
        _ent(
            "doc-1",
            "e-3-ocr",
            "road_geometry",
            "carriageway_width",
            "11.0 m",
            "11",
            "metres",
            attributes={"ocr_derived": True},
            confidence=0.45,
            extraction_method="ocr_region_text",
        ),
    ]

    results = registry.run_all(entities, ctx)
    assert len(results) == 1
    rf = results[0]
    assert rf.validation_status == "FAIL"
    trace = (rf.attributes or {}).get("evaluation_trace") or {}
    ca = trace.get("confidence_assessment") or {}
    assert ca.get("reliable_count") == 2
    assert ca.get("downgraded_to_review") is False


def test_single_entity_rules_downgrade_fail_when_uncertain() -> None:
    registry = RuleRegistry([BOQArithmeticRule(), ChainageRangeConsistencyRule()])
    ctx = ValidationContext(primary_document_id="doc-1", compared_document_ids=["doc-1"])
    entities = [
        _ent(
            "doc-1",
            "e-boq-ocr",
            "boq_schedule",
            "boq_item",
            "BOQ Item 1: 10 x 500 = 9999",
            "9999",
            "inr",
            attributes={"item_no": "1.01", "quantity": 10.0, "rate": 500.0, "amount": 9999.0, "ocr_derived": True},
            confidence=0.48,
            extraction_method="ocr_table",
        ),
        _ent(
            "doc-1",
            "e-ch-partial",
            "chainage",
            "chainage_range",
            "Km 25+000 to Km 10+000",
            "15000",
            "metres",
            entity_subtype="chainage_range",
            attributes={"start_m": 25000, "end_m": 10000},
            confidence=0.85,
            extraction_status="partial",
        ),
    ]

    results = registry.run_all(entities, ctx)
    by_rule = {r.rule_id: r for r in results}
    assert by_rule["VAL-BOQ-002"].validation_status == "REVIEW_REQUIRED"
    boq_trace = (by_rule["VAL-BOQ-002"].attributes or {}).get("evaluation_trace") or {}
    assert boq_trace.get("evaluation_reason") == "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION"
    assert by_rule["VAL-CH-001"].validation_status == "REVIEW_REQUIRED"
    ch_trace = (by_rule["VAL-CH-001"].attributes or {}).get("evaluation_trace") or {}
    assert ch_trace.get("evaluation_reason") == "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION"


def test_confidence_assessment_persists_and_surfaces_in_reports(tmp_path: Path) -> None:
    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        doc_id = "d6000000-0000-0000-0000-000000000001"
        with SessionFactory() as db:
            db.add(
                DocumentRecord(
                    id=doc_id,
                    original_filename="D6_Confidence_Report.pdf",
                    storage_filename=f"{doc_id}.pdf",
                    document_type="report",
                    file_size_bytes=1024,
                    mime_type="application/pdf",
                    page_count=2,
                    table_count=0,
                    status="completed",
                )
            )
            db.add(
                _ent(doc_id, "d6-e1", "road_geometry", "carriageway_width", "7.0 m", "7", "metres", confidence=0.92)
            )
            db.add(
                _ent(
                    doc_id,
                    "d6-e2",
                    "road_geometry",
                    "carriageway_width",
                    "10.5 m",
                    "10.5",
                    "metres",
                    attributes={"ocr_derived": True, "ocr_confidence": 0.40},
                    confidence=0.40,
                    extraction_method="ocr_region_text",
                )
            )
            db.commit()

        val_res = client.post(f"/api/v1/documents/{doc_id}/validate", json={})
        assert val_res.status_code == 200
        list_res = client.get(f"/api/v1/documents/{doc_id}/validations?page_size=50")
        assert list_res.status_code == 200
        items = list_res.json()["items"]
        geom = next(i for i in items if i["rule_id"] == "VAL-GEO-001")
        assert geom["validation_status"] == "REVIEW_REQUIRED"
        trace = (geom.get("attributes") or {}).get("evaluation_trace") or {}
        assert trace.get("evaluation_reason") == "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION"
        assert trace.get("confidence_assessment", {}).get("downgraded_to_review") is True

        # PDF report includes REVIEW_REQUIRED and LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION reason
        pdf_res = client.get(f"/api/v1/documents/{doc_id}/reports/pdf")
        assert pdf_res.status_code == 200
        pdf_doc = pymupdf.open(stream=pdf_res.content, filetype="pdf")
        pdf_text = " ".join(" ".join(p.get_text() for p in pdf_doc).split())
        pdf_doc.close()
        compact_pdf = pdf_text.replace(" ", "")
        assert "REVIEW_REQUIRED" in compact_pdf
        assert "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION" in compact_pdf

        # DOCX report includes downgrade explanation
        docx_res = client.get(f"/api/v1/documents/{doc_id}/reports/docx")
        assert docx_res.status_code == 200
        docx_doc = DocxDocument(io.BytesIO(docx_res.content))
        docx_parts = [p.text for p in docx_doc.paragraphs]
        for tbl in docx_doc.tables:
            for row in tbl.rows:
                for cell in row.cells:
                    docx_parts.append(cell.text)
        docx_text = "\n".join(docx_parts)
        assert "REVIEW_REQUIRED" in docx_text
        assert "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION" in docx_text

        # Excel report includes LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION and explanation
        xlsx_res = client.get(f"/api/v1/documents/{doc_id}/reports/excel")
        assert xlsx_res.status_code == 200
        wb = load_workbook(io.BytesIO(xlsx_res.content), data_only=False)
        ws_val = wb["Validation_Results"]
        val_cells = [str(cell.value or "") for row in ws_val.iter_rows() for cell in row]
        joined = " | ".join(val_cells)
        assert "LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION" in joined
        assert "Downgraded FAIL to REVIEW_REQUIRED" in joined
    finally:
        engine.dispose()
