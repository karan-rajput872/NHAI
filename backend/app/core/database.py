"""SQLAlchemy 2.x database engine, session management, and SQLite PRAGMA setup."""

from collections.abc import Generator
from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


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
    pool_pre_ping: bool = True,
) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or PostgreSQL/other backends."""
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )
    return create_engine(
        database_url,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=pool_pre_ping,
        future=True,
    )


_settings = get_settings()
engine = create_db_engine(
    _settings.resolved_database_url,
    pool_size=_settings.db_pool_size,
    max_overflow=_settings.db_max_overflow,
    pool_pre_ping=_settings.db_pool_pre_ping,
)
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables and apply safe additive schema migrations if needed."""
    import app.models.document  # noqa: F401
    import app.models.extracted_entity  # noqa: F401
    import app.models.observation  # noqa: F401
    import app.models.page  # noqa: F401
    import app.models.project  # noqa: F401
    import app.models.standard_source  # noqa: F401
    import app.models.table  # noqa: F401
    import app.models.validation_result  # noqa: F401

    active_engine = target_engine or engine
    Base.metadata.create_all(bind=active_engine)

    # Safe, non-destructive additive migration for existing SQLite/SQL databases
    # created before documents.project_id existed.
    inspector = inspect(active_engine)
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
