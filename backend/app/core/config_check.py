"""Safe, non-mutating configuration validation command (Phase K)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pydantic import ValidationError

from app.core.config import Settings


def _mask_secret(value: str | None) -> str:
    if not value or not value.strip():
        return "<unset>"
    return f"*** (length={len(value.strip())})"


def validate_configuration(settings: Settings | None = None) -> dict:
    """Validate settings without mutating environment variables or touching databases."""
    errors: list[str] = []
    warnings: list[str] = []

    if settings is None:
        try:
            settings = Settings()
        except ValidationError as exc:
            for err in exc.errors():
                loc = ".".join(str(x) for x in err.get("loc", [])) or "settings"
                errors.append(f"{loc}: {err.get('msg', 'invalid configuration')}")
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "summary": {},
            }

    if not settings.cors_origin_list:
        errors.append("CORS_ORIGINS must include at least one allowed origin.")

    if settings.is_production:
        if settings.uses_local_sqlite:
            warnings.append(
                "APP_ENV=production is using SQLite; external PostgreSQL is recommended for multi-worker deployments."
            )
        if settings.uses_relative_upload_dir and not settings.uses_supabase_s3:
            warnings.append(
                "UPLOAD_STORAGE_DIR is relative; mount an absolute persistent volume or configure DOCUMENT_STORAGE_BACKEND=supabase_s3 in production."
            )
        if settings.sql_echo:
            warnings.append("SQL_ECHO=true is enabled in production; disable to avoid noisy logs.")
        if settings.storage_cleanup_enabled:
            warnings.append("STORAGE_CLEANUP_ENABLED=true is active; ensure quarantine retention policies are verified.")
    else:
        if not settings.jwt_secret_key.strip():
            warnings.append("JWT_SECRET_KEY is unset; using ephemeral per-process dev secret.")

    if settings.ai_provider_enabled and not settings.ai_api_key.strip():
        warnings.append("AI_PROVIDER_ENABLED=true without AI_API_KEY; deterministic fallback will be used.")

    if settings.ocr_enabled and settings.tesseract_cmd.strip():
        if not Path(settings.tesseract_cmd.strip()).exists():
            warnings.append("TESSERACT_CMD path does not exist on disk; OCR will be unavailable.")

    summary = {
        "app_env": settings.app_env,
        "database_url": settings.masked_database_url,
        "uses_sqlite": settings.uses_local_sqlite,
        "require_postgres_in_production": settings.require_postgres_in_production,
        "jwt_secret_key": _mask_secret(settings.jwt_secret_key),
        "jwt_algorithm": settings.jwt_algorithm,
        "cors_origins": settings.cors_origin_list,
        "max_upload_size_mb": settings.max_upload_size_mb,
        "document_storage_backend": settings.document_storage_backend,
        "supabase_s3_endpoint": settings.supabase_s3_endpoint.strip() or "<unset>",
        "supabase_s3_region": settings.supabase_s3_region.strip() or "<unset>",
        "supabase_s3_bucket": settings.supabase_s3_bucket.strip() or "<unset>",
        "supabase_s3_access_key_id": _mask_secret(settings.supabase_s3_access_key_id),
        "supabase_s3_secret_access_key": _mask_secret(settings.supabase_s3_secret_access_key),
        "storage_cleanup_enabled": settings.storage_cleanup_enabled,
        "ocr_enabled": settings.ocr_enabled,
        "ai_provider_enabled": settings.ai_provider_enabled,
        "ai_api_key": _mask_secret(settings.ai_api_key),
        "standards_admin_token": _mask_secret(settings.standards_admin_token),
        "rate_limit_auth_per_minute": settings.rate_limit_auth_per_minute,
    }

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": summary,
    }


def main() -> int:
    report = validate_configuration()
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
