"""FastAPI application entry point for DPR Intelligence."""

from contextlib import asynccontextmanager
import logging
import re
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes.admin_storage import router as admin_storage_router
from app.api.routes.auth import router as auth_router
from app.api.routes.documents import router as documents_router
from app.api.routes.extraction import router as extraction_router
from app.api.routes.health import router as health_router
from app.api.routes.observations import router as observations_router
from app.api.routes.projects import router as projects_router
from app.api.routes.reports import router as reports_router
from app.api.routes.reviews import router as reviews_router
from app.api.routes.risks import router as risks_router
from app.api.routes.standards import router as standards_router
from app.api.routes.users import router as users_router
from app.api.routes.validation import (
    catalogue_router as validation_catalogue_router,
    router as validation_router,
)
from app.core.config import get_settings
from app.core.database import bootstrap_fresh_dev_db_if_empty
from app.core.observability import (
    RequestCorrelationMiddleware,
    get_correlation_id,
    sanitize_correlation_id,
)


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables and log storage/DB readiness warnings on startup."""
    settings = get_settings()
    if settings.is_production and (
        settings.uses_local_sqlite or settings.uses_relative_upload_dir
    ):
        logger.warning(
            "Production environment is configured with local SQLite or relative upload storage; "
            "ensure a persistent volume is mounted or configure external PostgreSQL/storage."
        )
    if settings.should_auto_init_db:
        outcome = bootstrap_fresh_dev_db_if_empty()
        if outcome == "existing_unmanaged":
            logger.warning(
                "Existing non-Alembic database detected on startup; skipping automatic schema changes. "
                "Run 'python -m app.core.migrations --stamp' and 'alembic upgrade head' to adopt."
            )
    else:
        logger.info(
            "Automatic DB initialization is disabled; schema migrations must be applied via Alembic."
        )
    yield


def _cors_headers_for_request(request: Request, settings) -> dict[str, str]:
    """Return CORS response headers for an allowed Origin on error responses."""
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    if not origin:
        return {}
    allowed = origin in settings.cors_origin_list
    if not allowed and settings.cors_origin_regex.strip():
        allowed = bool(re.fullmatch(settings.cors_origin_regex.strip(), origin))
    if not allowed:
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Expose-Headers": "Content-Disposition",
        "Vary": "Origin",
    }


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="NHAI Innovation Hackathon 8.0 — DPR Intelligence API",
        lifespan=lifespan,
    )

    application.add_middleware(RequestCorrelationMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex.strip() or None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    application.include_router(health_router, prefix=settings.api_v1_prefix)
    application.include_router(auth_router, prefix=settings.api_v1_prefix)
    application.include_router(users_router, prefix=settings.api_v1_prefix)
    application.include_router(documents_router, prefix=settings.api_v1_prefix)
    application.include_router(extraction_router, prefix=settings.api_v1_prefix)
    application.include_router(validation_router, prefix=settings.api_v1_prefix)
    application.include_router(validation_catalogue_router, prefix=settings.api_v1_prefix)
    application.include_router(observations_router, prefix=settings.api_v1_prefix)
    application.include_router(projects_router, prefix=settings.api_v1_prefix)
    application.include_router(reports_router, prefix=settings.api_v1_prefix)
    application.include_router(reviews_router, prefix=settings.api_v1_prefix)
    application.include_router(risks_router, prefix=settings.api_v1_prefix)
    application.include_router(standards_router, prefix=settings.api_v1_prefix)
    application.include_router(admin_storage_router, prefix=settings.api_v1_prefix)

    @application.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        corr_id = get_correlation_id()
        if corr_id == "-":
            corr_id = sanitize_correlation_id(
                request.headers.get("x-request-id") or request.headers.get("x-correlation-id")
            )
        logger.exception(
            "Unhandled exception during %s %s (request_id=%s)",
            request.method,
            request.url.path,
            corr_id,
        )
        headers = {"X-Request-ID": corr_id}
        headers.update(_cors_headers_for_request(request, settings))
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error.", "request_id": corr_id},
            headers=headers,
        )

    return application


app = create_app()
