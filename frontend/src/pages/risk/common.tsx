import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Confusion, ImportanceRow, ModelMetrics } from "../../api/types";
import { num } from "../../lib";

export const NAVY = "#0b2545", TEAL = "#0e9aa7", SLATE = "#64748b", ALERT = "#b4233c", GREEN = "#2f8f5b", GRID = "#e2e8f0";
export const FEATURE_LABELS: Record<string, string> = {
  authorization_status: "Authorization status", missing_required_authorization: "Required authorization missing", lag_to_limit_ratio: "Submission lag / filing limit",
  filing_limit_exceeded: "Payer filing limit exceeded", submission_lag_days: "Submission lag (days)", billed_amount_usd: "Billed amount (USD)",
  procedure_code: "Procedure", service_category: "Service category", hospital_id: "Hospital", payer_id: "Payer", payer_type: "Payer type",
  patient_age_band: "Patient age band", place_of_service: "Place of service", timely_filing_days: "Payer filing limit (days)", requires_authorization: "Procedure requires authorization",
};
export const label = (f: string) => FEATURE_LABELS[f] ?? f;
export const MODEL_NAMES = { xgboost: "XGBoost (serving)", logistic_regression: "Logistic regression (baseline)" } as const;
export type ModelKey = keyof typeof MODEL_NAMES;
export const MODEL_COLOR: Record<ModelKey, string> = { logistic_regression: SLATE, xgboost: TEAL };
export function verdict(lr: ModelMetrics, x: ModelMetrics): string {
  const d = x.test.pr_auc - lr.test.pr_auc;
  const w = Math.abs(d) < 0.02 ? "XGBoost and the logistic-regression baseline performed about the same on the test set"
    : d > 0 ? "XGBoost outperformed the baseline on test PR-AUC" : "The logistic-regression baseline outperformed XGBoost on test PR-AUC";
  return `${w} (PR-AUC ${x.test.pr_auc.toFixed(3)} vs ${lr.test.pr_auc.toFixed(3)}).`;
}

export function tradeoff(c: Confusion): string {
  return `Of ${num(c.tp + c.fn)} claims that were actually denied, ${num(c.tp)} were flagged and ${num(c.fn)} were missed (false negatives: preventable denials that slip through). Of ${num(c.tn + c.fp)} claims that were paid, ${num(c.fp)} were flagged needlessly (false positives: wasted review effort).`;
}

export function Matrix({ c }: { c: Confusion }) {
  const cell = (v: number, t: string, tone: string) => <div className={`cm-cell ${tone}`}><strong>{num(v)}</strong><span>{t}</span></div>;
  return (
    <div className="cm" role="table" aria-label="Confusion matrix">
      <div className="cm-corner" /><div className="cm-h">Predicted: paid</div><div className="cm-h">Predicted: denied</div>
      <div className="cm-h cm-side">Actual: paid</div>{cell(c.tn, "true negatives", "good")}{cell(c.fp, "false positives", "bad")}
      <div className="cm-h cm-side">Actual: denied</div>{cell(c.fn, "false negatives", "bad")}{cell(c.tp, "true positives", "good")}
    </div>
  );
}

export function Importance({ rows, unit }: { rows: ImportanceRow[]; unit: string }) {
  const data = rows.slice(0, 10).map((r) => ({ ...r, name: label(r.feature) }));
  return (
    <>
      <div className="chart" role="img" aria-label="Bar chart of global feature importance">
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
            <CartesianGrid stroke={GRID} horizontal={false} />
            <XAxis type="number" tick={{ fill: SLATE, fontSize: 11 }} tickFormatter={(v: number) => v.toFixed(2)} />
            <YAxis type="category" dataKey="name" width={150} tick={{ fill: SLATE, fontSize: 11 }} />
            <Tooltip formatter={(v) => Number(v).toFixed(4)} />
            <Bar dataKey="importance" name="Importance" radius={[0, 4, 4, 0]} isAnimationActive={false}>
              {data.map((d, i) => <Cell key={d.feature} fill={i === 0 ? NAVY : TEAL} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="muted">Unit: {unit}. Correlated features (for example procedure, service category and “needs auth”) share credit, so a low score does not prove a feature is unimportant. This is global importance. The per-claim chart above explains a single prediction.</p>
    </>
  );
}
