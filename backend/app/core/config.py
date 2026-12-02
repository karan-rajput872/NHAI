"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the DPR Intelligence API."""

    app_name: str = "DPR Intelligence API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_upload_size_mb: int = 25
    temp_upload_dir: str = ".tmp_uploads"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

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
        base_dir = Path(__file__).resolve().parents[2]
        temp_path = Path(self.temp_upload_dir)
        if not temp_path.is_absolute():
            temp_path = base_dir / temp_path
        temp_path.mkdir(parents=True, exist_ok=True)
        return temp_path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
