"""SQLAlchemy 2.x database engine, session management, and SQLite PRAGMA setup."""

from collections.abc import Generator
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models."""


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enable SQLite foreign key constraints on every connection."""
    module_name = type(dbapi_connection).__module__
    if "sqlite3" in module_name:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or other backends."""
    connect_args = (
        {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    )
    return create_engine(
        database_url,
        connect_args=connect_args,
        future=True,
    )


_settings = get_settings()
engine = create_db_engine(_settings.resolved_database_url)
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    class_=Session,
)


def init_db(target_engine: Engine | None = None) -> None:
    """Create all database tables if they do not already exist."""
    import app.models.document  # noqa: F401
    import app.models.extracted_entity  # noqa: F401
    import app.models.observation  # noqa: F401
    import app.models.page  # noqa: F401
    import app.models.table  # noqa: F401
    import app.models.validation_result  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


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
