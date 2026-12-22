"""Saved model predictions (persistence). The server recomputes everything; clients cannot supply probabilities."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import ApiError
from app.ml.service import ModelService, get_model_service
from app.schemas_ops import SavePredictionRequest
from app.services import predictions_service as svc

router = APIRouter(prefix="/predictions", tags=["predictions"])


def _filters(claim_id: Annotated[str | None, Query(max_length=20)] = None,
             prediction_type: Annotated[str | None, Query(pattern="^(ORIGINAL_CLAIM|WHAT_IF)$")] = None,
             risk_level: Annotated[str | None, Query(pattern="^(LOW|MEDIUM|HIGH)$", description="XGBoost risk class")] = None,
             hospital_id: Annotated[str | None, Query(pattern=r"^H\d{2}$")] = None,
             payer_id: Annotated[str | None, Query(pattern=r"^P\d{2}$")] = None,
             date_from: datetime | None = None, date_to: datetime | None = None,
             reviewable: Annotated[bool, Query(description="Only unmodified-claim predictions with no review yet")] = False) -> dict:
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "validation_error", "date_from must not be after date_to.")
    return dict(claim_id=claim_id, prediction_type=prediction_type, risk_level=risk_level, hospital_id=hospital_id,
                payer_id=payer_id, date_from=date_from, date_to=date_to, reviewable=reviewable)


Filters = Annotated[dict, Depends(_filters)]


@router.post("", summary="Save a prediction: the server recomputes BOTH models and stores run + results atomically")
def save(req: SavePredictionRequest, db: Session = Depends(get_db), model: ModelService = Depends(get_model_service)):
    data, created = svc.save_prediction(db, model, req.input.model_dump(), req.claim_id, req.idempotency_key)
    return JSONResponse(data | {"created": created}, status_code=201 if created else 200)


@router.get("", summary="Prediction history (paginated, filterable)")
def history(f: Filters, page: Annotated[int, Query(ge=1, le=100_000)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25,
            db: Session = Depends(get_db)):
    return svc.list_predictions(db, f, page, page_size)


@router.get("/summary", summary="Counts, risk distribution and volume over time")
def summary(db: Session = Depends(get_db)):
    return svc.summary(db)


@router.get("/export.csv", summary="CSV export of the filtered history (max 10,000 rows)")
def export(f: Filters, db: Session = Depends(get_db)):
    return Response(svc.export_csv(db, f), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="prediction_history.csv"'})


@router.get("/{run_id}", summary="One saved prediction with snapshot and SHAP explanation")
def one(run_id: str, db: Session = Depends(get_db)):
    return svc.detail(db, run_id)
