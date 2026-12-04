"""Stage 4 tests for validation rules, matching, persistence, traceability, and APIs."""

from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.schemas.validation import ExplicitRequirementInput, ValidationRunRequest
from app.validation.base import ValidationContext, ValidationRule
from app.validation.boq_rules import BOQArithmeticRule, BOQConsistencyRule
from app.validation.chainage_rules import (
    ChainageRangeConsistencyRule,
    StructureChainageConsistencyRule,
)
from app.validation.cost_rules import CostEstimateConsistencyRule
from app.validation.geometry_rules import RoadGeometryConsistencyRule
from app.validation.pavement_rules import PavementThicknessConsistencyRule
from app.validation.registry import RuleRegistry
from app.validation.requirement_rules import ExplicitEngineeringRequirementRule
from app.validation.structure_rules import StructureDimensionConsistencyRule


def _ent(
    doc_id: str = "doc-1",
    ent_id: str = "ent-1",
    entity_type: str = "road_geometry",
    entity_subtype: str | None = None,
    field_name: str = "carriageway_width",
    raw_value: str = "7.0 m",
    normalized_value: str | None = "7",
    normalized_unit: str | None = "metres",
    page_number: int = 1,
    attributes: dict | None = None,
    extraction_status: str = "extracted",
    source_table_id: str | None = None,
    source_row_index: int | None = None,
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
        page_number=page_number,
        source_table_id=source_table_id,
        source_row_index=source_row_index,
        source_text=raw_value,
        extraction_method="test_fixture",
        confidence=0.9,
        extraction_status=extraction_status,
    )


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "stage4_test.db"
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
    client = TestClient(app)
    return client, engine, SessionFactory


def test_chainage_and_structure_rules() -> None:
    ctx = ValidationContext(primary_document_id="doc-1", compared_document_ids=["doc-1"])

    # Matching chainage range -> PASS
    ch_rule = ChainageRangeConsistencyRule()
    assert ch_rule.evaluate([], ctx)[0].validation_status == "NOT_EVALUATED"
    r1 = _ent(ent_id="c1", entity_type="chainage", entity_subtype="chainage_range", field_name="chainage_range", raw_value="0+000 to 12+500", attributes={"start_m": 0, "end_m": 12500})
    r2 = _ent(ent_id="c2", entity_type="chainage", entity_subtype="chainage_range", field_name="chainage_range", raw_value="0+000 to 12+500", page_number=5, attributes={"start_m": 0, "end_m": 12500})
    assert ch_rule.evaluate([r1, r2], ctx)[0].validation_status == "PASS"

    # Structure chainage: matched by identifier with conflict -> FAIL; unlabelled -> REVIEW_REQUIRED
    sc_rule = StructureChainageConsistencyRule()
    s1 = _ent(ent_id="s1", entity_type="structure", entity_subtype="culvert", field_name="highway_structure", raw_value="Culvert No. 1 at Ch. 12+500", attributes={"identifier": "NO.1", "chainage_m": "12500"})
    s2 = _ent(ent_id="s2", entity_type="structure", entity_subtype="culvert", field_name="highway_structure", raw_value="Culvert No. 1 at Ch. 12+800", page_number=4, attributes={"identifier": "NO.1", "chainage_m": "12800"})
    fail_res = sc_rule.evaluate([s1, s2], ctx)
    assert fail_res[0].validation_status == "FAIL"
    assert fail_res[0].difference == "300 m"

    u1 = _ent(ent_id="u1", entity_type="structure", entity_subtype="culvert", field_name="highway_structure", raw_value="Culvert at Ch. 1+000", attributes={"chainage_m": "1000"})
    u2 = _ent(ent_id="u2", entity_type="structure", entity_subtype="culvert", field_name="highway_structure", raw_value="Culvert at Ch. 2+000", attributes={"chainage_m": "2000"})
    assert sc_rule.evaluate([u1, u2], ctx)[0].validation_status == "REVIEW_REQUIRED"

    # Structure dimensions: matched conflict -> FAIL
    sd_rule = StructureDimensionConsistencyRule()
    d1 = _ent(ent_id="d1", entity_type="structure", entity_subtype="major_bridge", field_name="highway_structure", raw_value="Major Bridge MJB-1 Span 3 x 30 m", attributes={"identifier": "MJB-1", "span": "3 x 30 m"})
    d2 = _ent(ent_id="d2", entity_type="structure", entity_subtype="major_bridge", field_name="highway_structure", raw_value="Major Bridge MJB-1 Span 2 x 25 m", attributes={"identifier": "MJB-1", "span": "2 x 25 m"})
    assert sd_rule.evaluate([d1, d2], ctx)[0].validation_status == "FAIL"


