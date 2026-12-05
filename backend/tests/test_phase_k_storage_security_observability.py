"""Phase K tests for storage journal recovery, cross-process locks, observability, diagnostics, and rate limiting."""

import json
import logging
from pathlib import Path
import shutil
import uuid
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.core.auth import get_current_active_user
from app.core.config import Settings, get_settings
from app.core.database import Base, create_db_engine, get_db
from app.core.observability import RequestCorrelationMiddleware
from app.core.rate_limit import auth_rate_limiter
from app.core.security import hash_password
from app.models.storage_audit import StorageCleanupAuditRecord, StorageQuarantineItemRecord
from app.models.user import UserRecord
from app.services.storage_journal import (
    acquire_cross_process_storage_lock,
    complete_quarantine_journal,
    list_cross_process_active_files,
    record_quarantine_intent,
    recover_pending_journal_entries,
)
from app.services.storage_lifecycle_service import purge_expired_quarantine_items


def test_storage_journal_recovery_cross_process_lock_and_purge_failure(tmp_path: Path, monkeypatch) -> None:
    storage_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    storage_dir.mkdir()
    quarantine_dir.mkdir()

    # 1. Cross-process lock visibility
    with acquire_cross_process_storage_lock(storage_dir, "doc1.pdf"):
        assert "doc1.pdf" in list_cross_process_active_files(storage_dir)
    assert "doc1.pdf" not in list_cross_process_active_files(storage_dir)

    # 2. Durable pre-operation journal & restart recovery
    src_file = storage_dir / "doc2.pdf"
    q_file = quarantine_dir / "doc2.pdf"
    q_file.write_bytes(b"%PDF-1.4 sample")
    entry = record_quarantine_intent(
        quarantine_dir,
        document_id="doc-2",
        storage_filename="doc2.pdf",
        source_path=src_file,
        quarantine_path=q_file,
    )
    recovered = recover_pending_journal_entries(
        quarantine_dir,
        active_db_filenames={"doc2.pdf"},
    )
    assert len(recovered) == 1
    assert recovered[0]["action"] == "RESTORED_FROM_QUARANTINE"
    assert src_file.exists()
    assert not q_file.exists()
    # Idempotent second run does not duplicate
    assert recover_pending_journal_entries(quarantine_dir, active_db_filenames={"doc2.pdf"}) == []
    complete_quarantine_journal(entry, state="RECOVERED")

    # 3. Deterministic quarantine purge failure preserves audit evidence and status
    db_url = f"sqlite:///{(tmp_path / 'purge_fail.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        q_target = quarantine_dir / "orphan_fail.pdf"
        q_target.write_bytes(b"%PDF-1.4 orphan")
        q_item = StorageQuarantineItemRecord(
            id=str(uuid.uuid4()),
            operation_id=str(uuid.uuid4()),
            original_filename="orphan_fail.pdf",
            quarantine_filename="orphan_fail.pdf",
            state="QUARANTINED",
            file_size_bytes=15,
            reason="Test purge failure",
        )
        db.add(q_item)
        db.commit()

        def _fail_purge(_q_dir, _fname):
            return False, "Simulated filesystem purge permission error"

        monkeypatch.setattr(
            "app.services.storage_lifecycle_service.purge_quarantined_file",
            _fail_purge,
        )
        res = purge_expired_quarantine_items(
            db,
            quarantine_dir=quarantine_dir,
            retention_days=0,
            cleanup_enabled=True,
            confirm=True,
            actor_user_id=None,
            item_ids=[q_item.id],
        )
        assert res.failed_count == 1
        assert res.purged_count == 0

        db.refresh(q_item)
        assert q_item.state == "QUARANTINED"
        audits = db.query(StorageCleanupAuditRecord).all()
        assert len(audits) >= 1
        assert audits[0].status == "FAILED"
    engine.dispose()


