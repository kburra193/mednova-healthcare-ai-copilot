import { useEffect, useState } from "react";
import { apiGet, apiPost } from "../api/client";
import { useApi } from "../api/useApi";
import { Card } from "../components/Ui";
import { pct, usd } from "../lib";
import { ArchTab } from "./ArchTab";
import { GraphTab } from "./GraphTab";
import type { Rec, Run, RunRow, StateEvent, StateItem, Topology } from "./agentTypes";

interface ToolDef { name: string; purpose: string; access: string }
const DEMO = "Investigate claim CLM-0000356, explain the risk, find relevant insurance policies, recommend the next action and submit the recommendation for human review.";
const WHO: Record<string, string> = { llm: "LLM", deterministic: "rules", tool: "tool", human: "human" };
const TABS = [["copilot", "Agent Copilot"], ["graph", "Workflow Graph"], ["arch", "Agent Architecture"], ["tools", "Tool Execution"], ["state", "State Inspector"], ["history", "Run History"]] as const;
type Tab = (typeof TABS)[number][0];
const BAD = ["failed", "unsupported", "needs_clarification", "insufficient_evidence", "review_not_created"];

export function AgentPage() {
  const [tab, setTab] = useState<Tab>("copilot");
  const [q, setQ] = useState(DEMO);
  const [submit, setSubmit] = useState(true);
  const [actor, setActor] = useState("analyst_01");
  const [useMcp, setUseMcp] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [reason, setReason] = useState("");
  const tools = useApi<{ tools: ToolDef[] }>("/api/v1/agent/tools");
  const topo = useApi<Topology>("/api/v1/agent/graph");

  async function start() {
    setBusy(true); setErr(null); setRun(null);
    try { setRun(await apiPost<Run>("/api/v1/agent/runs", { question: q, submit_for_review: submit, actor_id: actor, use_mcp: useMcp })); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  async function decide(decision: string | null) {
    if (!run) return;
    setBusy(true); setErr(null);
    try { setRun(await apiPost<Run>(`/api/v1/agent/runs/${run.run_id}/resume`, { decision, actor_id: "supervisor_01", reason: reason || null })); setReason(""); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  async function load(id: string) { setErr(null); try { setRun(await apiGet<Run>(`/api/v1/agent/runs/${id}`)); } catch (e) { setErr((e as Error).message); } }
  const rec = run?.final?.recommendation ?? run?.recommendation ?? null;

  return (
    <>
      <div className="page-head"><div><h1>Agent workflow</h1>
        <p className="muted">A LangGraph workflow runs typed tools over claims, the ML model and the policy knowledge base. A small local LLM classifies the request and drafts wording; <strong>rules decide routing, validation and every write</strong>. Nothing is submitted unless you tick the box, and nothing consequential happens until a human approves.</p></div>
        <span className="pill pill-synthetic">Synthetic data · local model</span></div>
      {err && <div className="callout"><strong>Error</strong>{err}</div>}
      <nav className="tabs">{TABS.map(([k, label]) => <button key={k} className={`tab ${tab === k ? "active" : ""}`} onClick={() => setTab(k)}>{label}</button>)}</nav>
      {run && tab !== "history" && <p className="muted">Run <strong>{run.run_id.slice(0, 8)}</strong> · {run.status.replaceAll("_", " ")} · {run.claim_id ?? "no claim"}</p>}

      {tab === "copilot" && <>
        <div className="grid-2">
          <Card title="Request" subtitle="One claim per request, e.g. CLM-0000356.">
            <textarea rows={4} aria-label="Agent request" maxLength={1000} value={q} onChange={(e) => setQ(e.target.value)} />
            <div className="filters">
              <label className="check"><input type="checkbox" checked={submit} onChange={(e) => setSubmit(e.target.checked)} /> Submit the recommendation for human review</label>
              <label className="check"><input type="checkbox" checked={useMcp} onChange={(e) => setUseMcp(e.target.checked)} aria-label="Use MCP" /> Run claim lookup and policy search through the MCP server (read-only)</label>
              <select aria-label="Requesting analyst" value={actor} onChange={(e) => setActor(e.target.value)}>{["analyst_01", "analyst_02", "analyst_03"].map((a) => <option key={a}>{a}</option>)}</select>
            </div>
            <div className="filters"><button className="btn" onClick={start} disabled={busy || q.trim().length < 3}>{busy ? "Working… (local model, up to ~1 min)" : "Run workflow"}</button>
              <button className="btn btn-ghost" onClick={() => setQ(DEMO)}>Use demo scenario</button></div>
          </Card>
          <Card title="Typed tools" subtitle="Fixed capabilities; the LLM cannot run SQL or write directly.">
            {tools.data?.tools.map((t) => <p key={t.name} className="muted"><strong>{t.name}</strong> <span className={`pill ${t.access === "write" ? "pill-bad" : ""}`}>{t.access}</span> {t.purpose}</p>)}
          </Card>
        </div>
        {run && <Copilot run={run} rec={rec} busy={busy} reason={reason} setReason={setReason} decide={decide} refresh={() => load(run.run_id)} />}
      </>}

      {tab === "graph" && <GraphTab topo={topo.data} run={run} />}
      {tab === "arch" && <ArchTab run={run} />}
      {tab === "tools" && <ToolsTab run={run} />}
      {tab === "state" && <StateTab run={run} />}
      {tab === "history" && <History onPick={(id) => { load(id); setTab("graph"); }} current={run?.run_id} refreshKey={run?.status} />}
    </>
  );
}

function Copilot({ run, rec, busy, reason, setReason, decide, refresh }: { run: Run; rec: Rec | null; busy: boolean; reason: string; setReason: (s: string) => void; decide: (d: string | null) => void; refresh: () => void }) {
  return (<>
    <Card title={`Run ${run.run_id.slice(0, 8)} · ${run.status.replaceAll("_", " ")}`} subtitle={`Intent ${run.intent ?? "—"} (${run.intent_source ?? "—"}) · full id ${run.run_id}`}>
      {run.final?.message && <div className={`answer ${BAD.includes(run.status) ? "abstain" : ""}`}>{run.final.message}</div>}
      {run.paused && run.pending_interrupt && (
        <div className="callout callout-info"><strong>Paused at human approval · run {run.run_id.slice(0, 8)} · review #{run.pending_interrupt.review_id}</strong>
          <span>Proposed action: {run.pending_interrupt.proposed_action}. {run.pending_interrupt.message}</span>
          <textarea rows={2} aria-label="Decision reason" placeholder="Reason (required to decide here)" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
          <div className="filters">
            <button className="btn" disabled={busy || reason.trim().length < 3} onClick={() => decide("APPROVED")}>Approve</button>
            <button className="btn btn-ghost" disabled={busy || reason.trim().length < 3} onClick={() => decide("REJECTED")}>Reject</button>
            <button className="btn btn-ghost" disabled={busy || reason.trim().length < 3} onClick={() => decide("NEEDS_REVIEW")}>Needs review</button>
            <button className="btn btn-ghost" disabled={busy} onClick={() => decide(null)}>Resume (already decided in Claims Review)</button>
            <button className="btn btn-ghost" disabled={busy} onClick={refresh}>Refresh</button></div>
          <span className="muted">Decisions here are recorded as supervisor_01 (synthetic, no real authentication).</span></div>)}
      {run.approval?.status && run.approval.status !== "not_created" && !run.paused && <p><strong>Human decision:</strong> review #{run.approval.review_id} is {run.approval.status}. {run.approval.status !== "APPROVED" && "The approved-action node was skipped."}</p>}
      {run.work_items && run.work_items.length > 0 && <p><strong>Internal work item opened:</strong> #{run.work_items[0].item_id} “{run.work_items[0].action}” ({run.work_items[0].status}). Nothing was sent outside this app.</p>}
    </Card>
    {rec && <Card title="Recommendation" subtitle={rec.source === "llm" ? "Wording by the local LLM; facts, probabilities and action from verified data and rules." : "Language-model draft failed validation: rule-based fallback shown."}>
      <p className="answer">{rec.summary}</p>
      <div className="grid-2"><div>
        <h4>Verified claim facts</h4>
        <ul>{Object.entries(rec.verified_facts).map(([k, v]) => <li key={k}><span className="muted">{k.replaceAll("_", " ")}:</span> {k === "billed_amount_usd" ? usd(Number(v)) : String(v)}</li>)}</ul>
        <h4>Recorded synthetic outcome <span className="pill">history</span></h4>
        <p>{rec.recorded_outcome.claim_status}{rec.recorded_outcome.denial_reason ? ` · ${rec.recorded_outcome.denial_reason}` : ""}{rec.claim_stage && <span className="muted"> · stage {rec.claim_stage.replaceAll("_", " ").toLowerCase()}</span>}</p>
        <h4>Model estimate <span className="pill">pre-submission risk, not an outcome</span></h4>
        {rec.predicted_risk.xgboost ? <p>XGBoost {pct(rec.predicted_risk.xgboost.probability)} ({rec.predicted_risk.xgboost.risk_level}) · logistic regression {pct(rec.predicted_risk.logistic_regression!.probability)} ({rec.predicted_risk.logistic_regression!.risk_level}) · {rec.predicted_risk.model_version}</p> : <p className="muted">{rec.predicted_risk.note}</p>}
      </div><div>
        <h4>Recommended steps</h4><ol>{rec.investigation_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
        {rec.missing_information.length > 0 && <><h4>Missing information</h4><ul>{rec.missing_information.map((s, i) => <li key={i}>{s}</li>)}</ul></>}
        <h4>Proposed internal action</h4><p><strong>{rec.proposed_action}</strong><br /><span className="muted">{rec.proposed_action_source}</span></p>
        {rec.pre_submission_rule_action && <p className="muted">Pre-submission rule (used by the review queue, not by this action): {rec.pre_submission_rule_action}</p>}
      </div></div>
      <h4>Policy requirements and citations (verified against retrieved passages)</h4>
      {rec.policy_requirements.map((p, i) => <details key={i} className="cite" open={i === 0}><summary><strong>{p.policy_id}</strong> · {p.section} · similarity {rec.citations[i]?.similarity.toFixed(3)}</summary><p>{p.text}</p></details>)}
      {rec.validation_issues.length > 0 && <p className="muted">Validation issues on the model draft: {rec.validation_issues.join("; ")}</p>}
    </Card>}
    {run.final?.policy_answer && <Card title="Policy answer"><p className="answer">{run.final.policy_answer.answer}</p></Card>}
  </>);
}

function ToolsTab({ run }: { run: Run | null }) {
  if (!run) return <p className="muted">Run the workflow or pick a run from Run History.</p>;
  return (
    <div className="grid-2">
      <Card title="Workflow trace" subtitle="Which part decided each recorded step.">
        <ol>{run.trace.map((t, i) => <li key={i}><span className={`pill ${t.decision_by === "llm" ? "pill-synthetic" : ""}`}>{WHO[t.decision_by] ?? t.decision_by}</span> <strong>{t.node}</strong> <span className="muted">{t.detail}</span></li>)}</ol>
      </Card>
      <Card title="Tool calls" subtitle="Validated input and output; latency per call.">
        <table className="table"><thead><tr><th>Node</th><th>Tool</th><th>Mode</th><th>Access</th><th>Status</th><th>ms</th></tr></thead><tbody>
          {run.tool_calls.map((c, i) => <tr key={i}><td>{c.node}</td><td>{c.tool}</td><td><span className={`pill ${c.mode === "mcp" ? "pill-synthetic" : ""}`}>{c.mode ?? "direct"}</span></td><td>{c.access}</td><td>{c.status}{c.error ? `: ${c.error.code}` : ""}</td><td>{c.latency_ms}</td></tr>)}</tbody></table>
        {run.tool_calls.length === 0 && <p className="muted">No tool calls in this run.</p>}
      </Card>
    </div>
  );
}

const LABELS: Record<string, string> = { run_id: "Run ID", intent: "Intent", intent_source: "Intent decided by", claim_id: "Claim ID", verified_claim_facts: "Verified claim facts", historical_outcome: "Actual historical claim outcome",
  predicted_risk: "Predicted risk (model estimate)", explanation: "SHAP explanation", policy_evidence: "Retrieved policy evidence", recommendation: "Recommendation", review_id: "Review ID", approval_status: "Human approval status", internal_action: "Internal action result", workflow_status: "Workflow status" };

function StateTab({ run }: { run: Run | null }) {
  const [events, setEvents] = useState<StateEvent[] | null>(null);
  useEffect(() => { setEvents(null); if (run) apiGet<{ events: StateEvent[] }>(`/api/v1/agent/runs/${run.run_id}/state-history`).then((r) => setEvents(r.events)).catch(() => setEvents([])); }, [run?.run_id, run?.status]);
  if (!run) return <p className="muted">Run the workflow or pick a run from Run History.</p>;
  const show = (it: StateItem) => !it.available ? <em className="muted">not available (not yet executed or not applicable)</em> : <pre className="pre">{JSON.stringify(it.value, null, 1)}</pre>;
  return (
    <div className="grid-2">
      <Card title="Current workflow state" subtitle="Read from the persisted LangGraph checkpoint.">
        <dl className="statelist">{Object.entries(run.state).map(([k, v]) => <><dt key={k}>{LABELS[k] ?? k}</dt><dd>{show(v)}</dd></>)}</dl>
      </Card>
      <Card title="How the state changed" subtitle="One entry per recorded checkpoint (real, not simulated).">
        {events === null ? <p className="muted">Loading…</p> : events.length === 0 ? <p className="muted">No checkpoints.</p> :
          <ol>{events.map((e, i) => <li key={i}><strong>{e.node ?? "—"}</strong> changed <span className="muted">{e.changed_keys.length ? e.changed_keys.join(", ") : "nothing"}</span>
            {Object.entries(e.preview).slice(0, 3).map(([k, v]) => <div key={k} className="muted" style={{ fontSize: 11 }}>{k}: {v}</div>)}</li>)}</ol>}
      </Card>
    </div>
  );
}

function History({ onPick, current, refreshKey }: { onPick: (id: string) => void; current?: string; refreshKey?: string }) {
  const [rows, setRows] = useState<RunRow[] | null>(null);
  useEffect(() => { apiGet<{ runs: RunRow[] }>("/api/v1/agent/runs", { limit: 50 }).then((r) => setRows(r.runs)).catch(() => setRows([])); }, [refreshKey]);
  return (
    <Card title="Previous runs" subtitle="From the persisted run index; selecting one re-opens its checkpoint and recorded path in the Workflow Graph tab.">
      {rows === null ? <p className="muted">Loading…</p> : rows.length === 0 ? <p className="muted">No runs yet.</p> :
        <table className="table"><thead><tr><th>Created</th><th>Run</th><th>Question</th><th>Intent</th><th>Status</th><th>Review</th><th /></tr></thead><tbody>
          {rows.map((r) => <tr key={r.run_id} className={r.run_id === current ? "row-sel" : ""}><td>{new Date(r.created_at).toLocaleString()}</td><td>{r.run_id.slice(0, 8)}</td><td>{r.question.slice(0, 70)}</td><td>{r.intent ?? "—"}</td>
            <td>{r.status.replaceAll("_", " ")}</td><td>{r.review_id ? `#${r.review_id}` : "—"}</td><td><button className="btn btn-ghost" onClick={() => onPick(r.run_id)}>Open</button></td></tr>)}</tbody></table>}
    </Card>
  );
}
