"""Phase G Gate 5 authorization tests for ADMIN-only /api/v1/admin/storage/* endpoints."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import uuid
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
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


def test_admin_storage_endpoints_enforce_admin_only_access_and_lifecycle_flow(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "auth_storage.db"
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp_uploads"
    quarantine_dir = tmp_path / "quarantine"
    upload_dir.mkdir()
    temp_dir.mkdir()

    orphan_file = upload_dir / "99999999-9999-9999-9999-999999999999.pdf"
    orphan_file.write_bytes(b"%PDF-1.4\norphan")
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=100)).timestamp()
    os.utime(orphan_file, (old_ts, old_ts))

    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        upload_storage_dir=str(upload_dir),
        temp_upload_dir=str(temp_dir),
        storage_quarantine_dir=str(quarantine_dir),
        storage_cleanup_enabled=True,
        storage_orphan_grace_period_hours=72,
        storage_quarantine_retention_days=0,
        jwt_secret_key="test-secret-key-for-phase-g-authorization-tests",
    )

    app = create_app()

    def _override_db():
        with SessionFactory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        with SessionFactory() as db:
            _, admin_tok = _create_user(
                db, email="admin@nhai.gov.in", role="ADMIN", settings=test_settings
            )
            _, eng_tok = _create_user(
                db, email="eng@nhai.gov.in", role="ENGINEER", settings=test_settings
            )
            _, rev_tok = _create_user(
                db, email="rev@nhai.gov.in", role="REVIEWER", settings=test_settings
            )

        with TestClient(app) as client:
            endpoints = [
                ("GET", "/api/v1/admin/storage/health", None),
                ("GET", "/api/v1/admin/storage/audit", None),
                ("POST", "/api/v1/admin/storage/cleanup/dry-run", None),
                ("POST", "/api/v1/admin/storage/cleanup/execute", {"confirm": True}),
                ("GET", "/api/v1/admin/storage/quarantine", None),
                ("POST", "/api/v1/admin/storage/quarantine/missing/restore", {}),
                ("POST", "/api/v1/admin/storage/quarantine/purge", {"confirm": True}),
            ]

            for method, path, body in endpoints:
                unauth = client.request(method, path, json=body)
                assert unauth.status_code == 401, f"Expected 401 for {method} {path}"

                for role_tok in (eng_tok, rev_tok):
                    forbidden = client.request(
                        method,
                        path,
                        json=body,
                        headers={"Authorization": f"Bearer {role_tok}"},
                    )
                    assert forbidden.status_code == 403, f"Expected 403 for {method} {path}"

            admin_headers = {"Authorization": f"Bearer {admin_tok}"}

            health = client.get("/api/v1/admin/storage/health", headers=admin_headers)
            assert health.status_code == 200
            assert health.json()["orphaned_count"] == 1

            audit = client.get("/api/v1/admin/storage/audit", headers=admin_headers)
            assert audit.status_code == 200
            assert audit.json()["orphaned_count"] == 1

            dry = client.post("/api/v1/admin/storage/cleanup/dry-run", headers=admin_headers)
            assert dry.status_code == 200
            assert dry.json()["eligible_count"] == 1

            # Unconfirmed execute rejected with 400
            bad_exec = client.post(
                "/api/v1/admin/storage/cleanup/execute",
                json={"confirm": False},
                headers=admin_headers,
            )
            assert bad_exec.status_code == 400

            exec_res = client.post(
                "/api/v1/admin/storage/cleanup/execute",
                json={"confirm": True, "reason": "API quarantine"},
                headers=admin_headers,
            )
            assert exec_res.status_code == 200
            assert exec_res.json()["quarantined_count"] == 1
            q_item_id = exec_res.json()["results"][0]["quarantine_item_id"]

            q_list = client.get("/api/v1/admin/storage/quarantine", headers=admin_headers)
            assert q_list.status_code == 200
            assert q_list.json()["total"] == 1

            restore_res = client.post(
                f"/api/v1/admin/storage/quarantine/{q_item_id}/restore",
                json={"reason": "Restore via API"},
                headers=admin_headers,
            )
            assert restore_res.status_code == 200
            assert restore_res.json()["state"] == "RESTORED"
            assert orphan_file.exists()
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
