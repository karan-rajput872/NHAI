"""Phase H Gate 8 cross-document validation, persistence, and API/RBAC tests."""

from pathlib import Path
import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord


def _create_user(
    db: Session, *, email: str, role: str, settings: Settings
) -> tuple[UserRecord, str]:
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


def test_phase_h_rule_catalogue_and_project_validation_apis(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_h_api.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp"),
        jwt_secret_key="test-secret-key-for-phase-h-api-and-rbac-tests",
    )

    app = create_app()

    def _override_db():
        with SessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with SessionFactory() as db:
            owner, owner_tok = _create_user(
                db, email="owner@nhai.gov.in", role="ENGINEER", settings=test_settings
            )
            other, other_tok = _create_user(
                db, email="other@nhai.gov.in", role="ENGINEER", settings=test_settings
            )
            _ = other

            proj = ProjectRecord(
                id=str(uuid.uuid4()),
                name="NH-48 Phase H Project",
                owner_user_id=owner.id,
            )
            db.add(proj)
            db.flush()

            doc1 = DocumentRecord(
                id=str(uuid.uuid4()),
                project_id=proj.id,
                owner_user_id=owner.id,
                original_filename="main_dpr.pdf",
                storage_filename="main_dpr.pdf",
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
            doc2 = DocumentRecord(
                id=str(uuid.uuid4()),
                project_id=proj.id,
                owner_user_id=owner.id,
                original_filename="schedule.pdf",
                storage_filename="schedule.pdf",
                document_type="schedule",
                file_size_bytes=1024,
                mime_type="application/pdf",
                page_count=1,
                total_characters=100,
                table_count=0,
                warning_count=0,
                status="completed",
                extraction_method="pymupdf",
            )
            db.add_all([doc1, doc2])
            db.flush()

            # Unlabelled nearby culverts across doc1 and doc2 -> REVIEW_REQUIRED
            db.add_all(
                [
                    ExtractedEntityRecord(
                        id=str(uuid.uuid4()),
                        document_id=doc1.id,
                        page_number=2,
                        entity_type="structure",
                        entity_subtype="box_culvert",
                        field_name="highway_structure",
                        raw_value="Box Culvert at Km 3+200",
                        confidence=0.92,
                        extraction_status="extracted",
                        extraction_method="pymupdf",
                        source_text="Box Culvert at Km 3+200",
                        attributes={"chainage_m": 3200},
                    ),
                    ExtractedEntityRecord(
                        id=str(uuid.uuid4()),
                        document_id=doc2.id,
                        page_number=1,
                        entity_type="structure",
                        entity_subtype="box_culvert",
                        field_name="highway_structure",
                        raw_value="Box Culvert at Km 3+220",
                        confidence=0.91,
                        extraction_status="extracted",
                        extraction_method="pdfplumber",
                        source_text="Box Culvert at Km 3+220",
                        attributes={"chainage_m": 3220},
                    ),
                ]
            )
            db.commit()
            proj_id = proj.id

        with TestClient(app) as client:
            # 1. Rule catalogue endpoint
            assert client.get("/api/v1/validation/rules").status_code == 401
            cat = client.get(
                "/api/v1/validation/rules",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert cat.status_code == 200
            body = cat.json()
            assert body["total_rules"] == 16
            rule_ids = {r["rule_id"] for r in body["rules"]}
            assert {
                "VAL-CH-003",
                "VAL-GEO-002",
                "VAL-PAV-002",
                "VAL-STR-002",
                "VAL-DRN-001",
                "VAL-BOQ-003",
                "VAL-COST-002",
            }.issubset(rule_ids)

            # 2. Run project-level cross-document validation
            run_res = client.post(
                f"/api/v1/projects/{proj_id}/validate",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert run_res.status_code == 200
            assert run_res.json()["total_rules_executed"] == 16

            # 3. Cross-user authorization on project validation endpoints
            assert (
                client.get(
                    f"/api/v1/projects/{proj_id}/validations/summary",
                    headers={"Authorization": f"Bearer {other_tok}"},
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v1/projects/{proj_id}/validations/review-required",
                    headers={"Authorization": f"Bearer {other_tok}"},
                ).status_code
                == 403
            )

            # 4. Authorized owner summary & review-required retrieval
            sum_res = client.get(
                f"/api/v1/projects/{proj_id}/validations/summary",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert sum_res.status_code == 200
            sum_json = sum_res.json()
            assert sum_json["total_documents"] == 2
            assert sum_json["counts_by_status"].get("REVIEW_REQUIRED", 0) >= 1

            rev_res = client.get(
                f"/api/v1/projects/{proj_id}/validations/review-required",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert rev_res.status_code == 200
            rev_json = rev_res.json()
            assert rev_json["total_records"] >= 1
            str_items = [i for i in rev_json["items"] if i["rule_id"] == "VAL-STR-002"]
            assert len(str_items) == 1
            attrs = str_items[0]["attributes"]
            assert attrs["validation_scope"] == "cross_document"
            assert len(attrs["contributing_document_ids"]) == 2
            assert len(attrs["compared_document_ids"]) == 2

            # 5. Project-level full validation list endpoint & cross-user isolation
            proj_vals = client.get(
                f"/api/v1/projects/{proj_id}/validations?rule_id=VAL-STR-002",
                headers={"Authorization": f"Bearer {owner_tok}"},
            )
            assert proj_vals.status_code == 200
            assert proj_vals.json()["total_records"] == 1
            assert (
                client.get(
                    f"/api/v1/projects/{proj_id}/validations",
                    headers={"Authorization": f"Bearer {other_tok}"},
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
