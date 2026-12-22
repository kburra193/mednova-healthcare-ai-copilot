"""Pydantic schemas: tool inputs/outputs, intent result, structured recommendation."""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ClaimId = Annotated[str, StringConstraints(pattern=r"^CLM-\d{4,12}$")]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Intent(str, Enum):
    GET_CLAIM = "GET_CLAIM"                      # show facts about a claim
    PREDICT_RISK = "PREDICT_RISK"                # denial-risk estimate (+ explanation)
    EXPLAIN_POLICY = "EXPLAIN_POLICY"            # policy question, no claim needed
    INVESTIGATE_DENIAL = "INVESTIGATE_DENIAL"    # claim + risk + policy evidence + steps
    REVIEW_RECOMMENDATION = "REVIEW_RECOMMENDATION"  # investigate AND recommend a next action (optionally submit for review)
    REVIEW_STATUS = "REVIEW_STATUS"              # status of an existing review
    UNSUPPORTED = "UNSUPPORTED"


class IntentResult(Strict):
    intent: Intent
    confidence: float = Field(ge=0, le=1)
    reason: Annotated[str, StringConstraints(max_length=300)] = ""


# ------------------------------- tool I/O -------------------------------
class GetClaimIn(Strict):
    claim_id: ClaimId


class ClaimFactsOut(Strict):
    claim_id: str; hospital: str; payer_id: str; payer: str; payer_type: str; procedure_code: str; procedure: str; service_category: str
    requires_authorization: bool; authorization_status: str; billed_amount_usd: float; date_of_service: str; submission_date: str
    submission_lag_days: int; timely_filing_days: int; recorded_claim_status: str; recorded_denial_reason: str | None; recorded_denial_code: str | None = None


class SearchClaimsIn(Strict):
    hospital_id: Annotated[str | None, StringConstraints(pattern=r"^H\d{2}$")] = None
    payer_id: Annotated[str | None, StringConstraints(pattern=r"^P\d{2}$")] = None
    status: Literal["PAID", "DENIED", "PENDING"] | None = None
    authorization_status: Literal["NOT_REQUIRED", "OBTAINED", "NOT_OBTAINED"] | None = None
    limit: int = Field(5, ge=1, le=10)


class ClaimSummary(Strict):
    claim_id: str; hospital_id: str; payer_id: str; procedure_code: str; billed_amount_usd: float; status: str


class SearchClaimsOut(Strict):
    total: int; claims: list[ClaimSummary]


class ClaimOnlyIn(Strict):
    claim_id: ClaimId


class ModelScore(Strict):
    probability: float = Field(ge=0, le=1); risk_level: Literal["LOW", "MEDIUM", "HIGH"]; decision_threshold: float


class PredictionOut(Strict):
    claim_id: str; model_version: str; xgboost: ModelScore; logistic_regression: ModelScore
    note: str = "Model estimate from pre-submission fields only. It is not the claim outcome."


class Contribution(Strict):
    label: str; value: str | float | int; contribution: float


class ExplanationOut(Strict):
    claim_id: str; units: str; base_value_log_odds: float; model_log_odds: float; additivity_error: float
    top_contributions: list[Contribution]; note: str


class SearchPoliciesIn(Strict):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
    payer_id: Annotated[str | None, StringConstraints(pattern=r"^P\d{2}$")] = None
    as_of: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    top_k: int = Field(4, ge=1, le=6)


class PolicyHit(Strict):
    policy_id: str; section: str; title: str; payer_id: str; similarity: float; above_threshold: bool; suspicious_instruction: bool; text: str


class SearchPoliciesOut(Strict):
    query: str; best_similarity: float | None; sufficient_evidence: bool; hits: list[PolicyHit]


class InvestigateOut(Strict):
    claim_id: str; policy_checks: list[dict]; policy_evidence: list[dict]; suggested_investigation_steps: list[str]
    missing_information: list[str]; citations: list[dict]; llm_status: str; read_only: bool


class SavePredictionIn(Strict):
    claim_id: ClaimId
    idempotency_key: Annotated[str, StringConstraints(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")]


class SavePredictionOut(Strict):
    run_id: str; prediction_type: str; created: bool; xgboost_probability: float; xgboost_risk_level: str


class CreateReviewIn(Strict):
    prediction_run_id: Annotated[str, StringConstraints(min_length=36, max_length=36)]
    actor_id: Annotated[str, StringConstraints(pattern=r"^[a-z]+_\d{2}$")]
    comment: Annotated[str | None, StringConstraints(min_length=3, max_length=1000)] = None
    proposed_action: Annotated[str | None, StringConstraints(min_length=3, max_length=500)] = None


class ReviewOut(Strict):
    review_id: int; claim_id: str; review_status: str; record_version: int; proposed_action: str; assigned_analyst_id: str | None
    latest_comment: str | None = None; created: bool | None = None


class ReviewStatusIn(Strict):
    review_id: int | None = Field(None, ge=1)
    claim_id: ClaimId | None = None


# ------------------------------- recommendation -------------------------------
class Citation(Strict):
    policy_id: str; section: str


class LlmRecommendation(Strict):
    """What the LLM is allowed to author. Facts, probabilities and the proposed action are NOT in here: they come from verified state."""
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=700)]
    investigation_steps: Annotated[list[Short], Field(min_length=1, max_length=6)]
    missing_information: Annotated[list[Short], Field(max_length=6)] = []
    citations: list[Citation] = []