def test_geometry_and_pavement_rules() -> None:
    ctx = ValidationContext(primary_document_id="doc-1", compared_document_ids=["doc-1"])

    # Geometry: compatible units (1.5 m == 1500 mm) -> PASS; conflicting -> FAIL; unknown unit -> REVIEW_REQUIRED
    geo_rule = RoadGeometryConsistencyRule()
    g1 = _ent(ent_id="g1", field_name="shoulder_width", raw_value="1.5 m", normalized_value="1.5", normalized_unit="metres")
    g2 = _ent(ent_id="g2", field_name="shoulder_width", raw_value="1500 mm", normalized_value="1500", normalized_unit="millimetres", page_number=3)
    assert geo_rule.evaluate([g1, g2], ctx)[0].validation_status == "PASS"

    g3 = _ent(ent_id="g3", field_name="carriageway_width", raw_value="7.0 m", normalized_value="7", normalized_unit="metres")
    g4 = _ent(ent_id="g4", field_name="carriageway_width", raw_value="7.5 m", normalized_value="7.5", normalized_unit="metres")
    assert geo_rule.evaluate([g3, g4], ctx)[0].validation_status == "FAIL"

    g5 = _ent(ent_id="g5", field_name="median_width", raw_value="1.2 ?", normalized_value=None, normalized_unit=None, extraction_status="ambiguous")
    assert geo_rule.evaluate([g5], ctx)[0].validation_status == "REVIEW_REQUIRED"

    # Pavement: conflicting DBM 50 mm vs 75 mm -> FAIL; distinct chainage -> REVIEW_REQUIRED
    pav_rule = PavementThicknessConsistencyRule()
    assert pav_rule.evaluate([], ctx)[0].validation_status == "NOT_EVALUATED"
    p1 = _ent(ent_id="p1", entity_type="pavement_design", field_name="dbm_thickness", raw_value="DBM 50 mm", normalized_value="50", normalized_unit="millimetres", attributes={"layer_name": "DBM"})
    p2 = _ent(ent_id="p2", entity_type="pavement_design", field_name="dbm_thickness", raw_value="DBM 75 mm", normalized_value="75", normalized_unit="millimetres", attributes={"layer_name": "DBM"})
    p_fail = pav_rule.evaluate([p1, p2], ctx)[0]
    assert p_fail.validation_status == "FAIL"
    assert p_fail.difference == "25 mm"

    p3 = _ent(ent_id="p3", entity_type="pavement_design", field_name="wmm_thickness", raw_value="WMM 250 mm", normalized_value="250", normalized_unit="millimetres", attributes={"layer_name": "WMM", "chainage": "0+000-10+000"})
    p4 = _ent(ent_id="p4", entity_type="pavement_design", field_name="wmm_thickness", raw_value="WMM 200 mm", normalized_value="200", normalized_unit="millimetres", attributes={"layer_name": "WMM", "chainage": "10+000-20+000"})
    assert pav_rule.evaluate([p3, p4], ctx)[0].validation_status == "REVIEW_REQUIRED"


