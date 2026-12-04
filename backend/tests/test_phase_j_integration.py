"""Phase J end-to-end integration test across API routes."""

from pathlib import Path
import uuid
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.routes.reviews import router as reviews_router
from app.api.routes.risks import router as risks_router
from app.core.auth import get_current_active_user
from app.core.database import Base, create_db_engine, get_db
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord


def test_phase_j_end_to_end_api_workflow(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'phase_j_e2e.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)

    app = FastAPI()
    app.include_router(reviews_router, prefix="/api/v1")
    app.include_router(risks_router, prefix="/api/v1")

    with Session(engine) as db:
        admin = UserRecord(
            id=str(uuid.uuid4()),
            email="e2e@nhai.gov.in",
            hashed_password="h",
            full_name="E2E Lead",
            role="ADMIN",
            is_active=True,
        )
        project = ProjectRecord(
            id=str(uuid.uuid4()),
            name="E2E Corridor NH-16",
            highway_number="NH-16",
            owner_user_id=admin.id,
            project_metadata={},
        )
        doc1 = DocumentRecord(
            id=str(uuid.uuid4()),
            project_id=project.id,
            owner_user_id=admin.id,
            original_filename="vol1.pdf",
            storage_filename="vol1.pdf",
            document_type="report",
            file_size_bytes=512,
            mime_type="application/pdf",
            status="completed",
        )
        doc2 = DocumentRecord(
            id=str(uuid.uuid4()),
            project_id=project.id,
            owner_user_id=admin.id,
            original_filename="vol2.pdf",
            storage_filename="vol2.pdf",
            document_type="boq",
            file_size_bytes=512,
            mime_type="application/pdf",
            status="completed",
        )
        f1 = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc1.id,
            project_id=project.id,
            rule_id="RULE_CROSS_DOC_ALIGN",
            rule_name="Cross-Document Alignment",
            rule_version="1.0",
            validation_category="structure",
            validation_status="FAIL",
            summary="Bridge BR-44 width mismatch in Volume 1.",
            explanation="Bridge BR-44 width mismatch in Volume 1.",
            source_references=[{"document_id": doc1.id, "confidence": 0.9}],
        )
        f2 = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc2.id,
            project_id=project.id,
            rule_id="RULE_BOQ_CHECK",
            rule_name="BOQ Line Check",
            rule_version="1.0",
            validation_category="boq",
            validation_status="FAIL",
            summary="Bridge BR-44 BOQ line missing.",
            explanation="Bridge BR-44 BOQ line missing.",
            source_references=[{"document_id": doc2.id, "confidence": 0.85}],
        )
        db.add(admin)
        db.flush()
        db.add(project)
        db.flush()
        db.add_all([doc1, doc2])
        db.flush()
        db.add_all([f1, f2])
        db.commit()
        admin_id = admin.id
        proj_id = project.id
        f1_id = f1.id

    def _override_db():
        with Session(engine) as session:
            yield session

    def _override_user(db: Session = Depends(get_db)):
        return db.get(UserRecord, admin_id)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_current_active_user] = _override_user

    client = TestClient(app)
    try:
        # 1. Open Phase I review
        r_rev = client.post(
            f"/api/v1/projects/{proj_id}/reviews",
            json={"validation_result_id": f1_id},
        )
        assert r_rev.status_code == 201

        # 2. Assess project risks
        r_assess = client.post(f"/api/v1/projects/{proj_id}/risks/assess")
        assert r_assess.status_code == 200
        assert r_assess.json()["risks_created"] == 2

        # 3. Correlate risks across docs
        r_corr = client.post(f"/api/v1/projects/{proj_id}/risks/correlate")
        assert r_corr.status_code == 200
        assert any(g["match_classification"] == "CONFIDENT_MATCH" for g in r_corr.json())

        # 4. List risks, override, assign, transition to RESOLVED
        r_list = client.get(f"/api/v1/projects/{proj_id}/risks")
        assert r_list.status_code == 200
        risk = r_list.json()["items"][0]
        risk_id = risk["id"]
        ver = risk["version"]

        r_ovr = client.post(
            f"/api/v1/risks/{risk_id}/override-priority",
            json={
                "new_priority": "CRITICAL",
                "expected_version": ver,
                "justification": "Major bridge discrepancy.",
            },
        )
        assert r_ovr.status_code == 200
        ver = r_ovr.json()["version"]

        for act in ("START_REVIEW", "PLAN_MITIGATION", "START_MITIGATION", "RESOLVE"):
            r_act = client.post(
                f"/api/v1/risks/{risk_id}/actions",
                json={"action": act, "expected_version": ver, "justification": f"Step {act}"},
            )
            assert r_act.status_code == 200
            ver = r_act.json()["version"]

        # 5. Trends, Analytics, Bottlenecks, Executive Summary, Exports
        assert client.get(f"/api/v1/projects/{proj_id}/risk-trends").status_code == 200
        assert client.get(f"/api/v1/projects/{proj_id}/analytics/reviews").status_code == 200
        assert client.get(f"/api/v1/projects/{proj_id}/analytics/bottlenecks").status_code == 200
        r_exec = client.get(f"/api/v1/projects/{proj_id}/executive-summary")
        assert r_exec.status_code == 200
        assert r_exec.json()["total_risks"] == 2

        for fmt in ("json", "xlsx", "pdf"):
            assert client.get(f"/api/v1/projects/{proj_id}/reports/risk-register?format={fmt}").status_code == 200
    finally:
        engine.dispose()
