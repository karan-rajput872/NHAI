"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
import secrets
from urllib.parse import urlparse
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

_EPHEMERAL_DEV_JWT_SECRET = secrets.token_urlsafe(48)
_ALLOWED_JWT_ALGORITHMS = {"HS256"}


BACKEND_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_ROOT / ".env"


def normalize_database_url(
    raw_url: str,
    *,
    ensure_sqlite_parent: bool = False,
) -> str:
    """
    Normalize SQLite and PostgreSQL URLs safely using SQLAlchemy URL parsing.

    - Converts postgres://, postgresql://, and postgresql+psycopg2:// to postgresql+psycopg://
    - Preserves URL-encoded passwords, special characters, query parameters, and SSL options
    - Resolves relative SQLite paths against BACKEND_ROOT while keeping :memory: intact
    - Never includes credentials in raised ValueError messages
    """
    cleaned = (raw_url or "").strip()
    if not cleaned:
        raise ValueError("Database URL must not be empty.")

    try:
        parsed = make_url(cleaned)
    except ArgumentError as exc:
        raise ValueError("Invalid database URL format.") from exc

    driver = (parsed.drivername or "").lower()
    if driver in {"postgres", "postgresql", "postgresql+psycopg2"}:
        normalized = parsed.set(drivername="postgresql+psycopg")
        return normalized.render_as_string(hide_password=False)

    if driver == "postgresql+psycopg":
        return parsed.render_as_string(hide_password=False)

    if driver == "sqlite" or driver.startswith("sqlite+"):
        db_name = parsed.database
        if not db_name or db_name == ":memory:":
            return "sqlite:///:memory:"
        db_path = Path(db_name)
        if not db_path.is_absolute():
            db_path = (BACKEND_ROOT / db_path).resolve()
        if ensure_sqlite_parent:
            db_path.parent.mkdir(parents=True, exist_ok=True)
        normalized = parsed.set(database=db_path.as_posix())
        return normalized.render_as_string(hide_password=False)

    return parsed.render_as_string(hide_password=False)