def test_boq_cost_and_explicit_requirement_rules() -> None:
    ctx = ValidationContext(primary_document_id="doc-1", compared_document_ids=["doc-1"])

    # BOQ arithmetic & completeness
    b_ok = _ent(ent_id="b1", entity_type="boq_schedule", field_name="boq_item", raw_value="Earthwork", attributes={"item_number": "1.01", "unit": "cum", "quantity": "10.5", "rate": "100.05", "amount": "1050.53"})
    b_bad = _ent(ent_id="b2", entity_type="boq_schedule", field_name="boq_item", raw_value="GSB", attributes={"item_number": "1.02", "unit": "cum", "quantity": "10", "rate": "100", "amount": "999"})
    b_miss = _ent(ent_id="b3", entity_type="boq_schedule", field_name="boq_item", raw_value="BC", attributes={"item_number": "1.02", "unit": "sqm", "quantity": "5", "rate": None, "amount": None})

    arith = BOQArithmeticRule().evaluate([b_ok, b_bad, b_miss], ctx)
    assert [a.validation_status for a in arith] == ["PASS", "FAIL", "REVIEW_REQUIRED"]

    comp = BOQConsistencyRule().evaluate([b_ok, b_bad, b_miss], ctx)
    assert any(c.validation_status == "FAIL" and "inconsistent units" in c.summary for c in comp)

    # Cost estimate sum
    c1 = _ent(ent_id="ce1", entity_type="cost_estimate", entity_subtype="component_cost", field_name="civil", raw_value="100.00 Crore", normalized_value="100", normalized_unit="INR_crore")
    c2 = _ent(ent_id="ce2", entity_type="cost_estimate", entity_subtype="component_cost", field_name="la", raw_value="50.00 Crore", normalized_value="50", normalized_unit="INR_crore")
    gt_ok = _ent(ent_id="gt1", entity_type="cost_estimate", entity_subtype="grand_total", field_name="grand_total", raw_value="150.00 Crore", normalized_value="150", normalized_unit="INR_crore")
    gt_bad = _ent(ent_id="gt2", entity_type="cost_estimate", entity_subtype="grand_total", field_name="grand_total", raw_value="160.00 Crore", normalized_value="160", normalized_unit="INR_crore")

    assert CostEstimateConsistencyRule().evaluate([c1, c2, gt_ok], ctx)[0].validation_status == "PASS"
    assert CostEstimateConsistencyRule().evaluate([c1, c2, gt_bad], ctx)[0].validation_status == "FAIL"

    # Explicit engineering requirement
    req_rule = ExplicitEngineeringRequirementRule()
    assert req_rule.evaluate([c1], ctx)[0].validation_status == "NOT_EVALUATED"

    ctx_req = ValidationContext(
        primary_document_id="doc-1",
        compared_document_ids=["doc-1"],
        explicit_requirements=[
            ExplicitRequirementInput(
                standard_name="Explicit Test Standard",
                clause_reference="Clause 4.2",
                version_or_year="2020",
                requirement_summary="Carriageway width must be >= 7.0 m",
                target_field="carriageway_width",
                min_value=7.0,
                expected_unit="m",
            )
        ],
    )
    gw = _ent(ent_id="gw1", field_name="carriageway_width", raw_value="7.0 m", normalized_value="7", normalized_unit="metres")
    req_pass = req_rule.evaluate([gw], ctx_req)
    assert req_pass[0].validation_status == "PASS"
    assert req_pass[0].attributes["clause_reference"] == "Clause 4.2"


def test_registry_captures_rule_exception_as_error_status() -> None:
    class BrokenRule(ValidationRule):
        rule_id = "VAL-ERR-001"
        rule_name = "Broken Rule"
        description = "Simulates unexpected failure"
        category = "geometry"
        applicable_entity_types = ()
        required_fields = ()

        def evaluate(self, entities, context):
            raise RuntimeError("Simulated boom")

    reg = RuleRegistry([BrokenRule()])
    res = reg.run_all([], ValidationContext(primary_document_id="d1", compared_document_ids=["d1"]))
    assert len(res) == 1
    assert res[0].validation_status == "ERROR"


