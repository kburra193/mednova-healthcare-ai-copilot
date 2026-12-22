import { useState } from "react";
import { apiGet, apiPost } from "../api/client";
import { useApi } from "../api/useApi";
import { Card } from "../components/Ui";

interface Prop { type?: string; description?: string; pattern?: string; enum?: string[]; anyOf?: { type?: string; enum?: string[] }[]; minimum?: number; maximum?: number; default?: unknown }
interface McpTool { name: string; description: string; input_schema: { properties?: Record<string, Prop>; required?: string[] }; output_schema: unknown; read_only: boolean; annotations: Record<string, boolean> }
interface Server { connected: boolean; transport: string; command: string; server: { name: string; version: string; protocol_version: string; instructions?: string } | null; last_error: string | null }
interface Result { ok: boolean; data?: unknown; error?: { code: string; message: string }; client_latency_ms: number; server_latency_ms: number | null; mode: string; tool: string }

const kind = (p: Prop) => p.type ?? p.anyOf?.find((x) => x.type && x.type !== "null")?.type ?? "string";
const options = (p: Prop) => p.enum ?? p.anyOf?.find((x) => x.enum)?.enum;
const PRESET: Record<string, Record<string, string>> = { get_claim_details: { claim_id: "CLM-0000356" }, predict_denial_risk: { claim_id: "CLM-0000356" }, explain_prediction: { claim_id: "CLM-0000356" },
  investigate_claim_policy: { claim_id: "CLM-0000356" }, search_policies: { query: "What is the timely filing limit for Summit Care Alliance?", payer_id: "P03" }, search_claims: { status: "DENIED", limit: "3" }, get_review_status: { claim_id: "CLM-0000356" } };

