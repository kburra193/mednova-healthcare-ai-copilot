import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Link } from "react-router-dom";
import { apiPost } from "../api/client";
import { useApi } from "../api/useApi";
import type { AuditEvent, PageOf, PredictionRow, ReviewDetail, ReviewItem, ReviewKpis, ReviewStatus, Reviewer } from "../api/types";
import { Pagination } from "../components/Pagination";
import { Empty, ErrorState, Loading } from "../components/StateViews";
import { Card, KpiCard } from "../components/Ui";
import { num, pct, usd } from "../lib";
import { Risk } from "./HistoryPage";
import { ALERT, GREEN, GRID, NAVY, SLATE, TEAL } from "./risk/common";

const API = "/api/v1/reviews";
const STATUS_COLOR: Record<ReviewStatus, string> = { PENDING: SLATE, APPROVED: GREEN, REJECTED: ALERT, NEEDS_REVIEW: "#c98a14" };
const STATUS_LABEL: Record<ReviewStatus, string> = { PENDING: "Pending", APPROVED: "Approved", REJECTED: "Rejected", NEEDS_REVIEW: "Needs review" };
// Mirrors the server rules for UX only. The backend is the authority and rejects anything else.
const NEXT: Record<ReviewStatus, ReviewStatus[]> = { PENDING: ["APPROVED", "REJECTED", "NEEDS_REVIEW"], NEEDS_REVIEW: ["APPROVED", "REJECTED", "PENDING"], APPROVED: ["NEEDS_REVIEW"], REJECTED: ["NEEDS_REVIEW"] };
const when = (s: string) => new Date(s + "Z").toLocaleString();
const Badge = ({ s }: { s: ReviewStatus }) => <span className="badge" style={{ background: STATUS_COLOR[s] + "22", color: STATUS_COLOR[s] }}>{STATUS_LABEL[s]}</span>;

