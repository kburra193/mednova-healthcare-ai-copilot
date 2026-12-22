// Mirrors backend/app/schemas.py. Money values are USD with two decimals.
export type ClaimStatus = "PAID" | "DENIED" | "PENDING";
export type AuthorizationStatus = "NOT_REQUIRED" | "OBTAINED" | "NOT_OBTAINED";

export interface HealthResponse { status: string; database: string; version: string; claims_in_database: number | null; data_notice: string }
export interface DashboardSummary {
  total_claims: number; paid_claims: number; denied_claims: number; pending_claims: number;
  denial_rate: number; adjudicated_denial_rate: number | null;
  total_billed_usd: number; denied_billed_usd: number; paid_amount_usd: number; average_billed_usd: number;
  denied_missing_authorization: number;
}
export interface HospitalDenial { hospital_id: string; hospital_name: string; total_claims: number; denied_claims: number; denial_rate: number; denied_billed_usd: number }
export interface ReasonDenial { reason_code: string; description: string; category: string; denied_claims: number; share_of_denials: number; denied_billed_usd: number }
export interface MonthlyDenial { month: string; total_claims: number; denied_claims: number; denial_rate: number }
export interface Option { value: string; label: string }
export interface FilterOptions { hospitals: Option[]; payers: Option[]; statuses: Option[]; denial_reasons: Option[]; authorization_statuses: Option[]; date_min: string | null; date_max: string | null }
export interface ClaimListItem {
  claim_id: string; hospital_id: string; hospital_name: string; payer_id: string; payer_name: string;
  procedure_code: string; procedure_description: string; billed_amount_usd: number; submission_date: string;
  claim_status: ClaimStatus; denial_reason_code: string | null; denial_reason: string | null; authorization_status: AuthorizationStatus;
}
export interface ClaimPage { items: ClaimListItem[]; page: number; page_size: number; total_items: number; total_pages: number }
export interface SubmissionFeatures {
  hospital_id: string; hospital_name: string; payer_id: string; payer_name: string; payer_type: string; timely_filing_days: number;
  procedure_code: string; procedure_description: string; service_category: string; requires_authorization: boolean;
  authorization_status: AuthorizationStatus; diagnosis_code: string; place_of_service: string; patient_id: string; patient_age_band: string;
  billed_amount_usd: number; date_of_service: string; submission_date: string; submission_lag_days: number;
}
export interface ClaimOutcome { claim_status: ClaimStatus; denial_reason_code: string | null; denial_reason: string | null; denial_category: string | null; adjudication_date: string | null; paid_amount_usd: number | null }
export interface ClaimDetail { claim_id: string; synthetic: boolean; submission_features: SubmissionFeatures; outcome: ClaimOutcome }
