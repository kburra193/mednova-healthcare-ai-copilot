from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import schemas
from app.config import get_settings
from app.database import get_db
from app.models import Claim

router = APIRouter(tags=["health"])


@router.get("/health", response_model=schemas.HealthResponse, summary="Application health")
def health(db: Session = Depends(get_db)) -> schemas.HealthResponse:
    version = get_settings().app_version
    try:
        db.execute(text("SELECT 1"))
        count = db.scalar(select(func.count()).select_from(Claim))
        return schemas.HealthResponse(status="ok", database="ok", version=version, claims_in_database=count)
    except Exception:  # database missing / not initialised
        return schemas.HealthResponse(status="degraded", database="unavailable", version=version)
