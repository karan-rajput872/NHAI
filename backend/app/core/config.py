"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_ROOT / ".env"


class Settings(BaseSettings):
    """Runtime settings for the DPR Intelligence API."""

    app_name: str = "DPR Intelligence API"
    app_version: str = "0.2.0"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_size_mb: int = Field(default=25, gt=0)
    temp_upload_dir: str = ".tmp_uploads"
    database_url: str = "sqlite:///./data/dpr_intelligence.db"
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_pre_ping: bool = True
    upload_storage_dir: str = "data/uploads"
    ocr_enabled: bool = True
    tesseract_cmd: str = ""
    ocr_languages: str = "eng"
    ocr_dpi: int = Field(default=200, ge=72, le=400)
    ocr_timeout_seconds: int = Field(default=30, ge=1, le=300)
    ocr_min_text_chars: int = Field(default=20, ge=0, le=500)
    standards_admin_verification_enabled: bool = False
    standards_admin_token: str = ""
    validation_min_entity_confidence: float = Field(default=0.65, ge=0.0, le=1.0)

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @model_validator(mode="after")
    def _validate_production_cors(self) -> "Settings":
        if self.is_production and "*" in self.cors_origin_list:
            raise ValueError(
                "Wildcard '*' CORS origin is not permitted when APP_ENV is production."
            )
        return self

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
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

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
    def resolved_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql://" + url.removeprefix("postgres://")
        if url.startswith("sqlite:///./"):
            rel_path = url.removeprefix("sqlite:///./")
            db_path = (BACKEND_ROOT / rel_path).resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{db_path.as_posix()}"
        if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
            raw_path = url.removeprefix("sqlite:///")
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                db_path = (BACKEND_ROOT / db_path).resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{db_path.as_posix()}"
        return url


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
