"""Phase G Gate 2 tests for read-only storage inventory and integrity auditing."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_db_engine, init_db
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
from app.services.storage_integrity_service import audit_storage_integrity


def _setup_db(tmp_path: Path):
    db_path = tmp_path / "integrity.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    return engine, SessionFactory


def test_storage_integrity_scanner_classifications_and_read_only_safety(tmp_path: Path) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp_uploads"
    upload_dir.mkdir()
    temp_dir.mkdir()

    try:
        # 1. Healthy file
        healthy_id = "11111111-1111-1111-1111-111111111111"
        healthy_path = upload_dir / f"{healthy_id}.pdf"
        healthy_path.write_bytes(b"%PDF-1.4\nhealthy")

        # 2. Missing file (DB record only)
        missing_id = "22222222-2222-2222-2222-222222222222"

        # 3. Invalid DB filename (traversal)
        invalid_id = "33333333-3333-3333-3333-333333333333"

        # 4. Directory where a referenced file is expected
        dir_id = "44444444-4444-4444-4444-444444444444"
        (upload_dir / f"{dir_id}.pdf").mkdir()

        # 5. Old orphan (>72h) and recent orphan (<72h)
        old_orphan = upload_dir / "55555555-5555-5555-5555-555555555555.pdf"
        old_orphan.write_bytes(b"%PDF-1.4\nold-orphan")
        old_ts = (datetime.now(timezone.utc) - timedelta(hours=96)).timestamp()
        os.utime(old_orphan, (old_ts, old_ts))

        recent_orphan = upload_dir / "66666666-6666-6666-6666-666666666666.pdf"
        recent_orphan.write_bytes(b"%PDF-1.4\nrecent-orphan")

        # 6. Temp files (abandoned & active)
        tmp_store = upload_dir / "dpr_store_abc.tmp"
        tmp_store.write_bytes(b"tmp")
        tmp_upload = temp_dir / "dpr_upload_xyz.tmp"
        tmp_upload.write_bytes(b"tmp2")

        # 7. Unexpected directory inside uploads
        (upload_dir / "stray_dir").mkdir()

        with SessionFactory() as db:
            u = UserRecord(id="u-1", email="u1@nhai.gov.in", hashed_password="h", role="ENGINEER", is_active=True)
            p = ProjectRecord(id="p-1", owner_user_id="u-1", name="NH-44")
            db.add(u)
            db.flush()
            db.add(p)
            db.flush()
            db.add_all([
                DocumentRecord(
                    id=healthy_id, project_id="p-1", owner_user_id="u-1",
                    original_filename="h.pdf", storage_filename=f"{healthy_id}.pdf",
                    document_type="report", file_size_bytes=17, mime_type="application/pdf",
                ),
                DocumentRecord(
                    id=missing_id, project_id="p-1", owner_user_id="u-1",
                    original_filename="m.pdf", storage_filename=f"{missing_id}.pdf",
                    document_type="report", file_size_bytes=10, mime_type="application/pdf",
                ),
                DocumentRecord(
                    id=invalid_id,
                    original_filename="bad.pdf", storage_filename="../escape.pdf",
                    document_type="report", file_size_bytes=10, mime_type="application/pdf",
                ),
                DocumentRecord(
                    id=dir_id,
                    original_filename="dir.pdf", storage_filename=f"{dir_id}.pdf",
                    document_type="report", file_size_bytes=10, mime_type="application/pdf",
                ),
            ])
            db.commit()

            report = audit_storage_integrity(
                db, upload_dir, temp_dir, grace_period_hours=72, max_items=100
            )

        assert report.storage_root_exists is True
        assert report.temp_root_exists is True
        assert report.total_document_records == 4
        assert report.healthy_count == 1
        assert report.missing_count == 1
        assert report.orphaned_count == 2
        assert report.temporary_count == 2
        assert report.invalid_path_count == 3  # ../escape.pdf + dir_id.pdf + stray_dir

        orphan_items = {i.identifier: i for i in report.items if i.classification == "ORPHANED"}
        assert orphan_items[old_orphan.name].eligible_for_quarantine is True
        assert orphan_items[recent_orphan.name].eligible_for_quarantine is False

        # Read-only guarantee: every file and DB row still exists untouched
        assert healthy_path.exists()
        assert old_orphan.exists()
        assert recent_orphan.exists()
        assert tmp_store.exists()
        assert tmp_upload.exists()
    finally:
        engine.dispose()


def test_storage_integrity_handles_empty_and_missing_directories(tmp_path: Path) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    try:
        missing_dir = tmp_path / "does_not_exist"
        with SessionFactory() as db:
            rep = audit_storage_integrity(db, missing_dir, None)
        assert rep.storage_root_exists is False
        assert rep.total_document_records == 0
        assert rep.healthy_count == 0
        assert rep.orphaned_count == 0
    finally:
        engine.dispose()
