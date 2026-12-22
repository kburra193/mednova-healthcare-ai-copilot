import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from "recharts";
import { Link } from "react-router-dom";
import { useApi } from "../../api/useApi";
import type { ShapGlobal } from "../../api/types";
import { Empty } from "../../components/StateViews";
import { Card } from "../../components/Ui";
import { num, pct } from "../../lib";
import { ALERT, GREEN, GRID, NAVY, SLATE, TEAL } from "./common";
import { Gate, useRisk } from "./RiskLayout";

export function ExplainTab() {
  const { comparison } = useRisk();
  const g = useApi<ShapGlobal>("/api/v1/ml/denial-risk/shap/global");
  return (
    <>
      <div className="callout callout-info" role="note">
        <strong>How to read these charts</strong>
        <span>SHAP values are measured in <strong>log-odds before probability calibration</strong>, not in percentage points. A bar of +0.5 means “raises the model's raw score by 0.5 log-odds”, not “+0.5%”. They describe how this model, trained on synthetic data, produced a score. They are associations, not causes, and are different from XGBoost gain or permutation importance.</span>
      </div>
      <Local />
      {!comparison && <p className="muted">Run a prediction to see the per-claim chart.</p>}
      <Gate state={g} what="global SHAP">{(d) => <Global d={d} />}</Gate>
    </>
  );
}

function Local() {
  const { comparison } = useRisk();
  const xg = comparison?.results.find((r) => r.model_name === "xgboost");
  const e = xg?.explanation;
  if (!comparison || !xg || !e) return <Card title="This prediction (individual SHAP)"><Empty title="No prediction yet" hint="Go to Risk Prediction and press “Compare Models”." /></Card>;
  const data = e.contributions.slice(0, 10).map((c) => ({ ...c, name: `${c.label} = ${typeof c.value === "number" ? num(c.value) : c.value}` }));
  const rest = e.contributions.slice(10).reduce((s, c) => s + c.contribution, 0);
  if (e.contributions.length > 10) data.push({ feature: "_rest", label: "Other features", value: "", contribution: rest, direction: rest > 0 ? "increases_risk" : "decreases_risk", name: `${e.contributions.length - 10} other features (combined)` });
  const prob = xg.probability;
  return (
    <Card title="This prediction (individual SHAP, XGBoost)" subtitle="Each bar is one feature's push on this claim's raw score, relative to the model's average">
      <div className="chart" role="img" aria-label="Diverging bar chart of per-feature SHAP contributions for this claim">
        <ResponsiveContainer width="100%" height={Math.max(240, data.length * 32)}>
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 16 }}>
            <CartesianGrid stroke={GRID} horizontal={false} />
            <XAxis type="number" tick={{ fill: SLATE, fontSize: 11 }} label={{ value: "SHAP contribution (log-odds, pre-calibration)", position: "insideBottom", offset: -8, fontSize: 11, fill: SLATE }} />
            <YAxis type="category" dataKey="name" width={260} tick={{ fill: SLATE, fontSize: 11 }} />
            <ReferenceLine x={0} stroke={SLATE} />
            <Tooltip formatter={(v) => `${Number(v) > 0 ? "+" : ""}${Number(v).toFixed(3)} log-odds`} />
            <Bar dataKey="contribution" name="Contribution" isAnimationActive={false}>
              {data.map((c) => <Cell key={c.feature} fill={c.contribution > 0 ? ALERT : GREEN} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="muted"><span className="swatch" style={{ background: ALERT }} /> increases predicted risk · <span className="swatch" style={{ background: GREEN }} /> decreases predicted risk</p>
      <table className="table compact"><tbody>
        <tr><td>Base value (average raw output)</td><td className="r">{e.base_value_log_odds.toFixed(3)} log-odds</td></tr>
        <tr><td>+ Sum of all feature contributions</td><td className="r">{e.sum_of_contributions >= 0 ? "+" : ""}{e.sum_of_contributions.toFixed(3)}</td></tr>
        <tr><td><strong>= Raw model output</strong> (computed independently by XGBoost)</td><td className="r"><strong>{e.model_log_odds.toFixed(3)} log-odds</strong></td></tr>
        <tr><td>Additivity check |base + sum − raw output|</td><td className="r">{e.additivity_error.toExponential(1)} {e.additivity_error < 1e-4 ? "✓" : "✗"}</td></tr>
        <tr><td><strong>Calibrated probability</strong> (separate step: Platt scaling fitted on validation data)</td><td className="r"><strong>{pct(prob)}</strong></td></tr>
      </tbody></table>
      <p className="muted">The raw output and the calibrated probability are different quantities: calibration maps the raw score to a real denial probability, so contributions cannot be read as percentage points of {pct(prob)}. {e.note} Logistic regression is explained by its coefficients and is not shown here. Re-run on the <Link to="/risk">Risk Prediction</Link> tab to change the claim.</p>
    </Card>
  );
}

