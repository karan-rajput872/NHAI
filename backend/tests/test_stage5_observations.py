"""Stage 5 tests for evidence-backed observations, severity policy, review workflow, and APIs."""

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
from app.models.validation_result import ValidationResultRecord
from app.observations.severity_classifier import classify_severity


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "stage5_test.db"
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


def test_severity_policy_rules() -> None:
    # FAIL does NOT automatically become CRITICAL
    pav_fail = classify_severity("VAL-PAV-001", "FAIL", "complete")
    assert pav_fail.severity == "MAJOR"

    # Explicit standard requirement FAIL with complete evidence -> CRITICAL
    req_fail = classify_severity("VAL-REQ-001", "FAIL", "complete")
    assert req_fail.severity == "CRITICAL"

    # Incomplete evidence downgrades FAIL to MINOR
    incomplete_fail = classify_severity("VAL-PAV-001", "FAIL", "incomplete")
    assert incomplete_fail.severity == "MINOR"

    # REVIEW_REQUIRED: BOQ -> MINOR, ambiguous/unlabelled -> ADVISORY
    assert classify_severity("VAL-BOQ-001", "REVIEW_REQUIRED", "complete").severity == "MINOR"
    assert classify_severity("VAL-CH-002", "REVIEW_REQUIRED", "complete").severity == "ADVISORY"

    # Unmapped rule defaults conservatively to ADVISORY
    unmapped = classify_severity("VAL-UNKNOWN-999", "FAIL", "complete")
    assert unmapped.severity == "ADVISORY"
    assert unmapped.requires_officer_review is True


