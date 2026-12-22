import { useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../../api/useApi";
import type { Curves, MetricsResponse, ModelInfo, ModelMetrics } from "../../api/types";
import { Card } from "../../components/Ui";
import { fmtDate, num, pct } from "../../lib";
import { GRID, Importance, MODEL_COLOR, MODEL_NAMES, Matrix, SLATE, tradeoff, type ModelKey } from "./common";
import { Gate, useRisk } from "./RiskLayout";

const KEYS: ModelKey[] = ["logistic_regression", "xgboost"];
const zip = (a: number[], b: number[]) => a.map((x, i) => ({ x, y: b[i] }));

export function EvaluationTab() {
  const { metrics, info } = useRisk();
  const curves = useApi<Curves>("/api/v1/ml/denial-risk/curves");
  return <Gate state={metrics} what="evaluation metrics">{(m) => <Body m={m} info={info} curves={curves} />}</Gate>;
}

function Body({ m, info, curves }: { m: MetricsResponse; info: ModelInfo; curves: ReturnType<typeof useApi<Curves>> }) {
  const [imp, setImp] = useState<"xgboost_gain" | "permutation_pr_auc_drop_validation">("permutation_pr_auc_drop_validation");
  const [which, setWhich] = useState<ModelKey>("xgboost");
  const cur: ModelMetrics = m.models[which];
  const sp = info.splits;
  const c = curves.data;
  return (
    <>
      <div className="callout callout-info" role="note">
        <strong>Held-out test period: {num(m.models.xgboost.test.n)} claims submitted on or after {fmtDate(sp.test_starts)}</strong>
        <span>Measurements of these models on <strong>synthetic</strong> data. They do not establish real-world accuracy.</span>
      </div>

      <div className="grid-2">
        {KEYS.map((k) => (
          <Card key={k} title={`Confusion matrix · ${MODEL_NAMES[k]}`} subtitle={`Test set, threshold ${pct(m.models[k].decision_threshold)} chosen on validation data`}>
            <Matrix c={m.models[k].test.confusion_matrix} /><p className="muted">{tradeoff(m.models[k].test.confusion_matrix)}</p>
          </Card>
        ))}
      </div>

      {curves.error && <p className="inline-error" role="alert">Curves unavailable: {curves.error.message}</p>}
      {c && (
        <>
          <div className="grid-2">
            <Card title="ROC curves (test)" subtitle={`Dashed line = no-skill (AUC 0.5). LR ${c.models.logistic_regression.roc_auc.toFixed(3)} · XGBoost ${c.models.xgboost.roc_auc.toFixed(3)}`}>
              <CurveChart xLabel="False positive rate" yLabel="True positive rate" lines={KEYS.map((k) => ({ key: k, pts: zip(c.models[k].roc.fpr, c.models[k].roc.tpr) }))}
                baseline={{ segment: [{ x: 0, y: 0 }, { x: 1, y: 1 }] }} />
            </Card>
            <Card title="Precision–recall curves (test)" subtitle={`Dashed line = prevalence ${pct(c.no_skill.pr_precision)} (no-skill). LR ${c.models.logistic_regression.pr_auc.toFixed(3)} · XGBoost ${c.models.xgboost.pr_auc.toFixed(3)}`}>
              <CurveChart xLabel="Recall" yLabel="Precision" lines={KEYS.map((k) => ({ key: k, pts: zip(c.models[k].pr.recall, c.models[k].pr.precision) }))}
                baseline={{ y: c.no_skill.pr_precision }} />
            </Card>
          </div>
        </>
      )}

      <Card title="Calibration (test)" subtitle="Observed denial rate vs predicted probability. A perfectly calibrated model follows the dashed diagonal."
        action={<select aria-label="Threshold table model" value={which} onChange={(e) => setWhich(e.target.value as ModelKey)}>{KEYS.map((k) => <option key={k} value={k}>{MODEL_NAMES[k]} (table below)</option>)}</select>}>
        <CurveChart xLabel="Mean predicted probability" yLabel="Observed denial rate" baseline={{ segment: [{ x: 0, y: 0 }, { x: 1, y: 1 }] }}
          lines={KEYS.map((k) => ({ key: k, pts: m.models[k].test.calibration.bins.map((b) => ({ x: b.mean_predicted, y: b.observed_rate })) }))} />
        <p className="muted">Brier (calibrated): LR {m.models.logistic_regression.test.calibration.brier_calibrated.toFixed(4)} · XGBoost {m.models.xgboost.test.calibration.brier_calibrated.toFixed(4)}. Raw scores are inflated by class weighting, so probabilities are recalibrated on validation data. Sparse bins are noisy.</p>
      </Card>

      <div className="grid-2">
        <Card title="Threshold trade-off (test, descriptive)" subtitle={`${MODEL_NAMES[which]}. Not used to choose the threshold.`}>
          <div className="table-wrap"><table className="table compact">
            <thead><tr><th className="r">Threshold</th><th className="r">Flagged</th><th className="r">Precision</th><th className="r">Recall</th><th className="r">False +</th><th className="r">False −</th></tr></thead>
            <tbody>{cur.test_threshold_sweep.map((s) => (
              <tr key={s.threshold}><td className="r">{s.threshold.toFixed(2)}</td><td className="r">{pct(s.flagged_share, 0)}</td><td className="r">{pct(s.precision, 0)}</td><td className="r">{pct(s.recall, 0)}</td><td className="r">{num(s.false_positives)}</td><td className="r">{num(s.false_negatives)}</td></tr>))}</tbody>
          </table></div>
          <p className="muted">Lower threshold: more denials caught, more needless reviews. Higher: fewer reviews, more preventable denials missed.</p>
        </Card>
        <Card title="Global feature importance (XGBoost)" subtitle="Gain / permutation. For SHAP see the Explainable AI tab."
          action={<select aria-label="Importance method" value={imp} onChange={(e) => setImp(e.target.value as typeof imp)}>
            <option value="permutation_pr_auc_drop_validation">Permutation (PR-AUC drop, validation)</option><option value="xgboost_gain">XGBoost total gain</option></select>}>
          <Importance rows={m.importance[imp]} unit={imp === "xgboost_gain" ? "share of total gain" : "drop in PR-AUC when the feature is shuffled"} />
        </Card>
      </div>

      <Card title="Data and splits" subtitle={sp.method}>
        <div className="table-wrap"><table className="table compact">
          <thead><tr><th>Split</th><th>Submitted</th><th className="r">Claims</th><th className="r">Denied</th><th className="r">Denial rate</th></tr></thead>
          <tbody>{(["train", "validation", "test"] as const).map((k) => (
            <tr key={k}><td>{k}</td><td>{fmtDate(sp[k].from)} – {fmtDate(sp[k].to)}</td><td className="r">{num(sp[k].rows)}</td><td className="r">{num(sp[k].denied)}</td><td className="r">{pct(sp[k].denied / sp[k].rows)}</td></tr>))}</tbody>
        </table></div>
        <p className="muted">{num(sp.excluded_pending_claims)} pending claims excluded (no known outcome). {num(sp.purged_unknown_outcome_train)} training and {num(sp.purged_unknown_outcome_validation)} validation claims dropped because their outcome was unknown when the next period began.</p>
      </Card>
    </>
  );
}

type Pt = { x: number; y: number };
type RefProps = { segment?: readonly [Pt, Pt]; y?: number };
function CurveChart({ lines, xLabel, yLabel, baseline }: { lines: { key: ModelKey; pts: { x: number; y: number }[] }[]; xLabel: string; yLabel: string; baseline: RefProps }) {
  return (
    <div className="chart" role="img" aria-label={`${yLabel} against ${xLabel} for both models`}>
      <ResponsiveContainer width="100%" height={280}>
        <LineChart margin={{ top: 8, right: 16, left: 0, bottom: 18 }}>
          <CartesianGrid stroke={GRID} />
          <XAxis type="number" dataKey="x" domain={[0, 1]} tickFormatter={(v: number) => v.toFixed(1)} tick={{ fill: SLATE, fontSize: 11 }} label={{ value: xLabel, position: "insideBottom", offset: -10, fontSize: 11, fill: SLATE }} />
          <YAxis type="number" domain={[0, 1]} tickFormatter={(v: number) => v.toFixed(1)} tick={{ fill: SLATE, fontSize: 11 }} />
          <Tooltip formatter={(v) => Number(v).toFixed(3)} /><Legend verticalAlign="top" height={24} />
          {baseline.segment && <ReferenceLine segment={baseline.segment} stroke={SLATE} strokeDasharray="5 4" />}
          {baseline.y !== undefined && <ReferenceLine y={baseline.y} stroke={SLATE} strokeDasharray="5 4" />}
          {lines.map((l) => <Line key={l.key} data={l.pts} dataKey="y" name={MODEL_NAMES[l.key]} stroke={MODEL_COLOR[l.key]} strokeWidth={2.2} dot={false} isAnimationActive={false} type="monotone" />)}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
