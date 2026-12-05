"""Phase G Gate 5 tests for dry-run, grace-period quarantine, collision-safe restore, and retention purge."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_db_engine, init_db
from app.models.document import DocumentRecord
from app.models.storage_audit import StorageQuarantineItemRecord
from app.services.storage_lifecycle_service import (
    QuarantineConflictError,
    StorageLifecyclePolicyError,
    dry_run_orphan_cleanup,
    execute_orphan_cleanup,
    list_quarantine_items,
    purge_expired_quarantine_items,
    restore_quarantined_item,
)


def _setup_db(tmp_path: Path):
    db_path = tmp_path / "lifecycle.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    return engine, SessionFactory


def test_dry_run_grace_period_quarantine_restore_and_purge_lifecycle(tmp_path: Path) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    upload_dir.mkdir()

    # 1. Referenced file (must never be touched)
    ref_id = "11111111-1111-1111-1111-111111111111"
    ref_path = upload_dir / f"{ref_id}.pdf"
    ref_path.write_bytes(b"%PDF-1.4\nreferenced")

    # 2. Old orphan (>72h) - eligible for quarantine
    old_orphan_name = "22222222-2222-2222-2222-222222222222.pdf"
    old_orphan_path = upload_dir / old_orphan_name
    old_orphan_path.write_bytes(b"%PDF-1.4\nold-orphan")
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=96)).timestamp()
    os.utime(old_orphan_path, (old_ts, old_ts))

    # 3. Recent orphan (<72h) - must be skipped by grace period
    recent_orphan_name = "33333333-3333-3333-3333-333333333333.pdf"
    recent_orphan_path = upload_dir / recent_orphan_name
    recent_orphan_path.write_bytes(b"%PDF-1.4\nrecent-orphan")

    try:
        with SessionFactory() as db:
            db.add(
                DocumentRecord(
                    id=ref_id,
                    original_filename="ref.pdf",
                    storage_filename=f"{ref_id}.pdf",
                    document_type="report",
                    file_size_bytes=20,
                    mime_type="application/pdf",
                    page_count=1,
                    total_characters=10,
                    table_count=0,
                    warning_count=0,
                    status="completed",
                    extraction_method="pymupdf",
                )
            )
            db.commit()

            # Dry run makes zero disk mutations
            dry = dry_run_orphan_cleanup(
                db,
                upload_dir=upload_dir,
                grace_period_hours=72,
            )
            assert dry.total_orphans_found == 2
            assert dry.eligible_count == 1
            assert dry.skipped_count == 1
            assert old_orphan_path.exists()
            assert recent_orphan_path.exists()

            # Policy guards: disabled or unconfirmed execute must fail
            with pytest.raises(StorageLifecyclePolicyError):
                execute_orphan_cleanup(
                    db,
                    upload_dir=upload_dir,
                    quarantine_dir=quarantine_dir,
                    grace_period_hours=72,
                    cleanup_enabled=False,
                    confirm=True,
                    actor_user_id=None,
                )
            with pytest.raises(StorageLifecyclePolicyError):
                execute_orphan_cleanup(
                    db,
                    upload_dir=upload_dir,
                    quarantine_dir=quarantine_dir,
                    grace_period_hours=72,
                    cleanup_enabled=True,
                    confirm=False,
                    actor_user_id=None,
                )

            # Execute quarantine
            res = execute_orphan_cleanup(
                db,
                upload_dir=upload_dir,
                quarantine_dir=quarantine_dir,
                grace_period_hours=72,
                cleanup_enabled=True,
                confirm=True,
                actor_user_id=None,
                reason="Test orphan quarantine",
            )
            assert res.quarantined_count == 1
            assert res.skipped_count == 1
            assert res.failed_count == 0
            assert not old_orphan_path.exists()
            assert recent_orphan_path.exists()
            assert ref_path.exists()

            q_list = list_quarantine_items(db, state="QUARANTINED")
            assert q_list.total == 1
            q_item_id = q_list.items[0].id
            q_file = quarantine_dir / q_list.items[0].quarantine_filename
            assert q_file.exists()

            # Collision-safe restore: if destination exists, refuse to overwrite
            old_orphan_path.write_bytes(b"existing-collision")
            with pytest.raises(QuarantineConflictError):
                restore_quarantined_item(
                    db,
                    item_id=q_item_id,
                    upload_dir=upload_dir,
                    quarantine_dir=quarantine_dir,
                    actor_user_id=None,
                )
            old_orphan_path.unlink()

            # Restore succeeds when destination is clear
            restored = restore_quarantined_item(
                db,
                item_id=q_item_id,
                upload_dir=upload_dir,
                quarantine_dir=quarantine_dir,
                actor_user_id=None,
                reason="Restore test",
            )
            assert restored.state == "RESTORED"
            assert old_orphan_path.exists()
            assert old_orphan_path.read_bytes() == b"%PDF-1.4\nold-orphan"
            assert not q_file.exists()

            # Re-quarantine and test retention purge
            os.utime(old_orphan_path, (old_ts, old_ts))
            res2 = execute_orphan_cleanup(
                db,
                upload_dir=upload_dir,
                quarantine_dir=quarantine_dir,
                grace_period_hours=72,
                cleanup_enabled=True,
                confirm=True,
                actor_user_id=None,
            )
            assert res2.quarantined_count == 1
            q_id_2 = res2.results[0].quarantine_item_id
            assert q_id_2 is not None

            # Not yet past 30 days -> skipped
            purge_skip = purge_expired_quarantine_items(
                db,
                quarantine_dir=quarantine_dir,
                retention_days=30,
                cleanup_enabled=True,
                confirm=True,
                actor_user_id=None,
            )
            assert purge_skip.purged_count == 0
            assert purge_skip.skipped_count == 1

            # Age the DB quarantine record past 30 days -> purged
            q_row = db.get(StorageQuarantineItemRecord, q_id_2)
            assert q_row is not None
            q_row.quarantined_at = datetime.now(timezone.utc) - timedelta(days=45)
            db.commit()

            purge_ok = purge_expired_quarantine_items(
                db,
                quarantine_dir=quarantine_dir,
                retention_days=30,
                cleanup_enabled=True,
                confirm=True,
                actor_user_id=None,
            )
            assert purge_ok.purged_count == 1
            assert purge_ok.purged_item_ids == [q_id_2]
            assert not (quarantine_dir / q_row.quarantine_filename).exists()
    finally:
        engine.dispose()