def test_stage5_generation_evidence_cross_doc_and_filtering(tmp_path: Path) -> None:
    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        doc1_id = "11111111-1111-1111-1111-111111111111"
        doc2_id = "22222222-2222-2222-2222-222222222222"

        with SessionFactory() as db:
            db.add(DocumentRecord(id=doc1_id, original_filename="vol1_design.pdf", storage_filename=f"{doc1_id}.pdf", document_type="report", file_size_bytes=100, mime_type="application/pdf", page_count=2, status="completed"))
            db.add(DocumentRecord(id=doc2_id, original_filename="vol2_schedule.pdf", storage_filename=f"{doc2_id}.pdf", document_type="schedule", file_size_bytes=100, mime_type="application/pdf", page_count=1, status="completed"))
            db.add(ExtractedEntityRecord(id="ent-1", document_id=doc1_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 50 mm", normalized_value="50", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=2, source_text="Pavement: DBM 50 mm", extraction_method="regex_labeled_text", confidence=0.9))
            db.add(ExtractedEntityRecord(id="ent-2", document_id=doc2_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 75 mm", normalized_value="75", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=1, source_row_index=3, source_text="Schedule | DBM | 75 mm", extraction_method="table_header_row", confidence=0.88))

            # Add PASS, NOT_EVALUATED, ERROR, and missing-evidence FAIL to verify selective generation
            db.add(ValidationResultRecord(id="vr-pass", document_id=doc1_id, rule_id="VAL-GEO-001", rule_name="Geometry", validation_category="geometry", validation_status="PASS", summary="Pass", explanation="All good", source_entity_ids=[], source_references=[]))
            db.add(ValidationResultRecord(id="vr-ne", document_id=doc1_id, rule_id="VAL-COST-001", rule_name="Cost", validation_category="cost", validation_status="NOT_EVALUATED", summary="NE", explanation="No data", source_entity_ids=[], source_references=[]))
            db.add(ValidationResultRecord(id="vr-err", document_id=doc1_id, rule_id="VAL-ERR-001", rule_name="Err", validation_category="geometry", validation_status="ERROR", summary="Error", explanation="Crashed", source_entity_ids=[], source_references=[]))
            db.add(ValidationResultRecord(id="vr-miss-ev", document_id=doc1_id, rule_id="VAL-BOQ-002", rule_name="BOQ Math", validation_category="boq", validation_status="FAIL", summary="Missing refs", explanation="No refs", source_entity_ids=[], source_references=[]))
            db.commit()

        # Run Stage 4 cross-doc validation (adds FAIL for DBM 50 vs 75)
        val_res = client.post(
            f"/api/v1/documents/{doc1_id}/validate",
            json={"related_document_ids": [doc2_id]},
        )
        assert val_res.status_code == 200

        # Also re-insert a missing-evidence FAIL to test missing evidence handling alongside real cross-doc FAIL
        with SessionFactory() as db:
            db.add(ValidationResultRecord(id="vr-miss-ev-2", document_id=doc1_id, rule_id="VAL-BOQ-002", rule_name="BOQ Math", validation_category="boq", validation_status="FAIL", summary="Missing refs", explanation="No refs", source_entity_ids=[], source_references=[]))
            db.commit()

        # Generate observations
        gen1 = client.post(f"/api/v1/documents/{doc1_id}/observations/generate")
        assert gen1.status_code == 200
        gdata = gen1.json()
        assert gdata["observations_generated"] == 2  # Only DBM FAIL + missing-evidence FAIL; PASS/NOT_EVALUATED skipped
        assert gdata["counts_by_severity"]["MAJOR"] == 1
        assert gdata["counts_by_severity"]["MINOR"] == 1

        # Idempotent re-generation does not duplicate
        gen2 = client.post(f"/api/v1/documents/{doc1_id}/observations/generate")
        assert gen2.status_code == 200
        assert gen2.json()["observations_generated"] == 2

        # Filter by severity=MAJOR and inspect evidence from both documents
        list_maj = client.get(f"/api/v1/documents/{doc1_id}/observations?severity=MAJOR")
        assert list_maj.status_code == 200
        assert list_maj.json()["total_records"] == 1
        obs_id = list_maj.json()["items"][0]["id"]

        ev_res = client.get(f"/api/v1/documents/{doc1_id}/observations/{obs_id}/evidence")
        assert ev_res.status_code == 200
        evidences = ev_res.json()
        assert len(evidences) == 2
        doc_names = {e["document_name"] for e in evidences}
        assert doc_names == {"vol1_design.pdf", "vol2_schedule.pdf"}
        assert all(e["evidence_role"] == "CONTRADICTING" for e in evidences)

        # Missing evidence observation has missing_evidence placeholder
        list_min = client.get(f"/api/v1/documents/{doc1_id}/observations?severity=MINOR")
        min_obs_id = list_min.json()["items"][0]["id"]
        min_detail = client.get(f"/api/v1/documents/{doc1_id}/observations/{min_obs_id}")
        assert min_detail.status_code == 200
        assert min_detail.json()["evidences"][0]["evidence_type"] == "missing_evidence"
    finally:
        engine.dispose()


def test_stage5_review_workflow_persistence_rollback_and_cascade(tmp_path: Path, monkeypatch) -> None:
    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        # Missing document / invalid UUID -> 404 / 400
        assert client.post("/api/v1/documents/bad-uuid/observations/generate").status_code == 400
        assert client.post("/api/v1/documents/00000000-0000-0000-0000-000000000000/observations/generate").status_code == 404

        doc_id = "44444444-4444-4444-4444-444444444444"
        with SessionFactory() as db:
            db.add(DocumentRecord(id=doc_id, original_filename="review_test.pdf", storage_filename=f"{doc_id}.pdf", document_type="report", file_size_bytes=100, mime_type="application/pdf", page_count=1, status="completed"))
            db.add(ExtractedEntityRecord(id="e10", document_id=doc_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 50 mm", normalized_value="50", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=1, source_text="DBM 50 mm", extraction_method="regex_labeled_text", confidence=0.9))
            db.add(ExtractedEntityRecord(id="e11", document_id=doc_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 75 mm", normalized_value="75", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=1, source_text="DBM 75 mm", extraction_method="table_header_row", confidence=0.9))
            db.commit()

        assert client.post(f"/api/v1/documents/{doc_id}/validate").status_code == 200
        assert client.post(f"/api/v1/documents/{doc_id}/observations/generate").status_code == 200

        obs_list = client.get(f"/api/v1/documents/{doc_id}/observations").json()
        obs_id = obs_list["items"][0]["id"]

        # Invalid direct transition PENDING_REVIEW -> RESOLVED -> 409
        bad_trans = client.patch(
            f"/api/v1/documents/{doc_id}/observations/{obs_id}/review",
            json={"target_status": "RESOLVED", "resolution_note": "Done"},
        )
        assert bad_trans.status_code == 409

        # Valid transition PENDING_REVIEW -> ACCEPTED
        acc = client.patch(
            f"/api/v1/documents/{doc_id}/observations/{obs_id}/review",
            json={"target_status": "ACCEPTED", "reviewer_comment": "Verified discrepancy in Vol I."},
        )
        assert acc.status_code == 200
        assert acc.json()["observation_status"] == "ACCEPTED"
        assert acc.json()["reviewed_at"] is not None

        # ACCEPTED -> RESOLVED without resolution_note -> 409
        no_note = client.patch(
            f"/api/v1/documents/{doc_id}/observations/{obs_id}/review",
            json={"target_status": "RESOLVED"},
        )
        assert no_note.status_code == 409

        # Valid transition ACCEPTED -> RESOLVED with resolution_note
        res = client.patch(
            f"/api/v1/documents/{doc_id}/observations/{obs_id}/review",
            json={"target_status": "RESOLVED", "resolution_note": "Consultant issued corrigendum updating DBM to 75 mm."},
        )
        assert res.status_code == 200
        assert res.json()["observation_status"] == "RESOLVED"
        assert len(res.json()["attributes"]["review_history"]) == 2

        # Re-generating observations preserves existing RESOLVED human decision!
        regen = client.post(f"/api/v1/documents/{doc_id}/observations/generate")
        assert regen.status_code == 200
        assert regen.json()["preserved_reviewed_observations"] == 1
        assert regen.json()["observations_generated"] == 0

        # Verify persistence across recreated client + summary
        engine.dispose()
        client2, engine2, SessionFactory2 = _create_isolated_client(tmp_path)
        try:
            summary = client2.get(f"/api/v1/documents/{doc_id}/observations/summary")
            assert summary.status_code == 200
            assert summary.json()["counts_by_status"]["RESOLVED"] == 1

            # Simulated commit failure during generation preserves existing observations
            def fail_commit(_self):
                raise SQLAlchemyError("Simulated commit failure")

            monkeypatch.setattr(Session, "commit", fail_commit)
            assert client2.post(f"/api/v1/documents/{doc_id}/observations/generate").status_code == 500
            monkeypatch.undo()

            assert client2.get(f"/api/v1/documents/{doc_id}/observations/summary").json()["total_observations"] == 1

            # Deleting parent document cascades to observations and evidences
            assert client2.delete(f"/api/v1/documents/{doc_id}").status_code == 200
            with SessionFactory2() as db:
                assert db.execute(text("SELECT COUNT(*) FROM review_observations")).scalar_one() == 0
                assert db.execute(text("SELECT COUNT(*) FROM observation_evidences")).scalar_one() == 0
        finally:
            engine2.dispose()
    finally:
        engine.dispose()
