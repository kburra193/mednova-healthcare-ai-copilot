"""Validated response schemas. Money fields are USD (two decimals); DB stores integer cents."""
from datetime import date

from pydantic import BaseModel, Field

from app.constants import AuthorizationStatus, ClaimStatus


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict] | dict | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class HealthResponse(BaseModel):
    status: str = Field(examples=["ok"])
    database: str = Field(description="'ok' if the database answers a query, else 'unavailable'")
    version: str
    claims_in_database: int | None = None
    data_notice: str = "All data is synthetic and fictional."


class DashboardSummary(BaseModel):
    total_claims: int
    paid_claims: int
    denied_claims: int
    pending_claims: int
    denial_rate: float = Field(description="denied / total claims, 0..1")
    adjudicated_denial_rate: float | None = Field(description="denied / (paid + denied), 0..1")
    total_billed_usd: float
    denied_billed_usd: float = Field(description="Billed amount on denied claims (revenue at risk)")
    paid_amount_usd: float
    average_billed_usd: float
    denied_missing_authorization: int


class HospitalDenial(BaseModel):
    hospital_id: str
    hospital_name: str
    total_claims: int
    denied_claims: int
    denial_rate: float
    denied_billed_usd: float


class ReasonDenial(BaseModel):
    reason_code: str
    description: str
    category: str
    denied_claims: int
    share_of_denials: float
    denied_billed_usd: float


class MonthlyDenial(BaseModel):
    month: str = Field(description="YYYY-MM of submission date")
    total_claims: int
    denied_claims: int
    denial_rate: float


class Option(BaseModel):
    value: str
    label: str


class FilterOptions(BaseModel):
    hospitals: list[Option]
    payers: list[Option]
    statuses: list[Option]
    denial_reasons: list[Option]
    authorization_statuses: list[Option]
    date_min: date | None
    date_max: date | None


class ClaimListItem(BaseModel):
    claim_id: str
    hospital_id: str
    hospital_name: str
    payer_id: str
    payer_name: str
    procedure_code: str
    procedure_description: str
    billed_amount_usd: float
    submission_date: date
    claim_status: ClaimStatus
    denial_reason_code: str | None
    denial_reason: str | None
    authorization_status: AuthorizationStatus


class ClaimPage(BaseModel):
    items: list[ClaimListItem]
    page: int
    page_size: int
    total_items: int
    total_pages: int


class SubmissionFeatures(BaseModel):
    """Known at submission time (safe as future ML features)."""
    hospital_id: str
    hospital_name: str
    payer_id: str
    payer_name: str
    payer_type: str
    timely_filing_days: int
    procedure_code: str
    procedure_description: str
    service_category: str
    requires_authorization: bool
    authorization_status: AuthorizationStatus
    diagnosis_code: str
    place_of_service: str
    patient_id: str
    patient_age_band: str
    billed_amount_usd: float
    date_of_service: date
    submission_date: date
    submission_lag_days: int


class ClaimOutcomeOut(BaseModel):
    """Learned after submission (labels). Must never be used as ML features."""
    claim_status: ClaimStatus
    denial_reason_code: str | None
    denial_reason: str | None
    denial_category: str | None
    adjudication_date: date | None
    paid_amount_usd: float | None


class ClaimDetail(BaseModel):
    claim_id: str
    synthetic: bool = True
    submission_features: SubmissionFeatures
    outcome: ClaimOutcomeOut