export function McpPage() {
  const status = useApi<Server>("/api/v1/mcp/status");
  const [server, setServer] = useState<Server | null>(null);
  const [tools, setTools] = useState<McpTool[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sel, setSel] = useState<McpTool | null>(null);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [res, setRes] = useState<Result | null>(null);
  const [log, setLog] = useState<Result[]>([]);
  const srv = server ?? status.data;

  async function discover() {
    setBusy("Starting the MCP server subprocess and running the protocol handshake (first start takes several seconds)…"); setErr(null);
    try { const r = await apiGet<{ server: Server; tools: McpTool[] }>("/api/v1/mcp/tools"); setServer(r.server); setTools(r.tools); if (!sel) pick(r.tools[0]); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }
  function pick(t: McpTool) { setSel(t); setVals(PRESET[t.name] ?? {}); setRes(null); }
  async function run() {
    if (!sel) return;
    const args: Record<string, unknown> = {};
    Object.entries(sel.input_schema.properties ?? {}).forEach(([k, p]) => { const v = (vals[k] ?? "").trim(); if (v !== "") args[k] = ["integer", "number"].includes(kind(p)) ? Number(v) : v; });
    setBusy(`Calling ${sel.name} through the MCP client…`); setErr(null);
    try { const r = await apiPost<Result>("/api/v1/mcp/call", { tool: sel.name, arguments: args }); setRes(r); setLog((l) => [r, ...l].slice(0, 8)); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(null); }
  }
  async function disconnect() { await apiPost("/api/v1/mcp/disconnect", {}); setServer(null); setTools(null); setSel(null); setRes(null); status.reload(); }

  return (
    <>
      <div className="page-head"><div><h1>MCP Integrations</h1>
        <p className="muted">The backend runs a real <strong>Model Context Protocol</strong> server as a local subprocess (stdio, JSON-RPC) and talks to it with the official MCP client. Everything below is discovered and executed through that client. The server exposes <strong>read-only</strong> tools only; nothing here can write, approve or bypass human review.</p></div>
        <span className="pill pill-synthetic">Synthetic data · local stdio</span></div>
      {err && <div className="callout"><strong>Error</strong>{err}</div>}
      <div className="grid-2">
        <Card title="MCP server" subtitle="Connection is started on demand by the backend client">
          <dl className="statelist"><dt>Server</dt><dd>{srv?.server?.name ?? "mednova-readonly (not connected yet)"}</dd>
            <dt>Status</dt><dd><span className={`pill ${srv?.connected ? "pill-ok" : ""}`}>{srv?.connected ? "connected" : "disconnected"}</span></dd>
            <dt>Transport</dt><dd>{srv?.transport ?? "stdio (local subprocess)"}</dd><dt>Command</dt><dd>{srv?.command}</dd>
            <dt>Protocol version</dt><dd>{srv?.server?.protocol_version ?? "—"}</dd><dt>Tools discovered</dt><dd>{tools ? tools.length : "—"}</dd></dl>
          {srv?.last_error && <p className="pill pill-bad">{srv.last_error}</p>}
          <div className="filters"><button className="btn" disabled={!!busy} onClick={discover}>{tools ? "Re-discover tools" : "Connect and discover tools"}</button>
            <button className="btn btn-ghost" disabled={!!busy || !srv?.connected} onClick={disconnect}>Disconnect (stops subprocess)</button></div>
          {busy && <p className="muted">{busy}</p>}
        </Card>
        <Card title="Security boundary" subtitle="What MCP can and cannot do here">
          <ul><li>Only tools classified <strong>read</strong> are registered; <code>save_prediction</code> and <code>create_review</code> are not exposed.</li>
            <li>No SQL, filesystem or approval tool. Reviews are still created and decided only through the human-approval workflow.</li>
            <li>Inputs are validated by JSON Schema at the protocol layer and again by the shared Pydantic tool layer.</li>
            <li>Local only, no authentication: not a production deployment.</li></ul>
        </Card>
      </div>
      {tools && <div className="review-layout">
        <Card title={`Discovered tools (${tools.length})`} subtitle="Returned by tools/list">
          {tools.map((t) => <div key={t.name} className={`cite ${sel?.name === t.name ? "sel-card" : ""}`} onClick={() => pick(t)} style={{ cursor: "pointer" }}>
            <strong>{t.name}</strong> <span className={`pill ${t.read_only ? "pill-ok" : "pill-bad"}`}>{t.read_only ? "read-only" : "WRITE"}</span><p className="muted">{t.description}</p></div>)}
        </Card>
        {sel && <Card title={`Execute: ${sel.name}`} subtitle="Runs through the MCP client against the MCP server">
          {Object.entries(sel.input_schema.properties ?? {}).map(([k, p]) => (
            <label key={k} className="field"><span><strong>{k}</strong>{sel.input_schema.required?.includes(k) ? " *" : ""} <span className="muted">{kind(p)}{p.pattern ? ` · ${p.pattern}` : ""}{p.maximum ? ` · ≤ ${p.maximum}` : ""}</span></span>
              {options(p) ? <select value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })}><option value="">(unset)</option>{options(p)!.map((o) => <option key={o}>{o}</option>)}</select>
                : <input aria-label={k} value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} placeholder={p.description ?? ""} />}</label>))}
          <div className="filters"><button className="btn" disabled={!!busy} onClick={run}>Execute Tool</button></div>
          <details className="cite"><summary>Input schema (from the server)</summary><pre className="pre">{JSON.stringify(sel.input_schema, null, 1)}</pre></details>
          {res && <div aria-label="Tool result">
            <p><span className={`pill ${res.ok ? "pill-ok" : "pill-bad"}`}>{res.ok ? "success" : "error"}</span> <span className="pill">mode: {res.mode}</span> <span className="pill">round trip {res.client_latency_ms} ms</span>
              {res.server_latency_ms != null && <span className="pill">server {res.server_latency_ms} ms</span>}</p>
            {res.ok ? <pre className="pre" style={{ maxHeight: 360 }}>{JSON.stringify(res.data, null, 1)}</pre> : <p className="answer abstain"><strong>{res.error?.code}</strong>: {res.error?.message}</p>}
          </div>}
        </Card>}
      </div>}
      {log.length > 0 && <Card title="Calls this session" subtitle="Most recent first"><table className="table"><thead><tr><th>Tool</th><th>Result</th><th>Round trip</th><th>Server</th></tr></thead><tbody>
        {log.map((r, i) => <tr key={i}><td>{r.tool}</td><td>{r.ok ? "ok" : r.error?.code}</td><td>{r.client_latency_ms} ms</td><td>{r.server_latency_ms ?? "—"}</td></tr>)}</tbody></table></Card>}
    </>
  );
}
