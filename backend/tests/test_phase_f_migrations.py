"""Phase F Gate 4 tests for Alembic migration 0005, metadata parity, and Phase D -> F preservation."""

from pathlib import Path
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT
from app.core.database import Base, create_db_engine
from app.core.migrations import HEAD_REVISION, verify_and_stamp_baseline
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
import app.models.document  # noqa: F401
import app.models.extracted_entity  # noqa: F401
import app.models.observation  # noqa: F401
import app.models.page  # noqa: F401
import app.models.project  # noqa: F401
import app.models.project_membership  # noqa: F401
import app.models.standard_source  # noqa: F401
import app.models.table  # noqa: F401
import app.models.user  # noqa: F401
import app.models.validation_result  # noqa: F401


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_0005_matches_metadata_and_head(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_f_fresh.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "head")
    assert HEAD_REVISION == "0005_phase_f_authentication_rbac"

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {"users", "project_memberships"}.issubset(tables)
        assert "owner_user_id" in {c["name"] for c in inspect(engine).get_columns("projects")}
        assert "owner_user_id" in {c["name"] for c in inspect(engine).get_columns("documents")}

        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert ver == "0005_phase_f_authentication_rbac"
            mc = MigrationContext.configure(conn)
            assert compare_metadata(mc, Base.metadata) == []
    finally:
        engine.dispose()


def test_phase_d_0004_upgrades_to_0005_preserving_all_records_unassigned(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_d_to_f.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0004_phase_d_layout_metadata")
    eng = create_db_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, location, highway_number, project_metadata, created_at, updated_at) "
                "VALUES ('p-d', 'Phase D Project', 'Desc', 'Jaipur', 'NH-48', '{\"lanes\": 6}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-d', 'p-d', 'dpr_d.pdf', 'd-d.pdf', 'report', 2048, 'application/pdf', 1, 100, 0, 0, 'completed', "
                "'pymupdf', NULL, NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
    eng.dispose()

    command.upgrade(cfg, "head")

    eng_after = create_db_engine(db_url)
    try:
        with Session(eng_after) as db:
            proj = db.get(ProjectRecord, "p-d")
            doc = db.get(DocumentRecord, "d-d")
            assert proj is not None and proj.owner_user_id is None and proj.name == "Phase D Project"
            assert doc is not None and doc.owner_user_id is None and doc.project_id == "p-d"
    finally:
        eng_after.dispose()
