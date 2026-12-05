"""Phase I tests for review lifecycle, state machine, concurrency, revalidation, and lifecycle preservation."""

from pathlib import Path
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.finding_review import FindingReviewActionRecord, FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.project_membership import ProjectMembershipRecord
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord
from app.validation.validation_service import run_document_validation


def _create_user(db: Session, *, email: str, role: str, settings: Settings) -> tuple[UserRecord, str]:
    user = UserRecord(
        id=str(uuid.uuid4()),
        email=email,
        hashed_password=hash_password("TestPass123!"),
        full_name=f"{role} User",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    token, _ = create_access_token(subject=user.id, settings=settings)
    return user, token


def test_phase_i_full_review_lifecycle_concurrency_revalidation_and_doc_delete(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "phase_i_lifecycle.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp"),
        jwt_secret_key="test-secret-key-for-phase-i-lifecycle-tests-01",
    )

    app = create_app()

    def _override_db():
        with SessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with SessionFactory() as db:
            eng, eng_tok = _create_user(db, email="eng@nhai.gov.in", role="ENGINEER", settings=test_settings)
            rev, rev_tok = _create_user(db, email="rev@nhai.gov.in", role="REVIEWER", settings=test_settings)
            outsider, _ = _create_user(db, email="out@nhai.gov.in", role="ENGINEER", settings=test_settings)

            proj = ProjectRecord(id=str(uuid.uuid4()), name="NH-48 Phase I", owner_user_id=eng.id)
            db.add(proj)
            db.flush()
            db.add(
                ProjectMembershipRecord(
                    id=str(uuid.uuid4()),
                    project_id=proj.id,
                    user_id=rev.id,
                    membership_role="REVIEWER",
                )
            )

            doc = DocumentRecord(
                id=str(uuid.uuid4()),
                project_id=proj.id,
                owner_user_id=eng.id,
                original_filename="dpr.pdf",
                storage_filename="dpr.pdf",
                document_type="report",
                file_size_bytes=1024,
                mime_type="application/pdf",
                page_count=1,
                total_characters=100,
                table_count=0,
                warning_count=0,
                status="completed",
                extraction_method="pymupdf",
            )
            db.add(doc)
            db.flush()

            # Conflicting geometry -> VAL-GEO-001 FAIL
            db.add_all(
                [
                    ExtractedEntityRecord(
                        id="e-geo-1",
                        document_id=doc.id,
                        page_number=1,
                        entity_type="road_geometry",
                        entity_subtype="dimension",
                        field_name="carriageway_width",
                        raw_value="7.0 m",
                        normalized_value="7.0",
                        normalized_unit="metres",
                        confidence=0.95,
                        extraction_status="extracted",
                        extraction_method="pymupdf",
                        source_text="Carriageway Width: 7.0 m",
                    ),
                    ExtractedEntityRecord(
                        id="e-geo-2",
                        document_id=doc.id,
                        page_number=4,
                        entity_type="road_geometry",
                        entity_subtype="dimension",
                        field_name="carriageway_width",
                        raw_value="7.5 m",
                        normalized_value="7.5",
                        normalized_unit="metres",
                        confidence=0.95,
                        extraction_status="extracted",
                        extraction_method="pymupdf",
                        source_text="Carriageway Width: 7.5 m",
                    ),
                ]
            )
            db.commit()

            run_document_validation(db, doc.id)
            geo_val = db.scalars(
                select(ValidationResultRecord).where(
                    ValidationResultRecord.document_id == doc.id,
                    ValidationResultRecord.rule_id == "VAL-GEO-001",
                )
            ).one()
            proj_id = proj.id
            doc_id = doc.id
            val_id_1 = geo_val.id
            rev_id_user = rev.id
            eng_id_user = eng.id
            outsider_id = outsider.id

        with TestClient(app) as client:
            eng_hdr = {"Authorization": f"Bearer {eng_tok}"}
            rev_hdr = {"Authorization": f"Bearer {rev_tok}"}

            # 1. Create review
            create_res = client.post(
                f"/api/v1/projects/{proj_id}/reviews",
                headers=eng_hdr,
                json={"validation_result_id": val_id_1, "justification": "Initial triage"},
            )
            assert create_res.status_code == 201
            review_data = create_res.json()
            review_id = review_data["id"]
            assert review_data["status"] == "OPEN"
            assert review_data["version"] == 1
            assert review_data["finding_snapshot"]["rule_id"] == "VAL-GEO-001"

            # 2. Duplicate creation rejected -> 409
            dup_res = client.post(
                f"/api/v1/projects/{proj_id}/reviews",
                headers=rev_hdr,
                json={"validation_result_id": val_id_1},
            )
            assert dup_res.status_code == 409

            # 3. Assign to non-member outsider rejected -> 400
            bad_assign = client.patch(
                f"/api/v1/reviews/{review_id}/assignment",
                headers=eng_hdr,
                json={"assigned_to_user_id": outsider_id, "expected_version": 1},
            )
            assert bad_assign.status_code == 400

            # 4. Assign to reviewer -> version becomes 2
            assign_res = client.patch(
                f"/api/v1/reviews/{review_id}/assignment",
                headers=eng_hdr,
                json={"assigned_to_user_id": rev_id_user, "expected_version": 1, "justification": "Assign to reviewer"},
            )
            assert assign_res.status_code == 200
            assert assign_res.json()["version"] == 2
            assert assign_res.json()["assigned_to_user_id"] == rev_id_user

            # 5. Stale version conflict -> 409
            stale_res = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=rev_hdr,
                json={"action": "START_REVIEW", "expected_version": 1},
            )
            assert stale_res.status_code == 409

            # 6. Start review -> UNDER_REVIEW (version 3)
            start_res = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=rev_hdr,
                json={"action": "START_REVIEW", "expected_version": 2},
            )
            assert start_res.status_code == 200
            assert start_res.json()["status"] == "UNDER_REVIEW"
            assert start_res.json()["version"] == 3

            # 7. Missing justification on ACCEPT -> 422
            no_just = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=rev_hdr,
                json={"action": "ACCEPT", "expected_version": 3, "justification": "   "},
            )
            assert no_just.status_code == 422

            # 8. Invalid transition (REOPEN from UNDER_REVIEW) -> 409
            bad_trans = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=rev_hdr,
                json={"action": "REOPEN", "expected_version": 3, "justification": "Invalid"},
            )
            assert bad_trans.status_code == 409

            # 9. ACCEPT -> DECISION_RECORDED (version 4)
            acc_res = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=rev_hdr,
                json={"action": "ACCEPT", "expected_version": 3, "justification": "Confirmed width conflict"},
            )
            assert acc_res.status_code == 200
            assert acc_res.json()["status"] == "DECISION_RECORDED"
            assert acc_res.json()["latest_decision"] == "ACCEPT"
            assert acc_res.json()["version"] == 4

            # 10. MARK_RESOLVED -> RESOLVED (version 5), then REOPEN -> REOPENED (version 6)
            res_ok = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=eng_hdr,
                json={"action": "MARK_RESOLVED", "expected_version": 4, "justification": "Updated DPR section"},
            )
            assert res_ok.status_code == 200
            assert res_ok.json()["status"] == "RESOLVED"
            assert res_ok.json()["resolved_at"] is not None

            reopen_res = client.post(
                f"/api/v1/reviews/{review_id}/actions",
                headers=rev_hdr,
                json={"action": "REOPEN", "expected_version": 5, "justification": "Needs re-check"},
            )
            assert reopen_res.status_code == 200
            assert reopen_res.json()["status"] == "REOPENED"
            assert reopen_res.json()["resolved_at"] is None

            # 11. History & summary reconciliation
            hist = client.get(f"/api/v1/reviews/{review_id}/history", headers=rev_hdr).json()
            assert hist["total_actions"] == 6
            assert [a["action_type"] for a in hist["actions"]] == [
                "CREATED",
                "ASSIGNED",
                "START_REVIEW",
                "DECISION",
                "DECISION",
                "REOPENED",
            ]
            # Actor identity always from JWT
            assert hist["actions"][0]["actor_user_id"] == eng_id_user
            assert hist["actions"][3]["actor_user_id"] == rev_id_user

            summary = client.get(f"/api/v1/projects/{proj_id}/reviews/summary", headers=eng_hdr).json()
            assert summary["total_reviews"] == 1
            assert summary["counts_by_status"]["REOPENED"] == 1
            assert summary["pending_workload"] == 1

            listed = client.get(f"/api/v1/projects/{proj_id}/reviews?status=REOPENED", headers=eng_hdr).json()
            assert listed["total_records"] == 1

        # 12. Revalidation preserves review & history and auto-relinks validation_result_id
        with SessionFactory() as db:
            run_document_validation(db, doc_id)
            new_val = db.scalars(
                select(ValidationResultRecord).where(
                    ValidationResultRecord.document_id == doc_id,
                    ValidationResultRecord.rule_id == "VAL-GEO-001",
                )
            ).one()
            assert new_val.id != val_id_1
            rev_after = db.get(FindingReviewRecord, review_id)
            assert rev_after is not None
            assert rev_after.status == "REOPENED"
            assert rev_after.validation_result_id == new_val.id

            # Append-only ORM protection blocks updating FindingReviewActionRecord
            first_action = db.scalars(
                select(FindingReviewActionRecord).where(FindingReviewActionRecord.review_id == review_id)
            ).first()
            assert first_action is not None
            first_action.justification = "Tampered"
            with pytest.raises(RuntimeError, match="append-only"):
                db.commit()
            db.rollback()

            # 13. Document deletion preserves review & snapshot under project
            doc_obj = db.get(DocumentRecord, doc_id)
            db.delete(doc_obj)
            db.commit()
            rev_after_del = db.get(FindingReviewRecord, review_id)
            assert rev_after_del is not None
            assert rev_after_del.primary_document_id is None
            assert rev_after_del.finding_snapshot["rule_id"] == "VAL-GEO-001"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