def test_stage4_api_persistence_cross_doc_filtering_and_rollback(tmp_path: Path, monkeypatch) -> None:
    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        # Missing / invalid UUID checks
        assert client.post("/api/v1/documents/not-a-uuid/validate").status_code == 400
        assert client.post("/api/v1/documents/00000000-0000-0000-0000-000000000000/validate").status_code == 404

        doc1_id = "11111111-1111-1111-1111-111111111111"
        doc2_id = "22222222-2222-2222-2222-222222222222"
        with SessionFactory() as db:
            db.add(DocumentRecord(id=doc1_id, original_filename="vol1.pdf", storage_filename=f"{doc1_id}.pdf", document_type="report", file_size_bytes=100, mime_type="application/pdf", page_count=2, status="completed"))
            db.add(DocumentRecord(id=doc2_id, original_filename="vol2.pdf", storage_filename=f"{doc2_id}.pdf", document_type="schedule", file_size_bytes=100, mime_type="application/pdf", page_count=1, status="completed"))
            db.add(ExtractedEntityRecord(id="e1", document_id=doc1_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 50 mm", normalized_value="50", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=1, source_text="DBM 50 mm", extraction_method="regex_labeled_text", confidence=0.9))
            db.add(ExtractedEntityRecord(id="e2", document_id=doc2_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 75 mm", normalized_value="75", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=1, source_text="DBM 75 mm", extraction_method="table_header_row", confidence=0.9))
            db.commit()

        # Run cross-document validation explicitly linking doc1 + doc2
        val_res = client.post(
            f"/api/v1/documents/{doc1_id}/validate",
            json={"related_document_ids": [doc2_id]},
        )
        assert val_res.status_code == 200
        run_data = val_res.json()
        assert run_data["compared_document_ids"] == [doc1_id, doc2_id]
        assert run_data["counts_by_status"]["FAIL"] == 1

        # Repeat validation does not duplicate records
        val_res2 = client.post(
            f"/api/v1/documents/{doc1_id}/validate",
            json={"related_document_ids": [doc2_id]},
        )
        assert val_res2.status_code == 200
        assert val_res2.json()["total_results_generated"] == run_data["total_results_generated"]

        # Verify persistence across recreated client
        engine.dispose()
        client2, engine2, SessionFactory2 = _create_isolated_client(tmp_path)
        try:
            list_fail = client2.get(f"/api/v1/documents/{doc1_id}/validations?validation_status=FAIL&validation_category=pavement")
            assert list_fail.status_code == 200
            fail_items = list_fail.json()["items"]
            assert len(fail_items) == 1
            assert fail_items[0]["difference"] == "25 mm"
            assert {r["document_id"] for r in fail_items[0]["source_references"]} == {doc1_id, doc2_id}

            val_id = fail_items[0]["id"]
            detail = client2.get(f"/api/v1/documents/{doc1_id}/validations/{val_id}")
            assert detail.status_code == 200

            summary = client2.get(f"/api/v1/documents/{doc1_id}/validations/summary")
            assert summary.status_code == 200
            prev_total = summary.json()["total_results"]
            assert prev_total == run_data["total_results_generated"]

            # Simulated commit failure preserves previous successful run
            def fail_commit(_self):
                raise SQLAlchemyError("Simulated commit failure")

            monkeypatch.setattr(Session, "commit", fail_commit)
            assert client2.post(f"/api/v1/documents/{doc1_id}/validate").status_code == 500
            monkeypatch.undo()

            assert client2.get(f"/api/v1/documents/{doc1_id}/validations/summary").json()["total_results"] == prev_total

            # Deleting parent document cascades to validation_results
            assert client2.delete(f"/api/v1/documents/{doc1_id}").status_code == 200
            with SessionFactory2() as db:
                rem = db.execute(text("SELECT COUNT(*) FROM validation_results")).scalar_one()
                assert rem == 0
        finally:
            engine2.dispose()
    finally:
        engine.dispose()
