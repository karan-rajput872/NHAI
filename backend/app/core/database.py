"""SQLAlchemy 2.x database engine, session management, and SQLite PRAGMA setup."""

from collections.abc import Generator
from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings, normalize_database_url


class Base(DeclarativeBase):
    """Base class for all ORM models."""


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enable SQLite foreign key constraints and safe concurrency PRAGMAs."""
    module_name = type(dbapi_connection).__module__
    if "sqlite3" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def create_db_engine(
    database_url: str,
    pool_size: int = 5,
    max_overflow: int = 10,
    pool_timeout: int = 30,
    pool_recycle: int = 1800,
    pool_pre_ping: bool = True,
    connect_timeout: int = 10,
    sql_echo: bool = False,
) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or PostgreSQL/other backends."""
    normalized_url = normalize_database_url(database_url, ensure_sqlite_parent=False)
    if normalized_url.startswith("sqlite"):
        return create_engine(
            normalized_url,
            connect_args={"check_same_thread": False},
            echo=sql_echo,
            future=True,
        )
    return create_engine(
        normalized_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_recycle=pool_recycle,
        pool_pre_ping=pool_pre_ping,
        connect_args={"connect_timeout": connect_timeout},
        echo=sql_echo,
        future=True,
    )


_settings = get_settings()
engine = create_db_engine(
    _settings.resolved_database_url,
    pool_size=_settings.db_pool_size,
    max_overflow=_settings.db_max_overflow,
    pool_timeout=_settings.db_pool_timeout,
    pool_recycle=_settings.db_pool_recycle,
    pool_pre_ping=_settings.db_pool_pre_ping,
    connect_timeout=_settings.db_connect_timeout,
    sql_echo=_settings.sql_echo,
)
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables and apply safe additive schema migrations if needed."""
    import app.models.auth_session  # noqa: F401
    import app.models.document  # noqa: F401
    import app.models.extracted_entity  # noqa: F401
    import app.models.finding_review  # noqa: F401
    import app.models.observation  # noqa: F401
    import app.models.page  # noqa: F401
    import app.models.project  # noqa: F401
    import app.models.project_membership  # noqa: F401
    import app.models.risk_intelligence  # noqa: F401
    import app.models.standard_source  # noqa: F401
    import app.models.storage_audit  # noqa: F401
    import app.models.table  # noqa: F401
    import app.models.user  # noqa: F401
    import app.models.validation_result  # noqa: F401

    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)

    # Safe, non-destructive additive migration for existing SQLite/SQL databases
    # created before documents.project_id existed.
    inspector = inspect(active_engine)
    if inspector.has_table("projects"):
        proj_cols = {col["name"] for col in inspector.get_columns("projects")}
        if "owner_user_id" not in proj_cols:
            with active_engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE projects ADD COLUMN owner_user_id VARCHAR(36) "
                        "REFERENCES users(id) ON DELETE SET NULL"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_projects_owner_user_id "
                        "ON projects (owner_user_id)"
                    )
                )

    if inspector.has_table("documents"):
        columns = {col["name"] for col in inspector.get_columns("documents")}
        if "project_id" not in columns:
            with active_engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE documents ADD COLUMN project_id VARCHAR(36) "
                        "REFERENCES projects(id) ON DELETE SET NULL"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_documents_project_id "
                        "ON documents (project_id)"
                    )
                )
        if "owner_user_id" not in columns:
            with active_engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE documents ADD COLUMN owner_user_id VARCHAR(36) "
                        "REFERENCES users(id) ON DELETE SET NULL"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_documents_owner_user_id "
                        "ON documents (owner_user_id)"
                    )
                )

    if inspector.has_table("validation_results"):
        val_cols = {col["name"] for col in inspector.get_columns("validation_results")}
        if "project_id" not in val_cols:
            with active_engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE validation_results ADD COLUMN project_id VARCHAR(36) "
                        "REFERENCES projects(id) ON DELETE SET NULL"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX IF NOT EXISTS ix_validation_results_project_id "
                        "ON validation_results (project_id)"
                    )
                )

    if inspector.has_table("document_pages"):
        page_cols = {col["name"] for col in inspector.get_columns("document_pages")}
        if "layout_metadata" not in page_cols:
            with active_engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE document_pages ADD COLUMN layout_metadata JSON")
                )

    if active_engine.dialect.name == "sqlite" and inspector.has_table("finding_review_actions"):
        with active_engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TRIGGER IF NOT EXISTS trg_finding_review_actions_no_update
                    BEFORE UPDATE ON finding_review_actions
                    BEGIN
                        SELECT RAISE(ABORT, 'finding_review_actions is append-only and cannot be updated.');
                    END;
                    """
                )
            )
            conn.execute(
                text(
                    """
                    CREATE TRIGGER IF NOT EXISTS trg_finding_review_actions_no_delete
                    BEFORE DELETE ON finding_review_actions
                    WHEN EXISTS (SELECT 1 FROM finding_reviews WHERE id = OLD.review_id)
                    BEGIN
                        SELECT RAISE(ABORT, 'finding_review_actions is append-only and cannot be deleted directly.');
                    END;
                    """
                )
            )


def bootstrap_fresh_dev_db_if_empty(target_engine: Engine | None = None) -> str:
    """
    Bootstrap an empty fresh development database without altering existing or Alembic-managed schemas.

    Returns one of: "alembic_managed", "existing_unmanaged", or "bootstrapped_empty".
    """
    active_engine = target_engine or engine
    inspector = inspect(active_engine)
    existing_tables = set(inspector.get_table_names())

    if "alembic_version" in existing_tables:
        return "alembic_managed"

    if existing_tables:
        return "existing_unmanaged"

    init_db(active_engine)
    return "bootstrapped_empty"


def get_db() -> Generator[Session, None, None]:
    """Yield a database session with automatic rollback on unhandled errors."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
