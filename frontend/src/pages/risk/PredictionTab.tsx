import { useState, type FormEvent } from "react";
import { apiGet, apiPost } from "../../api/client";
import type { ClaimDetail, Comparison, ModelResult, PredictionDetail } from "../../api/types";
import { Empty, Loading } from "../../components/StateViews";
import { Card } from "../../components/Ui";
import { num, pct, titleCase } from "../../lib";
import { EMPTY_FORM, useRisk } from "./RiskLayout";
import { Link } from "react-router-dom";

export function PredictionTab() {
  const c = useRisk();
  const { form, setForm, info } = c;
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveErr, setSaveErr] = useState<string | null>(null);
  const o = info.input_options;
  const set = (k: keyof typeof EMPTY_FORM) => (e: { target: { value: string } }) => { setForm((f) => ({ ...f, [k]: e.target.value })); };

  async function loadClaim() {
    setLoadErr(null);
    try {
      const id = c.claimId.trim().toUpperCase();
      const d = await apiGet<ClaimDetail>(`/api/v1/claims/${encodeURIComponent(id)}`);
      const f = d.submission_features;
      setForm({ hospital_id: f.hospital_id, payer_id: f.payer_id, procedure_code: f.procedure_code, billed_amount_usd: String(f.billed_amount_usd),
        authorization_status: f.authorization_status, submission_lag_days: String(f.submission_lag_days), patient_age_band: f.patient_age_band, place_of_service: f.place_of_service });
      c.setActual(d.outcome); c.setLoadedClaim(d.claim_id); c.setComparison(null); c.setSaved(null); c.newKey(); setError(null);
    } catch (e) { setLoadErr((e as Error).message); c.setActual(null); c.setLoadedClaim(null); }
  }

  async function submit(ev: FormEvent) {
    ev.preventDefault(); setBusy(true); setError(null); setSaveErr(null);
    try {
      c.setComparison(await apiPost<Comparison>("/api/v1/ml/denial-risk/compare",
        { ...form, billed_amount_usd: Number(form.billed_amount_usd), submission_lag_days: Number(form.submission_lag_days) }));
      c.setSaved(null); c.newKey();
    } catch (e) { c.setComparison(null); setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function save() {
    if (!c.comparison) return;
    setSaving(true); setSaveErr(null);
    try {
      // The server recomputes both models from this input; only the input and an idempotency key are sent.
      c.setSaved(await apiPost<PredictionDetail>("/api/v1/predictions", {
        input: { ...form, billed_amount_usd: Number(form.billed_amount_usd), submission_lag_days: Number(form.submission_lag_days) },
        claim_id: c.loadedClaim, idempotency_key: c.saveKey }));
    } catch (e) { setSaveErr((e as Error).message); }
    finally { setSaving(false); }
  }

  const sel = (k: keyof typeof EMPTY_FORM, text: string, opts: { value: string; label: string }[]) => (
    <label className="field">{text}
      <select required value={form[k]} onChange={set(k)}><option value="" disabled>Select…</option>
        {opts.map((x) => <option key={x.value} value={x.value}>{x.label}</option>)}</select>
    </label>
  );
  const plain = (xs: string[]) => xs.map((x) => ({ value: x, label: x }));

  return (
    <div className="grid-2">
      <Card title="Pre-submission claim" subtitle="Load an existing synthetic claim, then optionally change any field for a what-if. The stored claim is never modified.">
        <div className="loader">
          <input aria-label="Claim ID" placeholder="e.g. CLM-0000356" value={c.claimId} onChange={(e) => c.setClaimId(e.target.value)} maxLength={11} />
          <button type="button" className="btn" onClick={loadClaim} disabled={!c.claimId.trim()}>Load claim</button>
        </div>
        {loadErr && <p className="inline-error" role="alert">{loadErr}</p>}
        {c.loadedClaim && <p className="muted">Loaded <strong>{c.loadedClaim}</strong>. If you change a field below, the saved prediction is labelled <strong>What-if</strong>.</p>}
        <form onSubmit={submit} className="risk-form">
          {sel("hospital_id", "Hospital", o.hospitals)}{sel("payer_id", "Payer", o.payers)}{sel("procedure_code", "Procedure", o.procedures)}
          <label className="field">Billed amount (USD)
            <input required type="number" min="0.01" max="1000000" step="0.01" value={form.billed_amount_usd} onChange={set("billed_amount_usd")} /></label>
          {sel("authorization_status", "Authorization status", o.authorization_statuses.map((s) => ({ value: s, label: titleCase(s) })))}
          <label className="field">Days from service to submission
            <input required type="number" min="0" max="730" step="1" value={form.submission_lag_days} onChange={set("submission_lag_days")} /></label>
          {sel("patient_age_band", "Patient age band", plain(o.patient_age_bands))}{sel("place_of_service", "Place of service", plain(o.places_of_service))}
          <div className="form-actions">
            <button className="btn btn-primary" type="submit" disabled={busy}>{busy ? "Comparing…" : "Compare Models"}</button>
            <button className="btn" type="button" onClick={() => { setForm(EMPTY_FORM); c.setComparison(null); c.setActual(null); c.setLoadedClaim(null); c.setSaved(null); setError(null); }}>Reset</button>
          </div>
        </form>
        {c.actual && <p className="muted">Reference only (not used by the models): this claim's recorded outcome is <strong>{c.actual.claim_status}</strong>{c.actual.denial_reason ? ` (${c.actual.denial_reason})` : ""}.</p>}
      </Card>

      <Card title="Prediction" subtitle="Both models run on the same validated input">
        {busy && <Loading label="Scoring claim with both models…" />}
        {error && <div className="state state-error" role="alert"><strong>Prediction failed</strong><span>{error}</span></div>}
        {!busy && !error && !c.comparison && <Empty title="No prediction yet" hint="Fill in the claim and press “Compare Models”." />}
        {c.comparison && !busy && (
          <>
            <div className="duo">{c.comparison.results.map((r) => <ResultBox key={r.model_name} r={r} />)}</div>
            <p className="muted">XGBoost − logistic regression: <strong>{c.comparison.difference.xgboost_minus_logistic_probability >= 0 ? "+" : ""}{(c.comparison.difference.xgboost_minus_logistic_probability * 100).toFixed(1)} percentage points</strong>.
              {" "}{c.comparison.difference.risk_levels_agree ? "Both models place this claim in the same risk class." : "The models place this claim in different risk classes (each uses its own threshold)."}
              {" "}See <Link to="/risk/explain">Explainable AI</Link> for the reasons.</p>
            <div className="form-actions">
              <button className="btn btn-primary" onClick={save} disabled={saving || !!c.saved}>{saving ? "Saving…" : c.saved ? "Saved" : "Save Prediction"}</button>
              {c.saved && <span className="pill pill-ok">Saved to history · {c.saved.prediction_type === "ORIGINAL_CLAIM" ? "original claim" : "what-if"} · run {c.saved.run_id.slice(0, 8)}</span>}
            </div>
            {saveErr && <p className="inline-error" role="alert">Not saved: {saveErr}</p>}
            {c.saved && <p className="muted">The server re-ran both models and stored the result. View it in <Link to="/history">Prediction History</Link>{c.saved.prediction_type === "ORIGINAL_CLAIM" ? <> or submit it from <Link to="/reviews">Claims Review</Link></> : <>. What-if predictions are exploratory and cannot be submitted for review</>}.</p>}
          </>
        )}
      </Card>
    </div>
  );
}

function ResultBox({ r }: { r: ModelResult }) {
  return (
    <div className="result-box">
      <strong>{r.model_label}{r.model_name === "xgboost" ? " (serving)" : " (baseline)"}</strong>
      <div className="big">{pct(r.probability)}</div>
      <span className={`risk risk-${r.risk_level.toLowerCase()}`}>{r.risk_level} RISK</span>
      <dl className="mini">
        <dt>Decision threshold</dt><dd>{pct(r.decision_threshold)}</dd>
        <dt>Latency</dt><dd>{r.latency_ms.toFixed(1)} ms</dd>
        <dt>Version</dt><dd>{r.model_version}</dd>
        <dt>Raw output</dt><dd>{r.raw_log_odds === null ? "n/a" : `${num(Number(r.raw_log_odds.toFixed(3)))} log-odds`}</dd>
      </dl>
    </div>
  );
}
