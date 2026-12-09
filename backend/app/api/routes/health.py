"""Liveness, readiness, dependency health, and admin operational diagnostics routes."""

from datetime import datetime, timezone
import logging
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.config import Settings, get_settings
from app.core.migrations import HEAD_REVISION, check_runtime_schema_compatibility
from app.services.object_storage_service import get_object_storage_adapter
from app.core.database import get_db
from app.document_processing.ocr_engine import OcrSettings, TesseractOcrEngine
from app.models.storage_audit import StorageQuarantineItemRecord
from app.models.user import UserRecord
from app.schemas.document import HealthResponse
from app.services.risk_explanation_service import get_explanation_provider

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
)
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse | JSONResponse:
    """Verify database connectivity via SELECT 1 and return service health."""
    timestamp = datetime.now(timezone.utc).isoformat()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.warning("Health check database connectivity probe failed.")
        payload = HealthResponse(
            status="unhealthy",
            database="unavailable",
            service=settings.app_name,
            version=settings.app_version,
            environment=settings.app_env,
            timestamp=timestamp,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    return HealthResponse(
        status="ok",
        database="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=timestamp,
    )


@router.get("/health/live", status_code=status.HTTP_200_OK)
def liveness_probe(settings: Settings = Depends(get_settings)) -> dict:
    """Process-level liveness probe (does not query external dependencies)."""
    return {
        "status": "alive",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready", status_code=status.HTTP_200_OK)
def readiness_probe(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    """Readiness probe verifying required DB/storage dependencies without leaking secrets."""
    timestamp = datetime.now(timezone.utc).isoformat()
    db_ok = False
    schema_compatible = False
    migration_current = False
    schema_info: dict = {}
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        schema_info = check_runtime_schema_compatibility(db.get_bind())
        schema_compatible = bool(schema_info.get("schema_compatible"))
        migration_current = bool(schema_info.get("migration_current"))
    except Exception:
        logger.warning("Readiness probe database check failed.")

    storage_ok = False
    try:
        if settings.uses_supabase_s3:
            adapter = get_object_storage_adapter(settings)
            storage_ok, _ = adapter.check_connectivity() if adapter else (False, "unconfigured")
        else:
            storage_ok = settings.resolved_upload_dir.exists() and settings.resolved_quarantine_dir.exists()
    except Exception:
        storage_ok = False

    ocr_status = TesseractOcrEngine(
        OcrSettings(
            enabled=settings.ocr_enabled,
            tesseract_cmd=settings.tesseract_cmd,
            languages=settings.ocr_languages,
        )
    ).check_availability()
    ai_configured = bool(settings.ai_provider_enabled and settings.ai_api_key.strip()) or (
        get_explanation_provider() is not None
    )

    warnings: list[str] = []
    if db_ok and not schema_compatible:
        warnings.append("Database schema is missing required tables or columns; run 'alembic upgrade head'.")
    elif db_ok and settings.is_production and not migration_current:
        warnings.append("Database migration revision is not at head; verify Alembic revision.")
    if settings.is_production and settings.uses_relative_upload_dir and not settings.uses_supabase_s3:
        warnings.append("Permanent upload storage uses a relative path; configure a persistent volume.")
    if settings.is_production and settings.uses_local_sqlite:
        warnings.append("Production is using local SQLite; configure external PostgreSQL for durability.")

    ready = (
        db_ok
        and storage_ok
        and schema_compatible
        and (migration_current or not settings.is_production)
    )
    storage_persistent = bool(settings.uses_supabase_s3 or not settings.uses_relative_upload_dir)
    payload = {
        "status": "ready" if ready else "not_ready",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
        "timestamp": timestamp,
        "dependencies": {
            "process": "alive",
            "database": "connected" if db_ok else "unavailable",
            "database_schema": (
                "unknown" if not db_ok else ("compatible" if schema_compatible else "incompatible")
            ),
            "migration": (
                "unknown"
                if not db_ok
                else (
                    "current"
                    if migration_current
                    else ("unmanaged_compatible" if schema_compatible and not settings.is_production else "pending_or_mismatch")
                )
            ),
            "storage": "available" if storage_ok else "unavailable",
            "storage_persistent": storage_persistent,
            "persistent_storage_configured": storage_persistent,
        },
        "optional_capabilities": {
            "ocr": "available" if ocr_status.available else "unavailable",
            "ai_provider": "configured" if ai_configured else "deterministic_fallback",
        },
        "warnings": warnings,
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )


@router.get("/admin/diagnostics", status_code=status.HTTP_200_OK)
def admin_diagnostics(
    _admin: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Secret-free administrative operational diagnostics."""
    db_connected = False
    current_revision: str | None = None
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
        row = db.execute(text("SELECT version_num FROM alembic_version LIMIT 1")).fetchone()
        if row:
            current_revision = str(row[0])
    except Exception:
        pass

    quarantine_count = 0
    try:
        quarantine_count = int(
            db.query(StorageQuarantineItemRecord)
            .filter(StorageQuarantineItemRecord.state == "QUARANTINED")
            .count()
        )
    except Exception:
        quarantine_count = 0

    ocr_status = TesseractOcrEngine(
        OcrSettings(
            enabled=settings.ocr_enabled,
            tesseract_cmd=settings.tesseract_cmd,
            languages=settings.ocr_languages,
        )
    ).check_availability()
    ai_hook = get_explanation_provider() is not None
    ai_configured = bool(settings.ai_provider_enabled and settings.ai_api_key.strip()) or ai_hook

    diag_warnings: list[str] = []
    if settings.uses_relative_upload_dir:
        diag_warnings.append("UPLOAD_STORAGE_DIR is relative; mount a persistent disk for permanent document storage.")
    if settings.is_production and settings.uses_local_sqlite:
        diag_warnings.append("SQLite active in production; external PostgreSQL is recommended.")

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "application": {
            "name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
        },
        "database": {
            "dialect": "sqlite" if settings.uses_local_sqlite else "postgresql",
            "connected": db_connected,
            "current_migration_revision": current_revision,
            "expected_head_revision": HEAD_REVISION,
            "migration_current": current_revision == HEAD_REVISION,
            "postgresql_runtime_status": (
                "blocked_by_external_prerequisite" if settings.uses_local_sqlite else "configured"
            ),
        },
        "storage": {
            "upload_dir_available": settings.resolved_upload_dir.exists(),
            "quarantine_dir_available": settings.resolved_quarantine_dir.exists(),
            "persistent_storage_configured": not settings.uses_relative_upload_dir,
            "cleanup_enabled": settings.storage_cleanup_enabled,
            "active_quarantined_items": quarantine_count,
        },
        "integrations": {
            "ocr": {
                "configured": settings.ocr_enabled,
                "available": ocr_status.available,
                "status": "available" if ocr_status.available else "unavailable",
            },
            "ai_provider": {
                "configured": ai_configured,
                "mode": "external_provider" if ai_configured else "deterministic_fallback",
            },
        },
        "warnings": diag_warnings,
    }
