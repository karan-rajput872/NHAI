"""FastAPI application entry point for DPR Intelligence."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.documents import router as documents_router
from app.api.routes.extraction import router as extraction_router
from app.api.routes.health import router as health_router
from app.api.routes.observations import router as observations_router
from app.api.routes.reports import router as reports_router
from app.api.routes.validation import router as validation_router
from app.core.config import get_settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables on application startup."""
    init_db()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="NHAI Innovation Hackathon 8.0 — DPR Intelligence API",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    application.include_router(health_router, prefix=settings.api_v1_prefix)
    application.include_router(documents_router, prefix=settings.api_v1_prefix)
    application.include_router(extraction_router, prefix=settings.api_v1_prefix)
    application.include_router(validation_router, prefix=settings.api_v1_prefix)
    application.include_router(observations_router, prefix=settings.api_v1_prefix)
    application.include_router(reports_router, prefix=settings.api_v1_prefix)

    return application


app = create_app()