function Global({ d }: { d: ShapGlobal }) {
  const bars = d.features.map((f) => ({ name: f.label, v: f.mean_abs_shap }));
  const order = d.features.map((f) => f.feature);
  const pts = order.flatMap((f, row) => d.beeswarm[f].map(([s, r, raw], i) => ({ x: s, y: row + ((i * 37) % 21 - 10) / 40, r, raw, f: d.features[row].label })));
  const color = (r: number | null) => (r === null ? "#94a3b8" : `hsl(${200 - r * 200}, 70%, 45%)`);
  return (
    <>
      <Card title="Global importance: mean |SHAP|" subtitle={`Average absolute contribution per feature (log-odds). Sample: ${num(d.sample_size)} of ${num(d.population_size)} held-out test claims, seed ${d.seed}. One-hot columns are summed back to the original feature.`}>
        <div className="chart" role="img" aria-label="Bar chart of mean absolute SHAP value per feature">
          <ResponsiveContainer width="100%" height={Math.max(300, bars.length * 26)}>
            <BarChart data={bars} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
              <CartesianGrid stroke={GRID} horizontal={false} />
              <XAxis type="number" tick={{ fill: SLATE, fontSize: 11 }} />
              <YAxis type="category" dataKey="name" width={230} tick={{ fill: SLATE, fontSize: 11 }} interval={0} />
              <Tooltip formatter={(v) => `${Number(v).toFixed(4)} log-odds`} />
              <Bar dataKey="v" name="Mean |SHAP|" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {bars.map((b, i) => <Cell key={b.name} fill={i === 0 ? NAVY : TEAL} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <p className="muted">Computed with {d.method}. Population: {d.population}. Max additivity error on this sample: {d.additivity_max_abs_error.toExponential(1)}. {d.note}</p>
      </Card>

      <Card title="Beeswarm: direction and spread of effects" subtitle="Each dot is one claim. Right of zero raises the raw score, left lowers it. For numeric features the colour shows the feature value (blue = low, red = high); categorical features are grey.">
        <div className="chart" role="img" aria-label="Beeswarm plot of SHAP values per feature">
          <ResponsiveContainer width="100%" height={Math.max(320, order.length * 30)}>
            <ScatterChart margin={{ top: 4, right: 16, left: 8, bottom: 16 }}>
              <CartesianGrid stroke={GRID} />
              <XAxis type="number" dataKey="x" name="SHAP" tick={{ fill: SLATE, fontSize: 11 }} label={{ value: "SHAP value (log-odds, pre-calibration)", position: "insideBottom", offset: -8, fontSize: 11, fill: SLATE }} />
              <YAxis type="number" dataKey="y" reversed domain={[-0.6, order.length - 0.4]} ticks={order.map((_, i) => i)} width={230} interval={0}
                tickFormatter={(i: number) => d.features[i]?.label ?? ""} tick={{ fill: SLATE, fontSize: 11 }} />
              <ReferenceLine x={0} stroke={SLATE} />
              <Tooltip cursor={false} formatter={(v, n) => (n === "SHAP" ? Number(v).toFixed(3) : v)} content={({ payload }) => {
                const p = payload?.[0]?.payload as (typeof pts)[number] | undefined;
                return p ? <div className="tip"><strong>{p.f}</strong><br />value: {String(p.raw)}<br />SHAP: {p.x.toFixed(3)}</div> : null;
              }} />
              <Scatter data={pts} isAnimationActive={false}>
                {pts.map((p, i) => <Cell key={i} fill={color(p.r)} fillOpacity={0.65} />)}
              </Scatter>
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </>
  );
}
