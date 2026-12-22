"""Application settings (environment-driven, no secrets required in Phase 1)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MEDNOVA_", env_file=".env", extra="ignore")

    app_name: str = "MedNova Healthcare AI Operations Copilot API"
    app_version: str = "0.1.0-phase1"
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'mednova.db').as_posix()}"
    model_dir: str = str(BACKEND_DIR / "models")   # versioned ML artifacts (generated, git-ignored)
    # Restricted CORS: only the local Vite dev server by default.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
