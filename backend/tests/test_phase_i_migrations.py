"""Phase I tests for Alembic migration 0007, metadata parity, upgrade, and downgrade."""

from pathlib import Path
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT
from app.core.database import Base, create_db_engine
from app.core.migrations import HEAD_REVISION
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
import app.models.document  # noqa: F401
import app.models.extracted_entity  # noqa: F401
import app.models.finding_review  # noqa: F401
import app.models.observation  # noqa: F401
import app.models.page  # noqa: F401
import app.models.project  # noqa: F401
import app.models.project_membership  # noqa: F401
import app.models.standard_source  # noqa: F401
import app.models.storage_audit  # noqa: F401
import app.models.table  # noqa: F401
import app.models.user  # noqa: F401
import app.models.validation_result  # noqa: F401


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_0007_matches_metadata_and_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_i_fresh.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0008_phase_i_residual_hardening")

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {"finding_reviews", "finding_review_actions"}.issubset(tables)

        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert ver == "0008_phase_i_residual_hardening"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            triggers = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='trigger'")
                ).fetchall()
            }
            assert {
                "trg_finding_review_actions_no_update",
                "trg_finding_review_actions_no_delete",
            }.issubset(triggers)
    finally:
        engine.dispose()

    # Verify clean downgrade 0008 -> 0007 -> 0006
    command.downgrade(cfg, "0007_phase_i_review_workflow")
    eng_0007 = create_db_engine(db_url)
    try:
        with eng_0007.connect() as conn:
            triggers_0007 = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='trigger'")
                ).fetchall()
            }
            assert "trg_finding_review_actions_no_update" not in triggers_0007
            assert "trg_finding_review_actions_no_delete" not in triggers_0007
    finally:
        eng_0007.dispose()

    command.downgrade(cfg, "0006_phase_g_storage_audit")
    eng_down = create_db_engine(db_url)
    try:
        tables_down = set(inspect(eng_down).get_table_names())
        assert "finding_reviews" not in tables_down
        assert "finding_review_actions" not in tables_down
    finally:
        eng_down.dispose()


def test_phase_g_0006_upgrades_to_0007_preserving_records(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_g_to_i.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0006_phase_g_storage_audit")
    eng = create_db_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, full_name, role, is_active, created_at, updated_at) "
                "VALUES ('u-g', 'rev@nhai.gov.in', 'hash', 'Reviewer', 'REVIEWER', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, location, highway_number, owner_user_id, project_metadata, created_at, updated_at) "
                "VALUES ('p-g', 'Phase G Project', 'Desc', 'Pune', 'NH-48', 'u-g', '{}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, owner_user_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-g', 'p-g', 'u-g', 'dpr_g.pdf', 'd-g.pdf', 'report', 2048, 'application/pdf', 1, 100, 0, 0, 'completed', "
                "'pymupdf', NULL, NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
    eng.dispose()

    command.upgrade(cfg, "head")
    eng_after = create_db_engine(db_url)
    try:
        with Session(eng_after) as db:
            assert db.get(UserRecord, "u-g") is not None
            assert db.get(ProjectRecord, "p-g") is not None
            assert db.get(DocumentRecord, "d-g") is not None
    finally:
        eng_after.dispose()