export function ReviewsPage() {
  const rv = useApi<{ reviewers: Reviewer[] }>(`${API}/reviewers`);
  const [actor, setActor] = useState(() => localStorage.getItem("mednova.actor") ?? "analyst_01");
  useEffect(() => localStorage.setItem("mednova.actor", actor), [actor]);
  const [f, setF] = useState({ hospital_id: "", payer_id: "", risk_level: "", status: "", assignee: "", claim_id: "" });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [sel, setSel] = useState<number | null>(null);
  const [tick, setTick] = useState(0);
  const refresh = () => setTick((t) => t + 1);
  const kpi = useApi<ReviewKpis>(`${API}/summary`, { t: tick });
  const queue = useApi<PageOf<ReviewItem>>(API, { ...f, page, page_size: pageSize, t: tick });
  const reviewers = rv.data?.reviewers ?? [];
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => { setF((p) => ({ ...p, [k]: e.target.value })); setPage(1); };

  return (
    <>
      <div className="page-head"><div><h1>Claims Review</h1>
        <p className="muted">Human decision support for model recommendations. An analyst approving or rejecting here records an opinion about the <strong>proposed preventive action</strong>. It is <strong>not</strong> an insurer approving a claim: nothing is submitted, no payer is contacted, and no payment or external ticket is created.</p></div>
        <label className="field acting">Acting as (simulated)
          <select value={actor} onChange={(e) => setActor(e.target.value)}>{reviewers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div>
      <div className="callout callout-info" role="note"><strong>Simulated identities</strong><span>Reviewers are synthetic. Real authentication and server-enforced role-based access are <strong>not implemented</strong>; this selector only labels who made a change.</span></div>

      <Dashboard k={kpi} />
      <Intake actor={actor} onChanged={() => { refresh(); }} onOpen={(id) => setSel(id)} />

      <div className={sel ? "review-layout" : ""}>
        <Card title="Review queue">
          <div className="filters">
            <input aria-label="Claim ID" placeholder="Claim ID" value={f.claim_id} onChange={set("claim_id")} />
            <input aria-label="Hospital" placeholder="Hospital (H01)" value={f.hospital_id} onChange={set("hospital_id")} maxLength={3} />
            <input aria-label="Payer" placeholder="Payer (P01)" value={f.payer_id} onChange={set("payer_id")} maxLength={3} />
            <select aria-label="Risk tier" value={f.risk_level} onChange={set("risk_level")}><option value="">Any risk</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
            <select aria-label="Status" value={f.status} onChange={set("status")}><option value="">Any status</option>{(Object.keys(STATUS_LABEL) as ReviewStatus[]).map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}</select>
            <select aria-label="Assigned analyst" value={f.assignee} onChange={set("assignee")}><option value="">Any analyst</option><option value="unassigned">Unassigned</option>{reviewers.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>
          </div>
          {queue.loading && !queue.data && <Loading label="Loading review queue…" />}
          {queue.error && <ErrorState error={queue.error} onRetry={queue.reload} />}
          {queue.data && queue.data.items.length === 0 && <Empty title="No reviews" hint="Submit a saved prediction below, or queue high-risk predictions." />}
          {queue.data && queue.data.items.length > 0 && (
            <>
              <div className="table-wrap"><table className="table compact">
                <thead><tr><th>Claim</th><th>Hospital</th><th>Payer</th><th>Procedure</th><th className="r">Billed</th><th className="r">LR</th><th className="r">XGB</th><th>Risk</th><th>Proposed action</th><th>Status</th><th>Assigned</th><th>Latest comment</th><th>Updated</th></tr></thead>
                <tbody>{queue.data.items.map((r) => (
                  <tr key={r.review_id} className={`clickable ${sel === r.review_id ? "selected" : ""}`} onClick={() => setSel(r.review_id)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setSel(r.review_id)}>
                    <td><strong>{r.claim_id}</strong></td><td>{r.hospital_name}</td><td>{r.payer_name}</td><td>{r.procedure_code}</td><td className="r">{usd(r.billed_amount_usd)}</td>
                    <td className="r">{pct(r.lr_probability)}</td><td className="r">{pct(r.xgb_probability)}</td><td><Risk l={r.risk_level} /></td><td className="wrap">{r.proposed_action}</td>
                    <td><Badge s={r.review_status} /></td><td>{r.assigned_analyst_id ?? "—"}</td><td className="wrap">{r.latest_comment ?? "—"}</td><td>{when(r.updated_at)}</td></tr>))}</tbody>
              </table></div>
              <Pagination page={queue.data.page} pageSize={pageSize} totalItems={queue.data.total} totalPages={queue.data.total_pages} onPage={setPage} onPageSize={(n) => { setPageSize(n); setPage(1); }} />
            </>
          )}
        </Card>
        {sel && <Panel key={sel} id={sel} actor={actor} reviewers={reviewers} onClose={() => setSel(null)} onChanged={refresh} />}
      </div>
    </>
  );
}

function Dashboard({ k }: { k: ReturnType<typeof useApi<ReviewKpis>> }) {
  if (k.error) return <ErrorState error={k.error} onRetry={k.reload} />;
  if (!k.data) return <Loading label="Loading review KPIs…" />;
  const d = k.data;
  const status = (Object.keys(STATUS_LABEL) as ReviewStatus[]).map((s) => ({ name: STATUS_LABEL[s], value: d.status_distribution[s], s }));
  const risk = (["LOW", "MEDIUM", "HIGH"] as const).map((l) => ({ level: l, claims: d.reviewed_risk_distribution[l] }));
  return (
    <>
      <div className="kpi-grid">
        <KpiCard label="Total reviewed" value={num(d.reviewed)} hint="status other than pending" /><KpiCard label="Pending" value={num(d.pending)} tone="slate" />
        <KpiCard label="Approved" value={num(d.approved)} tone="teal" hint="recommendation accepted" /><KpiCard label="Rejected" value={num(d.rejected)} tone="alert" hint="recommendation declined" />
        <KpiCard label="Needs investigation" value={num(d.needs_review)} tone="slate" />
      </div>
      {d.total_reviews === 0 ? <p className="muted">No reviews yet, so there is nothing to chart.</p> : (
        <div className="grid-2 grid-4">
          <Card title="Status distribution"><div className="chart" role="img" aria-label="Review status distribution"><ResponsiveContainer width="100%" height={200}>
            <PieChart><Pie data={status.filter((x) => x.value > 0)} dataKey="value" nameKey="name" innerRadius={40} outerRadius={75} isAnimationActive={false}>{status.filter((x) => x.value > 0).map((x) => <Cell key={x.s} fill={STATUS_COLOR[x.s]} />)}</Pie><Tooltip /><Legend /></PieChart></ResponsiveContainer></div></Card>
          <Card title="Reviews by hospital"><div className="chart" role="img" aria-label="Reviews by hospital"><ResponsiveContainer width="100%" height={200}>
            <BarChart data={d.by_hospital}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="hospital_id" tick={{ fill: SLATE, fontSize: 11 }} /><YAxis allowDecimals={false} tick={{ fill: SLATE, fontSize: 11 }} /><Tooltip /><Bar dataKey="reviews" fill={NAVY} isAnimationActive={false} /></BarChart></ResponsiveContainer></div></Card>
          <Card title="Activity over time"><div className="chart" role="img" aria-label="Review activity per day"><ResponsiveContainer width="100%" height={200}>
            <LineChart data={d.activity_by_day}><CartesianGrid stroke={GRID} /><XAxis dataKey="date" tick={{ fill: SLATE, fontSize: 10 }} /><YAxis allowDecimals={false} tick={{ fill: SLATE, fontSize: 11 }} /><Tooltip /><Legend />
              <Line dataKey="created" name="Created" stroke={TEAL} strokeWidth={2} isAnimationActive={false} /><Line dataKey="decisions" name="Decisions" stroke={NAVY} strokeWidth={2} isAnimationActive={false} /></LineChart></ResponsiveContainer></div></Card>
          <Card title="Risk of reviewed claims"><div className="chart" role="img" aria-label="Risk distribution of reviewed claims"><ResponsiveContainer width="100%" height={200}>
            <BarChart data={risk}><CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="level" tick={{ fill: SLATE, fontSize: 11 }} /><YAxis allowDecimals={false} tick={{ fill: SLATE, fontSize: 11 }} /><Tooltip /><Bar dataKey="claims" fill={TEAL} isAnimationActive={false} /></BarChart></ResponsiveContainer></div></Card>
        </div>
      )}
    </>
  );
}

function Intake({ actor, onChanged, onOpen }: { actor: string; onChanged: () => void; onOpen: (id: number) => void }) {
  const [tick, setTick] = useState(0);
  const cand = useApi<PageOf<PredictionRow>>("/api/v1/predictions", { reviewable: "true", page_size: 5, t: tick });
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(runId: string) {
    setBusy(true); setMsg(null);
    try { const r = await apiPost<ReviewDetail>(API, { prediction_run_id: runId, actor_id: actor }); setMsg({ ok: true, text: `Review #${r.review_id} created for ${r.claim_id}.` }); setTick((t) => t + 1); onChanged(); onOpen(r.review_id); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(false); }
  }
  async function enqueue() {
    setBusy(true); setMsg(null);
    try { const r = await apiPost<{ created: number; skipped_duplicates: number }>(`${API}/enqueue-high-risk`, { actor_id: actor }); setMsg({ ok: true, text: `${r.created} review(s) queued as Pending; ${r.skipped_duplicates} duplicate(s) skipped.` }); setTick((t) => t + 1); onChanged(); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(false); }
  }
  return (
    <Card title="Submit a saved prediction for review" subtitle="Only predictions made on an unmodified stored claim can be reviewed. What-if predictions cannot."
      action={<button className="btn" disabled={busy} onClick={enqueue} title="Rule: saved original-claim predictions with XGBoost HIGH risk, no existing review, no open review for the claim. Always created as Pending; nothing is auto-approved.">Queue high-risk predictions</button>}>
      {msg && <p className={msg.ok ? "ok-msg" : "inline-error"} role={msg.ok ? "status" : "alert"}>{msg.text}</p>}
      {cand.loading && !cand.data && <Loading />}
      {cand.error && <ErrorState error={cand.error} onRetry={cand.reload} />}
      {cand.data && cand.data.items.length === 0 && <Empty title="No saved predictions awaiting review" hint="Save a prediction from a loaded claim on the Denial Risk page." />}
      {cand.data && cand.data.items.length > 0 && (
        <div className="table-wrap"><table className="table compact"><thead><tr><th>Claim</th><th className="r">LR</th><th className="r">XGBoost</th><th>XGB class</th><th /></tr></thead>
          <tbody>{cand.data.items.map((p) => (<tr key={p.run_id}><td>{p.claim_id}</td><td className="r">{pct(p.logistic_regression.probability)}</td><td className="r">{pct(p.xgboost.probability)}</td><td><Risk l={p.xgboost.risk_level} /></td>
            <td className="r"><button className="btn btn-sm" disabled={busy} onClick={() => submit(p.run_id)}>Submit for review</button></td></tr>))}</tbody></table>
          <p className="muted">Showing the 5 most recent of {cand.data.total}. If the claim already has an open review, the server refuses a duplicate.</p></div>)}
      <p className="muted">Queue rule (deterministic): original-claim predictions where XGBoost risk is HIGH, with no review for that prediction and no open review for that claim.</p>
    </Card>
  );
}

function Panel({ id, actor, reviewers, onClose, onChanged }: { id: number; actor: string; reviewers: Reviewer[]; onClose: () => void; onChanged: () => void }) {
  const [tick, setTick] = useState(0);
  const d = useApi<ReviewDetail>(`${API}/${id}`, { t: tick });
  const audit = useApi<{ events: AuditEvent[] }>(`${API}/${id}/audit`, { t: tick });
  const [status, setStatus] = useState<ReviewStatus | "">("");
  const [reason, setReason] = useState("");
  const [assignee, setAssignee] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const r = d.data;
  const conflict = msg && !msg.ok && /changed by someone else/i.test(msg.text);

  async function run(path: string, body: Record<string, unknown>, okText: string) {
    if (!r) return;
    setBusy(true); setMsg(null);
    try { await apiPost(`${API}/${id}/${path}`, { expected_version: r.record_version, actor_id: actor, ...body }); setMsg({ ok: true, text: okText }); setReason(""); setStatus(""); setTick((t) => t + 1); onChanged(); }
    catch (e) { setMsg({ ok: false, text: (e as Error).message }); } finally { setBusy(false); }
  }
  const xg = r?.prediction.results.find((x) => x.model_name === "xgboost");

  return (
    <aside className="card side-panel" aria-label="Review details">
      <header className="card-head"><div><h2>{r ? `Review #${r.review_id} · ${r.claim_id}` : "Review"}</h2>{r && <p className="muted">{r.hospital_name} · {r.payer_name} · {r.procedure_code} · {usd(r.billed_amount_usd)}</p>}</div><button className="btn btn-sm" onClick={onClose} aria-label="Close details">Close</button></header>
      {d.loading && !r && <Loading />}{d.error && <ErrorState error={d.error} onRetry={d.reload} />}
      {r && (
        <>
          <div className="duo">
            <div className="result-box"><span className="kpi-label">Logistic regression</span><div className="big sm">{pct(r.lr_probability)}</div><Risk l={r.lr_risk_level} /></div>
            <div className="result-box"><span className="kpi-label">XGBoost</span><div className="big sm">{pct(r.xgb_probability)}</div><Risk l={r.risk_level} /></div>
          </div>
          <p><strong>Proposed preventive action:</strong> {r.proposed_action}</p>
          <p className="muted">Status <Badge s={r.review_status} /> · assigned to {r.assigned_analyst_id ?? "nobody"} · version {r.record_version}. Prediction saved {when(r.prediction.created_at)} (<Link to="/history">history</Link>, <Link to={`/claims/${r.claim_id}`}>claim</Link>).
            {xg?.explanation && <> Top drivers: {xg.explanation.contributions.slice(0, 3).map((c) => `${c.label} ${c.contribution > 0 ? "+" : ""}${c.contribution.toFixed(2)}`).join(", ")} (log-odds).</>}</p>

          <h3 className="sub">Decision</h3>
          <div className="seg" role="radiogroup" aria-label="New status">
            {NEXT[r.review_status].map((s) => <button key={s} role="radio" aria-checked={status === s} className={`btn ${status === s ? "btn-primary" : ""}`} onClick={() => setStatus(s)}>{{ APPROVED: "Approve recommendation", REJECTED: "Reject recommendation", NEEDS_REVIEW: "Mark needs review", PENDING: "Return to pending" }[s]}</button>)}
          </div>
          <label className="field">Reason / comment (required, min 3 characters)
            <textarea rows={3} maxLength={1000} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why this decision? Or write a comment." /></label>
          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy || !status || reason.trim().length < 3} onClick={() => run("status", { new_status: status, reason: reason.trim() }, `Review saved: ${STATUS_LABEL[status as ReviewStatus]}.`)}>{busy ? "Saving…" : "Save Review"}</button>
            <button className="btn" disabled={busy || reason.trim().length < 3} onClick={() => run("comments", { comment: reason.trim() }, "Comment saved.")}>Add comment only</button>
          </div>
          <div className="form-actions"><select aria-label="Assign to" value={assignee} onChange={(e) => setAssignee(e.target.value)}><option value="">Select analyst…</option><option value="__none">Unassign</option>{reviewers.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select>
            <button className="btn" disabled={busy || !assignee} onClick={() => run("assignment", { assignee_id: assignee === "__none" ? null : assignee }, "Assignment saved.")}>Assign</button></div>
          {msg && <p className={msg.ok ? "ok-msg" : "inline-error"} role={msg.ok ? "status" : "alert"}>{msg.ok ? "✓ " : "Not saved: "}{msg.text}</p>}
          {conflict && <button className="btn btn-sm" onClick={() => { setMsg(null); setTick((t) => t + 1); }}>Reload latest</button>}
          <p className="muted">Recording a decision changes only this review record. It does not alter the claim, contact the payer or create any external ticket.</p>

          <h3 className="sub">Previous decisions</h3>
          {r.decisions.length === 0 ? <p className="muted">None yet.</p> : <ul className="plain-list">{r.decisions.map((a) => <li key={a.audit_id}><strong>{a.previous_status} → {a.new_status}</strong> by {a.actor_id}, {when(a.created_at)}: {a.comment}</li>)}</ul>}
          <h3 className="sub">Audit history (append-only)</h3>
          {audit.loading && !audit.data && <Loading />}
          {audit.data && <ol className="audit">{audit.data.events.map((a) => (
            <li key={a.audit_id}><span className="muted">{when(a.created_at)} · v{a.review_version} · {a.actor_id}</span><br /><strong>{a.action_type.replace("_", " ")}</strong>
              {a.new_status && a.action_type === "STATUS_CHANGED" && <> {a.previous_status} → {a.new_status}</>}{a.action_type === "ASSIGNED" && <> {a.previous_assignee ?? "nobody"} → {a.new_assignee ?? "nobody"}</>}{a.comment && <> — {a.comment}</>}</li>))}</ol>}
        </>
      )}
    </aside>
  );
}
