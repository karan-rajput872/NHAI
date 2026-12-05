"""Phase I security, RBAC separation-of-duties, and cross-project isolation tests."""

from pathlib import Path
import uuid
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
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


def test_phase_i_rbac_separation_of_duties_and_cross_project_isolation(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_i_auth.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp"),
        jwt_secret_key="test-secret-key-for-phase-i-authorization-tests-01",
    )

    app = create_app()

    def _override_db():
        with SessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with SessionFactory() as db:
            eng_a, tok_eng_a = _create_user(db, email="enga@nhai.gov.in", role="ENGINEER", settings=test_settings)
            eng_b, tok_eng_b = _create_user(db, email="engb@nhai.gov.in", role="ENGINEER", settings=test_settings)
            rev_mem, tok_rev_mem = _create_user(db, email="revm@nhai.gov.in", role="REVIEWER", settings=test_settings)
            _, tok_rev_out = _create_user(db, email="revo@nhai.gov.in", role="REVIEWER", settings=test_settings)
            _, tok_admin = _create_user(db, email="adm@nhai.gov.in", role="ADMIN", settings=test_settings)

            proj_a = ProjectRecord(id=str(uuid.uuid4()), name="Project A", owner_user_id=eng_a.id)
            proj_b = ProjectRecord(id=str(uuid.uuid4()), name="Project B", owner_user_id=eng_a.id)
            db.add_all([proj_a, proj_b])
            db.flush()
            db.add(
                ProjectMembershipRecord(
                    id=str(uuid.uuid4()),
                    project_id=proj_a.id,
                    user_id=rev_mem.id,
                    membership_role="REVIEWER",
                )
            )

            doc_a = DocumentRecord(
                id=str(uuid.uuid4()),
                project_id=proj_a.id,
                owner_user_id=eng_a.id,
                original_filename="a.pdf",
                storage_filename="a.pdf",
                document_type="report",
                file_size_bytes=512,
                mime_type="application/pdf",
                page_count=1,
                total_characters=50,
                table_count=0,
                warning_count=0,
                status="completed",
                extraction_method="pymupdf",
            )
            db.add(doc_a)
            db.flush()
            db.add_all(
                [
                    ExtractedEntityRecord(
                        id="ea-1",
                        document_id=doc_a.id,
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
                        source_text="7.0 m",
                    ),
                    ExtractedEntityRecord(
                        id="ea-2",
                        document_id=doc_a.id,
                        page_number=2,
                        entity_type="road_geometry",
                        entity_subtype="dimension",
                        field_name="carriageway_width",
                        raw_value="8.0 m",
                        normalized_value="8.0",
                        normalized_unit="metres",
                        confidence=0.95,
                        extraction_status="extracted",
                        extraction_method="pymupdf",
                        source_text="8.0 m",
                    ),
                ]
            )
            db.commit()

            run_document_validation(db, doc_a.id)
            val_a = db.scalars(
                select(ValidationResultRecord).where(
                    ValidationResultRecord.document_id == doc_a.id,
                    ValidationResultRecord.rule_id == "VAL-GEO-001",
                )
            ).one()
            proj_a_id, proj_b_id, val_a_id, eng_a_id = proj_a.id, proj_b.id, val_a.id, eng_a.id

        with TestClient(app) as client:
            # 1. Unauthenticated -> 401
            assert client.get(f"/api/v1/projects/{proj_a_id}/reviews").status_code == 401
            assert client.get(f"/api/v1/projects/{proj_a_id}/reviews/summary").status_code == 401

            # 2. Same-user cross-project validation_result_id rejected -> 400
            cross_proj = client.post(
                f"/api/v1/projects/{proj_b_id}/reviews",
                headers={"Authorization": f"Bearer {tok_eng_a}"},
                json={"validation_result_id": val_a_id},
            )
            assert cross_proj.status_code == 400

            # 3. Create review in Project A
            created = client.post(
                f"/api/v1/projects/{proj_a_id}/reviews",
                headers={"Authorization": f"Bearer {tok_eng_a}"},
                json={"validation_result_id": val_a_id},
            )
            assert created.status_code == 201
            rev_id = created.json()["id"]

            # 4. Cross-user & non-member access denied -> 403 on all review endpoints
            for bad_tok in (tok_eng_b, tok_rev_out):
                hdr = {"Authorization": f"Bearer {bad_tok}"}
                assert client.get(f"/api/v1/projects/{proj_a_id}/reviews", headers=hdr).status_code == 403
                assert client.get(f"/api/v1/projects/{proj_a_id}/reviews/summary", headers=hdr).status_code == 403
                assert client.get(f"/api/v1/reviews/{rev_id}", headers=hdr).status_code == 403
                assert client.get(f"/api/v1/reviews/{rev_id}/history", headers=hdr).status_code == 403
                assert (
                    client.post(
                        f"/api/v1/reviews/{rev_id}/actions",
                        headers=hdr,
                        json={"action": "START_REVIEW", "expected_version": 1},
                    ).status_code
                    == 403
                )
                assert (
                    client.patch(
                        f"/api/v1/reviews/{rev_id}/assignment",
                        headers=hdr,
                        json={"assigned_to_user_id": None, "expected_version": 1},
                    ).status_code
                    == 403
                )

            # 5. Separation of duties: owning ENGINEER cannot self-accept; REVIEWER cannot assign
            eng_accept = client.post(
                f"/api/v1/reviews/{rev_id}/actions",
                headers={"Authorization": f"Bearer {tok_eng_a}"},
                json={"action": "ACCEPT", "expected_version": 1, "justification": "Self-accept"},
            )
            assert eng_accept.status_code == 403

            rev_assign = client.patch(
                f"/api/v1/reviews/{rev_id}/assignment",
                headers={"Authorization": f"Bearer {tok_rev_mem}"},
                json={"assigned_to_user_id": eng_a_id, "expected_version": 1},
            )
            assert rev_assign.status_code == 403

            # 6. Member REVIEWER can ACCEPT; ADMIN can REOPEN
            rev_accept = client.post(
                f"/api/v1/reviews/{rev_id}/actions",
                headers={"Authorization": f"Bearer {tok_rev_mem}"},
                json={"action": "ACCEPT", "expected_version": 1, "justification": "Verified by reviewer"},
            )
            assert rev_accept.status_code == 200

            adm_reopen = client.post(
                f"/api/v1/reviews/{rev_id}/actions",
                headers={"Authorization": f"Bearer {tok_admin}"},
                json={"action": "REOPEN", "expected_version": 2, "justification": "Admin audit reopen"},
            )
            assert adm_reopen.status_code == 200
            assert adm_reopen.json()["status"] == "REOPENED"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
