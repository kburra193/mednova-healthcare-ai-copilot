"""MedNova Healthcare AI Operations Copilot - Phase 1 API (synthetic data only)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import register_error_handlers
from app.routers import claims, dashboard, health


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version,
                  description="Phase 1 foundation. All data is synthetic and fictional.")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,   # restricted to the local dev frontend
        allow_methods=["GET", "OPTIONS"],       # Phase 1 API is read-only
        allow_headers=["Accept", "Content-Type"],
        allow_credentials=False,
    )
    register_error_handlers(app)
    app.include_router(health.router)                       # /health
    app.include_router(health.router, prefix="/api/v1")     # /api/v1/health
    for r in (dashboard.router, claims.router):
        app.include_router(r, prefix="/api/v1")
    return app


app = create_app()
