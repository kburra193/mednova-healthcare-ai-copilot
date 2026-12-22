import { useState } from "react";
import { NavLink, Outlet, useOutletContext } from "react-router-dom";
import type { ApiRequestError } from "../../api/client";
import { useApi, type ApiState } from "../../api/useApi";
import type { AuthorizationStatus, ClaimDetail, Comparison, MetricsResponse, ModelInfo, PredictionDetail } from "../../api/types";
import { ErrorState, Loading } from "../../components/StateViews";

export const EMPTY_FORM = {
  hospital_id: "", payer_id: "", procedure_code: "", billed_amount_usd: "", authorization_status: "OBTAINED" as AuthorizationStatus,
  submission_lag_days: "7", patient_age_band: "", place_of_service: "",
};
export type FormState = typeof EMPTY_FORM;

export interface RiskCtx {
  info: ModelInfo; metrics: ApiState<MetricsResponse>;
  form: FormState; setForm: (f: FormState | ((p: FormState) => FormState)) => void;
  claimId: string; setClaimId: (s: string) => void;
  loadedClaim: string | null; setLoadedClaim: (s: string | null) => void;
  actual: ClaimDetail["outcome"] | null; setActual: (a: ClaimDetail["outcome"] | null) => void;
  comparison: Comparison | null; setComparison: (c: Comparison | null) => void;
  saveKey: string; saved: PredictionDetail | null; setSaved: (p: PredictionDetail | null) => void; newKey: () => void;
}
export const useRisk = () => useOutletContext<RiskCtx>();

const TABS = [
  { to: "/risk", label: "Risk Prediction", end: true }, { to: "/risk/comparison", label: "Model Comparison", end: false },
  { to: "/risk/explain", label: "Explainable AI", end: false }, { to: "/risk/evaluation", label: "Model Evaluation", end: false },
];

export function RiskLayout() {
  const info = useApi<ModelInfo>("/api/v1/ml/denial-risk/model");
  const metrics = useApi<MetricsResponse>("/api/v1/ml/denial-risk/metrics");
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [claimId, setClaimId] = useState("");
  const [loadedClaim, setLoadedClaim] = useState<string | null>(null);
  const [actual, setActual] = useState<ClaimDetail["outcome"] | null>(null);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [saved, setSaved] = useState<PredictionDetail | null>(null);
  const [saveKey, setSaveKey] = useState(() => crypto.randomUUID());

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Denial Risk</h1>
          <p className="muted">Estimates the probability that a claim will be denied <strong>before it is submitted</strong>, using only information known at submission. Two models are scored on the same input; every number comes from the backend.</p>
        </div>
        <span className="pill pill-synthetic">Synthetic data</span>
      </div>
      <nav className="tabs" aria-label="Denial risk sections">
        {TABS.map((t) => <NavLink key={t.to} to={t.to} end={t.end} className={({ isActive }) => `tab ${isActive ? "active" : ""}`}>{t.label}</NavLink>)}
      </nav>
      {info.loading && !info.data && <Loading label="Loading model…" />}
      {info.error && <MissingModel error={info.error} onRetry={() => { info.reload(); metrics.reload(); }} />}
      {info.data && (
        <>
          <div className="callout callout-info" role="note">
            <strong>Model {info.data.model_version} · serving model: XGBoost · baseline: logistic regression</strong>
            <span>Trained {new Date(info.data.created_at_utc).toLocaleString()} · target: {info.data.target}</span>
            <span>{info.data.disclaimer}</span>
          </div>
          <Outlet context={{
            info: info.data, metrics, form, setForm, claimId, setClaimId, loadedClaim, setLoadedClaim, actual, setActual, comparison, setComparison,
            saveKey, saved, setSaved, newKey: () => setSaveKey(crypto.randomUUID()),
          } satisfies RiskCtx} />
        </>
      )}
    </>
  );
}

function MissingModel({ error, onRetry }: { error: ApiRequestError; onRetry: () => void }) {
  const missing = error.code === "model_not_available" || error.code === "model_artifact_invalid";
  return (
    <div className="state state-error" role="alert">
      <strong>{missing ? "No trained model is available" : "Could not load the model"}</strong>
      <span>{error.message}</span>
      {missing && <code className="cmd">cd backend; .\.venv\Scripts\python.exe -m scripts.train_model</code>}
      <button className="btn" onClick={onRetry}>Retry</button>
    </div>
  );
}

/** Shows a loading / error state until `state.data` exists, then renders children with the data. */
export function Gate<T>({ state, what, children }: { state: ApiState<T>; what: string; children: (d: T) => React.ReactNode }) {
  if (state.error) return <ErrorState error={state.error} onRetry={state.reload} />;
  if (!state.data) return <Loading label={`Loading ${what}…`} />;
  return <>{children(state.data)}</>;
}
