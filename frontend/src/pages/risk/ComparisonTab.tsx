import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { MetricsResponse, ModelInfo } from "../../api/types";
import { Card, KpiCard } from "../../components/Ui";
import { fmtDate, num, pct } from "../../lib";
import { Link } from "react-router-dom";
import { GRID, MODEL_COLOR, MODEL_NAMES, SLATE, verdict, type ModelKey } from "./common";
import { Gate, useRisk } from "./RiskLayout";

const ORDER: ModelKey[] = ["logistic_regression", "xgboost"];

export function ComparisonTab() {
  const { metrics, info } = useRisk();
  return <Gate state={metrics} what="evaluation metrics">{(m) => <Body m={m} info={info} />}</Gate>;
}

function Body({ m, info }: { m: MetricsResponse; info: ModelInfo }) {
  const lr = m.models.logistic_regression, x = m.models.xgboost;
  const sp = info.splits;
  const rows: { name: string; get: (k: ModelKey) => number; fmt: (v: number) => string; better: "high" | "low" }[] = [
    { name: "Accuracy", get: (k) => m.models[k].test.accuracy, fmt: (v) => pct(v), better: "high" },
    { name: "Precision", get: (k) => m.models[k].test.precision, fmt: (v) => pct(v), better: "high" },
    { name: "Recall", get: (k) => m.models[k].test.recall, fmt: (v) => pct(v), better: "high" },
    { name: "F1", get: (k) => m.models[k].test.f1, fmt: (v) => v.toFixed(3), better: "high" },
    { name: "ROC-AUC", get: (k) => m.models[k].test.roc_auc, fmt: (v) => v.toFixed(3), better: "high" },
    { name: "PR-AUC", get: (k) => m.models[k].test.pr_auc, fmt: (v) => v.toFixed(3), better: "high" },
    { name: "Brier (calibrated)", get: (k) => m.models[k].test.calibration.brier_calibrated, fmt: (v) => v.toFixed(4), better: "low" },
    { name: "ECE (calibrated)", get: (k) => m.models[k].test.calibration.ece_calibrated, fmt: (v) => v.toFixed(4), better: "low" },
  ];
  const chart = rows.slice(0, 6).map((r) => ({ metric: r.name, "Logistic regression": r.get("logistic_regression"), XGBoost: r.get("xgboost") }));
  const target = 0.6;

  return (
    <>
      <div className="callout callout-info" role="note">
        <strong>All values below are measured on the held-out test period ({num(x.test.n)} claims submitted on or after {fmtDate(sp.test_starts)}; {num(x.test.positives)} denied)</strong>
        <span>Synthetic data. Thresholds, calibration and hyper-parameters were chosen on validation data only; the test set was scored once.</span>
      </div>

      <div className="grid-2">
        {ORDER.map((k) => (
          <Card key={k} title={MODEL_NAMES[k]} subtitle={`Version ${m.model_version} · threshold ${pct(m.models[k].decision_threshold)} · train ${num(sp.train.rows)} / test ${num(sp.test.rows)} claims`}>
            <div className="kpi-grid kpi-grid-sm">
              {rows.map((r) => {
                const other = r.get(k === "xgboost" ? "logistic_regression" : "xgboost"), mine = r.get(k);
                const best = r.better === "high" ? mine >= other : mine <= other;
                return <KpiCard key={r.name} label={r.name} value={r.fmt(mine)} tone={best ? "teal" : "slate"} hint={best ? "better or equal" : undefined} />;
              })}
            </div>
          </Card>
        ))}
      </div>

      <Card title="Test-set metrics, side by side" subtitle="Each metric uses that model's own validation-chosen threshold, except ROC-AUC, PR-AUC, Brier and ECE, which do not depend on it.">
        <div className="chart" role="img" aria-label="Grouped bar chart comparing the two models on six test metrics">
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={chart} margin={{ top: 8, right: 16, left: 0, bottom: 4 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="metric" tick={{ fill: SLATE, fontSize: 12 }} /><YAxis domain={[0, 1]} tick={{ fill: SLATE, fontSize: 11 }} />
              <Tooltip formatter={(v) => Number(v).toFixed(3)} /><Legend />
              <Bar dataKey="Logistic regression" fill={MODEL_COLOR.logistic_regression} isAnimationActive={false} />
              <Bar dataKey="XGBoost" fill={MODEL_COLOR.xgboost} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="muted">Accuracy looks high for both models only because {pct(1 - x.test.prevalence)} of test claims were paid: a model that never flags anything would score {pct(1 - x.test.prevalence)}. On imbalanced data, judge the models on precision, recall and PR-AUC (no-skill PR-AUC here is {x.test.no_skill_pr_auc.toFixed(3)}).</p>
      </Card>

      <Card title="Engineering conclusion">
        <ul className="plain-list">
          <li><strong>{verdict(lr, x)}</strong> The logistic-regression baseline was comparable or slightly better on ranking metrics (ROC-AUC {lr.test.roc_auc.toFixed(3)} vs {x.test.roc_auc.toFixed(3)}), so XGBoost did <em>not</em> demonstrate an advantage on this synthetic data.</li>
          <li>XGBoost is kept as the <strong>serving / demonstration model</strong> because it is the architecture this project is built to extend (native TreeSHAP explanations, room for non-linear and interaction effects in richer data). The logistic regression stays as the transparent baseline every future model must beat. It was not selected for outperforming.</li>
          <li>The proposed recall target ({pct(target, 0)}) was <strong>missed</strong>: test recall is {pct(x.test.recall)} for XGBoost and {pct(lr.test.recall)} for logistic regression at their max-F1 thresholds. Reaching high recall means lowering the threshold, which sharply increases flagged claims (see the threshold trade-off on the Model Evaluation tab).</li>
          <li>Both models are well calibrated on test (ECE {lr.test.calibration.ece_calibrated.toFixed(3)} and {x.test.calibration.ece_calibrated.toFixed(3)}), so the probabilities are usable as probabilities even though the discrimination is modest.</li>
        </ul>
        <p className="muted">Compare the two models on one claim in <Link to="/risk">Risk Prediction</Link>. Limits: synthetic data with a generating process that is largely additive, so a linear model captures most of the signal. This says nothing about real claims.</p>
      </Card>
    </>
  );
}
