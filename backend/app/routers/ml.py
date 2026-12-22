from fastapi import APIRouter, Depends

from app.errors import ApiError  # noqa: F401
from app.ml.schemas import ComparisonResponse, DenialRiskRequest, DenialRiskResponse, ModelInfo
from app.ml.service import ModelService, get_model_service
from app.schemas import ErrorResponse

router = APIRouter(prefix="/ml/denial-risk", tags=["ml: pre-submission denial risk"])
_503 = {503: {"model": ErrorResponse, "description": "No trained model artifact is available"}}


@router.post("/predict", response_model=DenialRiskResponse, responses=_503 | {422: {"model": ErrorResponse}},
             summary="Predict the probability that a claim will be denied, before submission")
def predict(req: DenialRiskRequest, svc: ModelService = Depends(get_model_service)):
    return svc.predict(req.model_dump())


@router.get("/model", response_model=ModelInfo, responses=_503, summary="Model version, features, splits and risk bands")
def model_info(svc: ModelService = Depends(get_model_service)):
    return svc.metadata


@router.get("/metrics", responses=_503, summary="Measured evaluation metrics for both models (validation and test)")
def metrics(svc: ModelService = Depends(get_model_service)):
    return svc.metrics


@router.post("/compare", response_model=ComparisonResponse, responses=_503 | {422: {"model": ErrorResponse}},
             summary="Run BOTH models on the same validated input (stores nothing)")
def compare(req: DenialRiskRequest, svc: ModelService = Depends(get_model_service)):
    return svc.compare(req.model_dump())


@router.get("/curves", responses=_503, summary="ROC and precision-recall curves on the held-out test period, both models")
def curves(svc: ModelService = Depends(get_model_service)):
    return svc.curves()


@router.get("/shap/global", responses=_503, summary="Global SHAP importance and beeswarm data (seeded test-period sample)")
def shap_global(svc: ModelService = Depends(get_model_service)):
    return svc.shap_global()
