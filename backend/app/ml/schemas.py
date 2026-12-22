from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.constants import AuthorizationStatus


class DenialRiskRequest(BaseModel):
    """Pre-submission inputs only. Unknown fields (for example claim_status) are rejected."""
    model_config = ConfigDict(extra="forbid", json_schema_extra={"example": {
        "hospital_id": "H04", "payer_id": "P03", "procedure_code": "PRC-1302", "billed_amount_usd": 2850.0,
        "authorization_status": "NOT_OBTAINED", "submission_lag_days": 12,
        "patient_age_band": "50-64", "place_of_service": "Outpatient Hospital"}})

    hospital_id: str = Field(max_length=8)
    payer_id: str = Field(max_length=8)
    procedure_code: str = Field(max_length=12)
    billed_amount_usd: float = Field(gt=0, le=1_000_000, description="USD")
    authorization_status: AuthorizationStatus
    submission_lag_days: int = Field(ge=0, le=730, description="Days from date of service to submission")
    patient_age_band: str = Field(max_length=10)
    place_of_service: str = Field(max_length=30)


class Contribution(BaseModel):
    feature: str
    label: str
    value: str | float | int
    contribution: float = Field(description="SHAP value in log-odds (pre-calibration); positive pushes predicted risk up")
    direction: Literal["increases_risk", "decreases_risk"]


class Explanation(BaseModel):
    method: str
    units: str
    base_value_log_odds: float
    sum_of_contributions: float
    model_log_odds: float = Field(description="Raw XGBoost output (log-odds), computed independently of the SHAP values")
    additivity_error: float = Field(description="|base + sum(contributions) - model_log_odds|; should be ~0")
    contributions: list[Contribution]
    note: str


class ModelResult(BaseModel):
    model_name: Literal["xgboost", "logistic_regression"]
    model_label: str
    model_version: str
    probability: float = Field(ge=0, le=1, description="Calibrated denial probability")
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    decision_threshold: float
    risk_bands: dict
    latency_ms: float = Field(description="Scoring time for this model (probability + raw output), milliseconds")
    raw_log_odds: float | None = Field(description="Raw model output in log-odds before calibration")
    explanation: Explanation | None = Field(description="SHAP explanation (XGBoost only)")
    explanation_ms: float | None


class Difference(BaseModel):
    xgboost_minus_logistic_probability: float
    absolute_points: float = Field(description="Absolute probability difference in percentage points")
    risk_levels_agree: bool


class ComparisonResponse(BaseModel):
    input: dict
    results: list[ModelResult]
    difference: Difference
    disclaimer: str


class DenialRiskResponse(BaseModel):
    denial_probability: float = Field(ge=0, le=1, description="Calibrated probability the claim is denied")
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    decision_threshold: float
    risk_bands: dict
    model_version: str
    model_name: str
    explanation: Explanation
    disclaimer: str


class ModelInfo(BaseModel):
    model_version: str
    primary_model: str
    baseline_model: str
    created_at_utc: str
    target: str
    features: dict
    excluded_from_inputs: dict
    splits: dict
    training_denial_rate: float
    decision_threshold: float
    risk_bands: dict
    input_options: dict
    libraries: dict
    disclaimer: str
