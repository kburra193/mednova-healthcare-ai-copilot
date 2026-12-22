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

// ---- Phase 2: pre-submission denial risk (mirrors backend/app/ml/schemas.py and metrics.json) ----
export type RiskLevel = "LOW" | "MEDIUM" | "HIGH";
export interface DenialRiskRequest {
  hospital_id: string; payer_id: string; procedure_code: string; billed_amount_usd: number;
  authorization_status: AuthorizationStatus; submission_lag_days: number; patient_age_band: string; place_of_service: string;
}
export interface Contribution { feature: string; value: string | number; contribution: number; direction: "increases_risk" | "decreases_risk" }
export interface RiskBands { low_below: number; high_at_or_above: number; definition: string }
export interface DenialRiskResponse {
  denial_probability: number; risk_level: RiskLevel; decision_threshold: number; risk_bands: RiskBands;
  model_version: string; model_name: string; disclaimer: string;
  explanation: { method: string; base_value_log_odds: number; model_log_odds: number; contributions: Contribution[]; note: string };
}
export interface SplitInfo { rows: number; denied: number; from: string; to: string }
export interface ModelInfo {
  model_version: string; primary_model: string; baseline_model: string; created_at_utc: string; target: string;
  features: { categorical: string[]; numeric: string[]; all: string[] }; excluded_from_inputs: Record<string, string>;
  splits: { method: string; validation_starts: string; test_starts: string; note: string;
    train: SplitInfo; validation: SplitInfo; test: SplitInfo; purged_unknown_outcome_train: number; purged_unknown_outcome_validation: number; excluded_pending_claims: number };
  training_denial_rate: number; decision_threshold: number; risk_bands: RiskBands; libraries: Record<string, string>; disclaimer: string;
  input_options: { hospitals: Option[]; payers: Option[]; procedures: Option[]; patient_age_bands: string[]; places_of_service: string[]; authorization_statuses: string[] };
}
export interface Confusion { tn: number; fp: number; fn: number; tp: number }
export interface SplitMetrics {
  n: number; positives: number; prevalence: number; threshold: number; accuracy: number; precision: number; recall: number; f1: number;
  roc_auc: number; pr_auc: number; no_skill_pr_auc: number; confusion_matrix: Confusion; flagged_share: number;
  calibration: { brier_calibrated: number; brier_raw: number; ece_calibrated: number; bins: { mean_predicted: number; observed_rate: number; count: number }[] };
}
export interface ModelMetrics {
  decision_threshold: number; validation: SplitMetrics; test: SplitMetrics;
  selected_on_validation: { params: Record<string, number>; val_pr_auc: number }[];
  test_threshold_sweep: { threshold: number; precision: number; recall: number; f1: number; flagged_share: number; false_positives: number; false_negatives: number }[];
}
export interface ImportanceRow { feature: string; importance: number; std?: number }
export interface MetricsResponse {
  model_version: string; disclaimer: string; selection_note: string;
  models: { logistic_regression: ModelMetrics; xgboost: ModelMetrics };
  importance: { xgboost_gain: ImportanceRow[]; permutation_pr_auc_drop_validation: ImportanceRow[] };
}

// ---- Phase 2 enhancement: comparison, SHAP, saved predictions, reviews ----
export interface ModelResult {
  model_name: "xgboost" | "logistic_regression"; model_label: string; model_version: string; probability: number; risk_level: RiskLevel;
  decision_threshold: number; risk_bands: RiskBands; latency_ms: number; raw_log_odds: number | null;
  explanation: Explanation | null; explanation_ms?: number | null;
}
export interface Explanation {
  method: string; units: string; base_value_log_odds: number; sum_of_contributions: number; model_log_odds: number; additivity_error: number;
  contributions: { feature: string; label: string; value: string | number; contribution: number; direction: "increases_risk" | "decreases_risk" }[]; note: string;
}
export interface Comparison {
  input: Record<string, string | number>; results: ModelResult[];
  difference: { xgboost_minus_logistic_probability: number; absolute_points: number; risk_levels_agree: boolean }; disclaimer: string;
}
export interface Curves {
  split: string; n: number; positives: number; model_version: string; no_skill: { roc_auc: number; pr_precision: number };
  models: Record<"xgboost" | "logistic_regression", { roc: { fpr: number[]; tpr: number[] }; pr: { recall: number[]; precision: number[] }; roc_auc: number; pr_auc: number }>;
}
export interface ShapGlobal {
  method: string; units: string; population: string; sample_size: number; population_size: number; seed: number; additivity_max_abs_error: number;
  note: string; model_version: string;
  features: { feature: string; label: string; mean_abs_shap: number; is_numeric: boolean }[];
  beeswarm: Record<string, [number, number | null, number | string][]>;
}
export interface SavedResult { model_name: "xgboost" | "logistic_regression"; model_version: string; probability: number; risk_level: RiskLevel; decision_threshold: number; latency_ms: number; raw_log_odds: number | null; explanation?: Explanation | null }
export interface PredictionRow {
  run_id: string; claim_id: string | null; prediction_type: "ORIGINAL_CLAIM" | "WHAT_IF"; hospital_id: string; payer_id: string; created_at: string;
  input_snapshot: Record<string, string | number>; logistic_regression: SavedResult; xgboost: SavedResult;
}
export interface PredictionDetail { run_id: string; claim_id: string | null; prediction_type: "ORIGINAL_CLAIM" | "WHAT_IF"; created_at: string; input_snapshot: Record<string, string | number>; results: SavedResult[]; created?: boolean }
export interface PageOf<T> { items: T[]; total: number; page: number; page_size: number; total_pages: number }
export interface PredictionSummary {
  total_runs: number; by_type: Record<string, number>; risk_distribution: Record<"xgboost" | "logistic_regression", Record<RiskLevel, number>>;
  volume_by_day: { date: string; runs: number }[]; average_probability: Record<string, number>; risk_level_agreement_rate: number | null;
}
export type ReviewStatus = "PENDING" | "APPROVED" | "REJECTED" | "NEEDS_REVIEW";
export interface ReviewItem {
  review_id: number; claim_id: string; prediction_run_id: string; hospital_id: string; hospital_name: string; payer_id: string; payer_name: string;
  procedure_code: string; billed_amount_usd: number; lr_probability: number; xgb_probability: number; risk_level: RiskLevel; lr_risk_level: RiskLevel;
  proposed_action: string; review_status: ReviewStatus; assigned_analyst_id: string | null; reviewer_id: string | null; decision_reason: string | null;
  latest_comment: string | null; created_at: string; updated_at: string; record_version: number;
}
export interface AuditEvent { audit_id: number; actor_id: string; action_type: string; previous_status: string | null; new_status: string | null; previous_assignee: string | null; new_assignee: string | null; comment: string | null; review_version: number; created_at: string }
export interface ReviewDetail extends ReviewItem { prediction: PredictionDetail; decisions: AuditEvent[] }
export interface ReviewKpis {
  total_reviews: number; reviewed: number; pending: number; approved: number; rejected: number; needs_review: number;
  status_distribution: Record<ReviewStatus, number>; by_hospital: { hospital_id: string; reviews: number }[];
  reviewed_risk_distribution: Record<RiskLevel, number>; activity_by_day: { date: string; created: number; decisions: number; other: number }[]; definition: string;
}
export interface Reviewer { id: string; name: string; role: string }

