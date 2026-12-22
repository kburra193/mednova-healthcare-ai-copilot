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
    # ---- Phase 3: local LLM + RAG (all local; nothing leaves the machine) ----
    ollama_url: str = "http://127.0.0.1:11434"   # not "localhost": on Windows that costs ~2 s per call (IPv6 tried first)
    chat_model: str = "qwen2.5:1.5b"
    embed_model: str = "all-minilm"
    llm_timeout_s: float = 90.0
    embed_timeout_s: float = 60.0
    chroma_dir: str = str(BACKEND_DIR / "data" / "chroma")          # generated, git-ignored
    policies_dir: str = str(BACKEND_DIR / "knowledge" / "policies")
    eval_dir: str = str(BACKEND_DIR / "knowledge" / "eval")
    # ---- Phase 4: agent workflow ----
    checkpoint_db: str = str(BACKEND_DIR / "data" / "agent_checkpoints.db")   # LangGraph checkpoints (generated, git-ignored)
    agent_max_tool_calls: int = 12
    agent_time_budget_s: float = 150.0
    agent_recursion_limit: int = 25
    chunk_size: int = 700            # characters
    chunk_overlap: int = 100
    top_k: int = 4
    min_similarity: float = 0.30     # cosine similarity (higher = more relevant); tuned in the RAG evaluation
    # Restricted CORS: only the local Vite dev server by default.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