def test_observability_diagnostics_and_auth_rate_limit(tmp_path: Path, caplog) -> None:
    db_url = f"sqlite:///{(tmp_path / 'phase_k_obs.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        admin = UserRecord(
            id=str(uuid.uuid4()),
            email="admink@nhai.gov.in",
            hashed_password=hash_password("StrongPass123!"),
            full_name="Admin K",
            role="ADMIN",
            is_active=True,
        )
        viewer = UserRecord(
            id=str(uuid.uuid4()),
            email="viewerk@nhai.gov.in",
            hashed_password=hash_password("StrongPass123!"),
            full_name="Viewer K",
            role="VIEWER",
            is_active=True,
        )
        db.add_all([admin, viewer])
        db.commit()
        admin_id = admin.id
        viewer_id = viewer.id

    app = FastAPI()
    app.add_middleware(RequestCorrelationMiddleware)
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")

    test_settings = Settings(
        app_env="test",
        database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        rate_limit_auth_per_minute=3,
    )

    holder: dict[str, str | None] = {"user_id": None}

    def _override_db():
        with Session(engine) as session:
            yield session

    def _override_user(db: Session = Depends(get_db)):
        uid = holder.get("user_id")
        if not uid:
            from fastapi import HTTPException
            raise HTTPException(status_code=401, detail="Not authenticated")
        return db.get(UserRecord, uid)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_current_active_user] = _override_user

    class _ListHandler(logging.Handler):
        def __init__(self) -> None:
            super().__init__()
            self.messages: list[str] = []

        def emit(self, record: logging.LogRecord) -> None:
            self.messages.append(record.getMessage())

    access_logger = logging.getLogger("dpr_intelligence.access")
    handler = _ListHandler()
    access_logger.setLevel(logging.INFO)
    access_logger.addHandler(handler)

    auth_rate_limiter.reset()
    client = TestClient(app)
    try:
        r_live = client.get("/api/v1/health/live", headers={"X-Request-ID": "req-abc-123"})
        assert r_live.status_code == 200
        assert r_live.headers["X-Request-ID"] == "req-abc-123"
        assert r_live.json()["status"] == "alive"

        # Unsafe/oversized correlation ID is replaced with UUID4
        r_ready = client.get("/api/v1/health/ready", headers={"X-Request-ID": "bad id with spaces " + ("x" * 80)})
        assert r_ready.status_code == 200
        assert r_ready.json()["status"] == "ready"
        assert len(r_ready.headers["X-Request-ID"]) == 36

        # Structured access log emitted without secrets
        assert any("req-abc-123" in msg for msg in handler.messages)

        # Admin diagnostics RBAC: 401 -> 403 -> 200
        holder["user_id"] = None
        assert client.get("/api/v1/admin/diagnostics").status_code == 401
        holder["user_id"] = viewer_id
        assert client.get("/api/v1/admin/diagnostics").status_code == 403
        holder["user_id"] = admin_id
        r_diag = client.get("/api/v1/admin/diagnostics")
        assert r_diag.status_code == 200
        diag_json = r_diag.json()
        assert diag_json["database"]["connected"] is True
        assert "StrongPass123!" not in json.dumps(diag_json)

        # Auth rate limiting (limit=3/min)
        for _ in range(3):
            resp = client.post(
                "/api/v1/auth/login",
                json={"email": "admink@nhai.gov.in", "password": "wrong"},
            )
            assert resp.status_code == 401
        resp_429 = client.post(
            "/api/v1/auth/login",
            json={"email": "admink@nhai.gov.in", "password": "wrong"},
        )
        assert resp_429.status_code == 429
    finally:
        access_logger.removeHandler(handler)
        auth_rate_limiter.reset()
        engine.dispose()


def test_malformed_journal_recovery_and_global_500_handler(tmp_path: Path) -> None:
    # 1. Malformed and incomplete journal entries are skipped safely without deleting valid files
    storage_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    storage_dir.mkdir()
    quarantine_dir.mkdir()
    j_dir = quarantine_dir / ".journal"
    j_dir.mkdir()
    (j_dir / "corrupt.json").write_text("{not-valid-json", encoding="utf-8")
    (j_dir / "incomplete.json").write_text('{"state": "INTENT_QUARANTINE"}', encoding="utf-8")
    valid_file = storage_dir / "keep.pdf"
    valid_file.write_bytes(b"%PDF-1.4 keep")

    recovered = recover_pending_journal_entries(
        quarantine_dir,
        active_db_filenames={"keep.pdf"},
    )
    assert len(recovered) == 1
    assert recovered[0]["action"] == "INCOMPLETE_IGNORED"
    assert valid_file.exists()

    # 2. Global unhandled exception handler hides raw stack traces and returns request_id
    from app.main import create_app

    app = create_app()

    @app.get("/api/v1/_test_crash")
    def _crash():
        raise RuntimeError("SECRET_DB_PASSWORD_LEAK_CHECK")

    client = TestClient(app, raise_server_exceptions=False)
    res = client.get("/api/v1/_test_crash", headers={"X-Request-ID": "req-crash-1"})
    assert res.status_code == 500
    body = res.json()
    assert body["detail"] == "Internal server error."
    assert body["request_id"] == "req-crash-1"
    assert "SECRET_DB_PASSWORD_LEAK_CHECK" not in res.text
    assert "Traceback" not in res.text
