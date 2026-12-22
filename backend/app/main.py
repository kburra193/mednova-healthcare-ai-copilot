"""MedNova Healthcare AI Operations Copilot - Phase 1 API (synthetic data only)."""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import register_error_handlers
from contextlib import asynccontextmanager

from app.database import get_engine
from app.db_init import ensure_operational_schema
from app.routers import agent, claims, mcp as mcp_router, dashboard, health, ml, predictions, rag, reviews


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Idempotent: creates only the missing prediction/review tables; claims data is never touched.
    try:
        ensure_operational_schema(get_engine())
    except Exception:  # pragma: no cover - DB not initialised yet; endpoints will report it
        pass
    yield
    from app import mcp_client
    mcp_client.shutdown()          # terminate the MCP server subprocess, if one was started


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan,
                  description="Phase 3 local-LLM RAG over fictional policies (read-only). Phase 1 foundation + Phase 2 denial-risk models, explainability, saved predictions and human review (simulated reviewers; no real auth). All data is synthetic and fictional.")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,   # restricted to the local dev frontend
        allow_methods=["GET", "POST", "OPTIONS"],  # POST only for ML scoring, saved predictions and reviews
        allow_headers=["Accept", "Content-Type"],
        allow_credentials=False,
    )
    register_error_handlers(app)
    app.include_router(health.router)                       # /health
    app.include_router(health.router, prefix="/api/v1")     # /api/v1/health
    for r in (dashboard.router, claims.router, ml.router, predictions.router, reviews.router, rag.router, agent.router, mcp_router.router):
        app.include_router(r, prefix="/api/v1")
    return app


app = create_app()
