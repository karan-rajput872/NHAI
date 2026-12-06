"""Alembic migration environment using centralized Settings and ORM metadata."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, inspect, pool

from app.core.config import get_settings, normalize_database_url
from app.core.database import Base

# Import all ORM model modules so Base.metadata is complete without calling create_app() or init_db().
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
import app.models.auth_session  # noqa: F401
import app.models.user  # noqa: F401
import app.models.validation_result  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_sqlalchemy_url() -> str:
    """Resolve URL from Alembic -x db_url=... / config override, or centralized Settings."""
    x_args = context.get_x_argument(as_dictionary=True)
    if "db_url" in x_args and x_args["db_url"]:
        return normalize_database_url(x_args["db_url"], ensure_sqlite_parent=True)

    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return normalize_database_url(configured, ensure_sqlite_parent=True)

    return get_settings().resolved_database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = _resolve_sqlalchemy_url()
    is_sqlite = url.startswith("sqlite")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=is_sqlite,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    url = _resolve_sqlalchemy_url()
    is_sqlite = url.startswith("sqlite")
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connect_args = {"check_same_thread": False} if is_sqlite else {}
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    with connectable.connect() as connection:
        if is_sqlite:
            # SQLite table-rebuild migrations (batch_alter_table) require foreign_keys=OFF
            # so DROP TABLE on a parent table does not trigger ON DELETE CASCADE data loss.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        else:
            # Alembic defaults alembic_version.version_num to VARCHAR(32), which truncates
            # longer revision IDs like 0003_phase_c_standards_and_validation_project (45 chars)
            # on PostgreSQL. Ensure VARCHAR(128) before running stamp/upgrade.
            if inspect(connection).has_table("alembic_version"):
                connection.exec_driver_sql(
                    "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)"
                )
            else:
                connection.exec_driver_sql(
                    "CREATE TABLE alembic_version ("
                    "version_num VARCHAR(128) NOT NULL, "
                    "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num))"
                )
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=is_sqlite,
            compare_type=True,
        )

        try:
            with context.begin_transaction():
                context.run_migrations()

            if is_sqlite:
                fk_violations = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                if fk_violations:
                    connection.rollback()
                    raise RuntimeError(f"SQLite foreign key check failed after migration: {fk_violations}")
        finally:
            if is_sqlite:
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
