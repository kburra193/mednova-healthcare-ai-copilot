import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database import get_db, make_engine
from app.main import create_app
from app.synthetic.generator import DEFAULT_N_CLAIMS, DEFAULT_SEED, generate


@pytest.fixture(scope="session")
def engine(tmp_path_factory):
    """Full-size synthetic dataset (50,000 claims, seed 42) in a throwaway SQLite file."""
    path = tmp_path_factory.mktemp("db") / "test.db"
    eng = make_engine(f"sqlite:///{path.as_posix()}")
    generate(eng, n_claims=DEFAULT_N_CLAIMS, seed=DEFAULT_SEED)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def client(engine):
    app = create_app()
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def _get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    return TestClient(app)


@pytest.fixture()
def sql(engine):
    """Run raw SQL independently of the ORM/service layer, to cross-check API numbers."""
    from sqlalchemy import text

    def run(query: str, **params):
        with engine.connect() as conn:
            return conn.execute(text(query), params).all()

    return run


# ----------------------------- Phase 2 (ML) fixtures -----------------------------
from pathlib import Path  # noqa: E402

from app.ml.service import ModelService, get_model_service  # noqa: E402
from app.ml.training import TrainConfig, train  # noqa: E402


@pytest.fixture(scope="session")
def trained(engine, tmp_path_factory):
    """Train once (fast search) on the full 50,000-claim test database into a throwaway folder."""
    root = tmp_path_factory.mktemp("models")
    return train(engine, root, TrainConfig(seed=42, fast=True)), root


@pytest.fixture(scope="session")
def ml_client(engine, trained):
    result, _ = trained
    app = create_app()
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    svc = ModelService(result.model_dir)

    def _get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    app.dependency_overrides[get_model_service] = lambda: svc
    return TestClient(app)