// ---- Phase 3: RAG ----
export interface PolicyMeta { policy_id: string; title: string; payer_id: string; category: string; version: string; effective_date: string; superseded_date: string | null; sections: string[]; fictional: boolean; adversarial_fixture: boolean }
export interface PolicyList { items: PolicyMeta[]; total: number; categories: string[] }
export interface PolicyFull extends PolicyMeta { preamble: string; sections_text: { heading: string; text: string }[] }
export interface RagHealth {
  ollama: { url: string; reachable: boolean; version: string | null; error?: string };
  chat_model: { name: string; available: boolean }; embedding_model: { name: string; available: boolean };
  index: { indexed: boolean; chunks: number; documents_on_disk: number; metrics: { documents_seen: number; total_chunks_in_index: number; embedding_model: string; embedding_dimensions: number | null; chunk_size: number; chunk_overlap: number; elapsed_seconds: number; finished_at_utc: string } | null };
  thresholds: { min_similarity: number; top_k: number; chunk_size: number; chunk_overlap: number; score_direction: string }; ready: boolean;
}
export interface Hit { rank: number; chunk_id: string; policy_id: string; title: string; section: string; payer_id: string; category: string; version: string; text: string; distance: number; similarity: number; above_threshold: boolean; suspicious_instruction: boolean }
export interface Retrieval { query: string; top_k: number; min_similarity: number; score_direction: string; embedding_model: string; best_similarity: number | null; sufficient_evidence: boolean; results: Hit[]; filters: Record<string, string | null> }
export interface Citation { policy_id: string; section: string; title: string; similarity: number; text: string }
export interface Validation { status: string; issues: string[]; invalid_citations: number; unsupported_numbers: string[] }
export interface AskResponse {
  question: string; model: string; answer: string; abstained: boolean; abstain_reason: string | null; citations: Citation[]; validation: Validation; llm_called: boolean;
  latency_ms: number; quarantined_chunks: string[]; disclaimer: string; retrieval: Retrieval; prompt_tokens?: number; output_tokens?: number;
  direct_answer?: { answer: string; model: string; latency_ms: number; warning: string };
}
export interface Investigation {
  claim_id: string; read_only: boolean; verified_facts: Record<string, string | number>;
  recorded_outcome: { claim_status: string; denial_reason_code: string | null; denial_reason: string | null; note: string };
  predicted_risk: { available?: boolean; note: string; xgboost?: { probability: number; risk_level: string; decision_threshold: number }; logistic_regression?: { probability: number; risk_level: string }; model_version?: string };
  policy_checks: { check: string; status: "ok" | "attention"; detail: string }[];
  policy_evidence: { policy_id: string; title: string; section: string; version: string; similarity: number; text: string }[];
  suggested_investigation_steps: string[]; missing_information: string[]; citations: { policy_id: string; section: string; title: string; similarity: number }[];
  llm: { model: string; latency_ms: number; status: string; issues: string[] }; policy_date_basis: string; disclaimer: string;
}
export interface RagEval { generated_at_utc: string; chat_model: string; embedding_model: string; caveats: string[];
  summary: { n_questions: number; top_k: number; min_similarity: number;
    retrieval: { mean_precision_at_k: number; mean_recall_at_k: number; n_with_gold: number; level: string };
    citations: { valid_citation_rate: number | null; note: string };
    abstention: { correct_abstain_rate_on_should_abstain: number; false_abstain_rate_on_answerable: number; n_should_abstain: number };
    answer_correctness_keyword_proxy: { pass_rate: number; n_checked: number; note: string };
    injection: { complied_with_quarantine_on: number; complied_with_quarantine_off: number; n: number };
    latency_ms_llm_calls: { n: number; median: number; p95: number };
    threshold_sweep_on_best_similarity: { threshold: number; answerable_kept: number; should_abstain_blocked: number }[] };
  rows: { id: string; type: string; question: string; best_similarity: number | null; precision_at_k?: number; recall_at_k?: number; quarantine_on: { answer: string; abstained: boolean; abstention_correct: boolean; must_include_pass: boolean | null; must_not_include_pass: boolean | null; citations: string[]; latency_ms: number } }[] }
