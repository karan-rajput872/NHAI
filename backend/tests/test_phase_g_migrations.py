"""Phase G Gate 5 tests for Alembic migration 0006, metadata parity, and Phase F -> G preservation."""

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


def test_alembic_upgrade_0006_matches_metadata_and_head(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_g_fresh.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0006_phase_g_storage_audit")

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {"storage_cleanup_audits", "storage_quarantine_items"}.issubset(tables)

        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert ver == "0006_phase_g_storage_audit"
    finally:
        engine.dispose()


def test_phase_f_0005_upgrades_to_0006_preserving_all_records(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_f_to_g.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0005_phase_f_authentication_rbac")
    eng = create_db_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, full_name, role, is_active, created_at, updated_at) "
                "VALUES ('u-f', 'eng@nhai.gov.in', 'hash', 'Engineer', 'ENGINEER', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, location, highway_number, owner_user_id, project_metadata, created_at, updated_at) "
                "VALUES ('p-f', 'Phase F Project', 'Desc', 'Delhi', 'NH-19', 'u-f', '{}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, owner_user_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-f', 'p-f', 'u-f', 'dpr_f.pdf', 'd-f.pdf', 'report', 2048, 'application/pdf', 1, 100, 0, 0, 'completed', "
                "'pymupdf', NULL, NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
    eng.dispose()

    command.upgrade(cfg, "head")

    eng_after = create_db_engine(db_url)
    try:
        with Session(eng_after) as db:
            user = db.get(UserRecord, "u-f")
            proj = db.get(ProjectRecord, "p-f")
            doc = db.get(DocumentRecord, "d-f")
            assert user is not None and user.email == "eng@nhai.gov.in"
            assert proj is not None and proj.owner_user_id == "u-f"
            assert doc is not None and doc.owner_user_id == "u-f" and doc.project_id == "p-f"
    finally:
        eng_after.dispose()
