import { Fragment, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Link } from "react-router-dom";
import { apiBase } from "../api/client";
import { useApi } from "../api/useApi";
import type { PageOf, PredictionRow, PredictionSummary, RiskLevel } from "../api/types";
import { Pagination } from "../components/Pagination";
import { Empty, ErrorState, Loading } from "../components/StateViews";
import { Card, KpiCard } from "../components/Ui";
import { num, pct } from "../lib";
import { ALERT, GRID, NAVY, SLATE, TEAL } from "./risk/common";

const iso = (s: string) => new Date(s.endsWith("Z") ? s : s + "Z").toLocaleString();

export function HistoryPage() {
  const [f, setF] = useState({ claim_id: "", prediction_type: "", risk_level: "", hospital_id: "", payer_id: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);
  const [open, setOpen] = useState<string | null>(null);
  const params = { ...f, page, page_size: pageSize };
  const list = useApi<PageOf<PredictionRow>>("/api/v1/predictions", params);
  const sum = useApi<PredictionSummary>("/api/v1/predictions/summary");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => { setF((p) => ({ ...p, [k]: e.target.value })); setPage(1); };
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();

  const risk = sum.data ? (["LOW", "MEDIUM", "HIGH"] as RiskLevel[]).map((l) => ({ level: l, XGBoost: sum.data!.risk_distribution.xgboost[l], "Logistic regression": sum.data!.risk_distribution.logistic_regression[l] })) : [];

  return (
    <>
      <div className="page-head"><div><h1>Prediction History</h1>
        <p className="muted">Predictions saved from the Denial Risk page. Stored in the database, recomputed by the server at save time, and kept across restarts.</p></div>
        <span className="pill pill-synthetic">Synthetic data</span></div>

      {sum.error && <ErrorState error={sum.error} onRetry={sum.reload} />}
      {sum.data && (
        <>
          <div className="kpi-grid">
            <KpiCard label="Saved predictions" value={num(sum.data.total_runs)} />
            <KpiCard label="Original claims" value={num(sum.data.by_type.ORIGINAL_CLAIM)} tone="teal" />
            <KpiCard label="What-if scenarios" value={num(sum.data.by_type.WHAT_IF)} tone="slate" />
            <KpiCard label="Models agree on risk class" value={pct(sum.data.risk_level_agreement_rate)} hint="LR and XGBoost, each with its own threshold" tone="slate" />
          </div>
          {sum.data.total_runs > 0 && (
            <div className="grid-2">
              <Card title="Risk class distribution" subtitle="Saved predictions, by model">
                <div className="chart" role="img" aria-label="Risk distribution by model"><ResponsiveContainer width="100%" height={240}>
                  <BarChart data={risk}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="level" tick={{ fill: SLATE, fontSize: 12 }} /><YAxis allowDecimals={false} tick={{ fill: SLATE, fontSize: 11 }} /><Tooltip /><Legend />
                    <Bar dataKey="Logistic regression" fill={SLATE} isAnimationActive={false} /><Bar dataKey="XGBoost" fill={TEAL} isAnimationActive={false} /></BarChart></ResponsiveContainer></div>
              </Card>
              <Card title="Prediction volume over time" subtitle="Saved predictions per day (UTC)">
                <div className="chart" role="img" aria-label="Saved predictions per day"><ResponsiveContainer width="100%" height={240}>
                  <LineChart data={sum.data.volume_by_day}><CartesianGrid stroke={GRID} /><XAxis dataKey="date" tick={{ fill: SLATE, fontSize: 11 }} /><YAxis allowDecimals={false} tick={{ fill: SLATE, fontSize: 11 }} /><Tooltip />
                    <Line dataKey="runs" name="Predictions" stroke={NAVY} strokeWidth={2.4} dot={{ r: 4, fill: TEAL }} isAnimationActive={false} /></LineChart></ResponsiveContainer></div>
              </Card>
            </div>
          )}
        </>
      )}

      <Card title="Saved predictions" action={<a className="btn" href={`${apiBase}/api/v1/predictions/export.csv${qs ? "?" + qs : ""}`} download>Export CSV</a>}>
        <div className="filters">
          <input aria-label="Claim ID" placeholder="Claim ID" value={f.claim_id} onChange={set("claim_id")} />
          <select aria-label="Type" value={f.prediction_type} onChange={set("prediction_type")}><option value="">All types</option><option value="ORIGINAL_CLAIM">Original claim</option><option value="WHAT_IF">What-if</option></select>
          <select aria-label="XGBoost risk" value={f.risk_level} onChange={set("risk_level")}><option value="">Any XGBoost risk</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
          <input aria-label="Hospital" placeholder="Hospital (H01)" value={f.hospital_id} onChange={set("hospital_id")} maxLength={3} />
          <input aria-label="Payer" placeholder="Payer (P01)" value={f.payer_id} onChange={set("payer_id")} maxLength={3} />
          <input aria-label="From date" type="date" value={f.date_from} onChange={set("date_from")} />
          <input aria-label="To date" type="date" value={f.date_to} onChange={set("date_to")} />
        </div>
        {list.loading && !list.data && <Loading label="Loading history…" />}
        {list.error && <ErrorState error={list.error} onRetry={list.reload} />}
        {list.data && list.data.items.length === 0 && <Empty title="No saved predictions" hint="Run “Compare Models” on the Denial Risk page and press “Save Prediction”." />}
        {list.data && list.data.items.length > 0 && (
          <>
            <div className="table-wrap"><table className="table compact">
              <thead><tr><th /><th>Saved (local time)</th><th>Claim</th><th>Type</th><th className="r">LR</th><th>LR class</th><th className="r">XGBoost</th><th>XGB class</th><th>Model version</th></tr></thead>
              <tbody>{list.data.items.map((r) => (
                <Fragment key={r.run_id}>
                  <tr>
                    <td><button className="btn btn-sm" aria-expanded={open === r.run_id} onClick={() => setOpen(open === r.run_id ? null : r.run_id)}>{open === r.run_id ? "Hide" : "Details"}</button></td>
                    <td>{iso(r.created_at)}</td><td>{r.claim_id ? <Link to={`/claims/${r.claim_id}`}>{r.claim_id}</Link> : "—"}</td>
                    <td><span className={`pill ${r.prediction_type === "WHAT_IF" ? "" : "pill-synthetic"}`}>{r.prediction_type === "WHAT_IF" ? "What-if" : "Original"}</span></td>
                    <td className="r">{pct(r.logistic_regression.probability)}</td><td><Risk l={r.logistic_regression.risk_level} /></td>
                    <td className="r">{pct(r.xgboost.probability)}</td><td><Risk l={r.xgboost.risk_level} /></td><td>{r.xgboost.model_version}</td>
                  </tr>
                  {open === r.run_id && <tr><td colSpan={9}><Detail r={r} /></td></tr>}
                </Fragment>))}</tbody>
            </table></div>
            <Pagination page={list.data.page} pageSize={pageSize} totalItems={list.data.total} totalPages={list.data.total_pages} onPage={setPage} onPageSize={(n) => { setPageSize(n); setPage(1); }} />
          </>
        )}
      </Card>
    </>
  );
}

export const Risk = ({ l }: { l: RiskLevel }) => <span className={`risk risk-${l.toLowerCase()}`}>{l}</span>;

function Detail({ r }: { r: PredictionRow }) {
  const d = useApi<{ results: { model_name: string; explanation: { contributions: { label: string; value: string | number; contribution: number }[]; base_value_log_odds: number; model_log_odds: number } | null }[] }>(`/api/v1/predictions/${r.run_id}`);
  const e = d.data?.results.find((x) => x.model_name === "xgboost")?.explanation;
  return (
    <div className="detail-grid">
      <div><h3 className="sub">Input snapshot</h3>
        <dl className="mini">{Object.entries(r.input_snapshot).map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{String(v)}</dd></Fragment>)}</dl>
        <p className="muted">Thresholds: LR {pct(r.logistic_regression.decision_threshold)} · XGBoost {pct(r.xgboost.decision_threshold)} · latency {r.logistic_regression.latency_ms.toFixed(1)} / {r.xgboost.latency_ms.toFixed(1)} ms · run {r.run_id}</p></div>
      <div><h3 className="sub">XGBoost explanation (SHAP, log-odds before calibration)</h3>
        {d.loading && <Loading />}{d.error && <p className="inline-error">{d.error.message}</p>}
        {e && <table className="table compact"><tbody>
          {e.contributions.slice(0, 6).map((c) => <tr key={c.label}><td>{c.label} = {String(c.value)}</td><td className="r" style={{ color: c.contribution > 0 ? ALERT : "#2f8f5b" }}>{c.contribution > 0 ? "+" : ""}{c.contribution.toFixed(3)}</td></tr>)}
          <tr><td className="muted">base {e.base_value_log_odds.toFixed(3)} → raw output {e.model_log_odds.toFixed(3)}</td><td /></tr></tbody></table>}</div>
    </div>
  );
}