class Settings(BaseSettings):
    """Runtime settings for the DPR Intelligence API."""

    app_name: str = "DPR Intelligence API"
    app_version: str = "0.2.0"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = ""
    max_upload_size_mb: int = Field(default=25, gt=0)
    temp_upload_dir: str = ".tmp_uploads"
    database_url: str = "sqlite:///./data/dpr_intelligence.db"
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_pool_pre_ping: bool = True
    db_connect_timeout: int = Field(default=10, ge=1, le=120)
    sql_echo: bool = False
    db_auto_init: bool | None = None
    upload_storage_dir: str = "data/uploads"
    storage_quarantine_dir: str = ""
    document_storage_backend: str = "local"
    supabase_s3_endpoint: str = ""
    supabase_s3_region: str = "ap-northeast-1"
    supabase_s3_bucket: str = ""
    supabase_s3_access_key_id: str = ""
    supabase_s3_secret_access_key: str = ""
    supabase_s3_connect_timeout_seconds: int = Field(default=10, ge=1, le=60)
    supabase_s3_read_timeout_seconds: int = Field(default=30, ge=1, le=300)
    supabase_s3_signed_url_expire_seconds: int = Field(default=300, ge=30, le=3600)
    storage_orphan_grace_period_hours: int = Field(default=72, ge=0, le=8760)
    storage_quarantine_retention_days: int = Field(default=30, ge=0, le=3650)
    storage_cleanup_enabled: bool = False
    storage_max_audit_items: int = Field(default=500, ge=1, le=10000)
    ocr_enabled: bool = True
    tesseract_cmd: str = ""
    ocr_languages: str = "eng"
    ocr_dpi: int = Field(default=200, ge=72, le=400)
    ocr_timeout_seconds: int = Field(default=30, ge=1, le=300)
    ocr_min_text_chars: int = Field(default=20, ge=0, le=500)
    standards_admin_verification_enabled: bool = False
    standards_admin_token: str = ""
    validation_min_entity_confidence: float = Field(default=0.65, ge=0.0, le=1.0)
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=30, ge=1, le=1440)
    refresh_token_expire_days: int = Field(default=1, ge=1, le=90)
    remember_me_expire_days: int = Field(default=30, ge=1, le=365)
    password_reset_expire_minutes: int = Field(default=30, ge=5, le=1440)
    email_verification_expire_hours: int = Field(default=24, ge=1, le=168)
    email_verification_required: bool = False
    google_oauth_client_id: str = ""
    google_oauth_client_ids: str = ""
    frontend_base_url: str = "http://localhost:5173"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    require_postgres_in_production: bool = False
    ai_provider_enabled: bool = False
    ai_provider_name: str = ""
    ai_api_key: str = ""
    rate_limit_auth_per_minute: int = Field(default=30, ge=1, le=1000)
    trust_proxy_headers: bool = False
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _validate_production_security(self) -> "Settings":
        if self.jwt_algorithm.strip().upper() not in _ALLOWED_JWT_ALGORITHMS:
            raise ValueError(
                f"Unsupported JWT_ALGORITHM '{self.jwt_algorithm}'. Allowed: {sorted(_ALLOWED_JWT_ALGORITHMS)}."
            )
        self.jwt_algorithm = self.jwt_algorithm.strip().upper()

        if self.is_production and "*" in self.cors_origin_list:
            raise ValueError(
                "Wildcard '*' CORS origin is not permitted when APP_ENV is production."
            )
        for origin in self.cors_origin_list:
            if origin == "*":
                continue
            parsed_origin = urlparse(origin)
            if (
                parsed_origin.scheme not in {"http", "https"}
                or not parsed_origin.netloc
                or parsed_origin.path not in {"", "/"}
                or parsed_origin.query
                or parsed_origin.fragment
            ):
                raise ValueError(
                    f"Invalid CORS origin '{origin}'. Provide scheme and host only (e.g. 'https://example.vercel.app')."
                )
        if self.is_production and self.cors_origin_regex.strip() in {".*", "^.*$"}:
            raise ValueError(
                "Unrestricted CORS_ORIGIN_REGEX is not permitted when APP_ENV is production."
            )
        if self.is_production:
            if self.require_postgres_in_production and self.uses_local_sqlite:
                raise ValueError(
                    "SQLite is not permitted when APP_ENV is production and REQUIRE_POSTGRES_IN_PRODUCTION is true."
                )
            secret = self.jwt_secret_key.strip()
            if len(secret) < 32 or secret.lower() in {
                "changeme",
                "secret",
                "replace_with_secure_random_secret",
                "dev-secret",
            }:
                raise ValueError(
                    "JWT_SECRET_KEY must be set to a strong secret (>= 32 characters) when APP_ENV is production."
                )
            if self.ai_provider_enabled and not self.ai_api_key.strip():
                raise ValueError(
                    "AI_API_KEY must be configured when AI_PROVIDER_ENABLED is true in production."
                )

        self.document_storage_backend = (self.document_storage_backend or "local").strip().lower()
        if self.document_storage_backend not in {"local", "supabase_s3"}:
            raise ValueError(
                f"Unsupported DOCUMENT_STORAGE_BACKEND '{self.document_storage_backend}'. Allowed: ['local', 'supabase_s3']."
            )
        if self.document_storage_backend == "supabase_s3":
            missing_s3: list[str] = []
            if not self.supabase_s3_endpoint.strip():
                missing_s3.append("SUPABASE_S3_ENDPOINT")
            if not self.supabase_s3_region.strip():
                missing_s3.append("SUPABASE_S3_REGION")
            if not self.supabase_s3_bucket.strip():
                missing_s3.append("SUPABASE_S3_BUCKET")
            if not self.supabase_s3_access_key_id.strip():
                missing_s3.append("SUPABASE_S3_ACCESS_KEY_ID")
            if not self.supabase_s3_secret_access_key.strip():
                missing_s3.append("SUPABASE_S3_SECRET_ACCESS_KEY")
            if missing_s3:
                raise ValueError(
                    f"Missing required Supabase S3 settings when DOCUMENT_STORAGE_BACKEND=supabase_s3: {', '.join(missing_s3)}."
                )
            endpoint_parsed = urlparse(self.supabase_s3_endpoint.strip())
            if endpoint_parsed.scheme not in {"http", "https"} or not endpoint_parsed.netloc:
                raise ValueError(
                    "SUPABASE_S3_ENDPOINT must be a valid http:// or https:// URL."
                )
        return self

    @property
    def uses_supabase_s3(self) -> bool:
        return self.document_storage_backend == "supabase_s3"

    @property
    def resolved_jwt_secret(self) -> str:
        """Return configured JWT secret, or an ephemeral per-process secret in non-production."""
        secret = self.jwt_secret_key.strip()
        if secret:
            return secret
        if self.is_production:
            raise ValueError("JWT_SECRET_KEY is required in production.")
        return _EPHEMERAL_DEV_JWT_SECRET

    @property
    def google_client_id_list(self) -> list[str]:
        ids: list[str] = []
        if self.google_oauth_client_id.strip():
            ids.append(self.google_oauth_client_id.strip())
        for item in self.google_oauth_client_ids.split(","):
            cleaned = item.strip()
            if cleaned and cleaned not in ids:
                ids.append(cleaned)
        return ids

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip() and self.smtp_from_email.strip())

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"prod", "production"}

    @property
    def uses_local_sqlite(self) -> bool:
        return self.resolved_database_url.startswith("sqlite")

    @property
    def uses_relative_upload_dir(self) -> bool:
        return not Path(self.upload_storage_dir).is_absolute()

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        seen: set[str] = set()
        origins: list[str] = []
        for raw in self.cors_origins.split(","):
            cleaned = raw.strip().rstrip("/")
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                origins.append(cleaned)
        return origins

    @property
    def resolved_temp_dir(self) -> Path:
        temp_path = Path(self.temp_upload_dir)
        if not temp_path.is_absolute():
            temp_path = BACKEND_ROOT / temp_path
        temp_path.mkdir(parents=True, exist_ok=True)
        return temp_path

    @property
    def resolved_upload_dir(self) -> Path:
        upload_path = Path(self.upload_storage_dir)
        if not upload_path.is_absolute():
            upload_path = BACKEND_ROOT / upload_path
        upload_path.mkdir(parents=True, exist_ok=True)
        return upload_path

    @property
    def resolved_quarantine_dir(self) -> Path:
        if self.storage_quarantine_dir.strip():
            q_path = Path(self.storage_quarantine_dir.strip())
            if not q_path.is_absolute():
                q_path = BACKEND_ROOT / q_path
        else:
            q_path = self.resolved_upload_dir / ".quarantine"
        q_path.mkdir(parents=True, exist_ok=True)
        return q_path

    @property
    def should_auto_init_db(self) -> bool:
        """Disable automatic create_all/migrations in production to prevent worker races."""
        if self.is_production:
            return False
        if self.db_auto_init is None:
            return True
        return bool(self.db_auto_init)

    @property
    def resolved_database_url(self) -> str:
        return normalize_database_url(self.database_url, ensure_sqlite_parent=True)

    @property
    def masked_database_url(self) -> str:
        return make_url(self.resolved_database_url).render_as_string(hide_password=True)


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
