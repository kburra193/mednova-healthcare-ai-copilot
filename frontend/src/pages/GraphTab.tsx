import { useEffect, useMemo, useState } from "react";
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, ReactFlowProvider, useReactFlow } from "@xyflow/react";
import type { Edge, Node, NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Card } from "../components/Ui";
import type { Rec, Run, Topology } from "./agentTypes";

const SRC: Record<string, { icon: string; label: string }> = {
  llm: { icon: "✦", label: "LLM" }, deterministic: { icon: "≡", label: "Rules" }, tool: { icon: "⚒", label: "Tool" }, human: { icon: "☝", label: "Human" }, boundary: { icon: "●", label: "" },
};
const STATUS: Record<string, string> = { not_executed: "Not executed", completed: "Completed", failed: "Failed", awaiting_human: "Awaiting human approval", skipped: "Skipped", running: "Running" };

// Layered layout from the real edges: rank = longest path from START ignoring back-edges (the recommend <-> validate_output retry loop).
function layout(t: Topology): Record<string, { x: number; y: number }> {
  const out: Record<string, string[]> = {};
  t.edges.forEach((e) => (out[e.source] ||= []).push(e.target));
  const state: Record<string, number> = {}; const back = new Set<string>(); const order: string[] = [];
  const dfs = (n: string) => { state[n] = 1; (out[n] ?? []).forEach((m) => { if (state[m] === 1) back.add(`${n}>${m}`); else if (!state[m]) dfs(m); }); state[n] = 2; order.push(n); };
  dfs("__start__");
  const rank: Record<string, number> = { __start__: 0 };
  [...order].reverse().forEach((n) => (out[n] ?? []).forEach((m) => { if (!back.has(`${n}>${m}`)) rank[m] = Math.max(rank[m] ?? 0, (rank[n] ?? 0) + 1); }));
  const rows: Record<number, string[]> = {};
  t.nodes.forEach((n) => (rows[rank[n.id] ?? 0] ||= []).push(n.id));
  const pos: Record<string, { x: number; y: number }> = {};
  Object.entries(rows).forEach(([r, ids]) => ids.forEach((id, i) => { pos[id] = { x: (i - (ids.length - 1) / 2) * 290, y: Number(r) * 105 }; }));
  return pos;
}

type NData = { label: string; source: string; status: string; selected: boolean; boundary: boolean };
function FlowNode({ data }: NodeProps<Node<NData>>) {
  const s = SRC[data.source] ?? SRC.deterministic;
  return (
    <div className={`fnode st-${data.status} src-${data.source} ${data.selected ? "sel" : ""} ${data.boundary ? "boundary" : ""}`} role="button" aria-label={`${data.label} ${STATUS[data.status] ?? data.status}`}>
      <Handle type="target" position={Position.Top} /><div className="fn-title"><span className="fn-icon" aria-hidden>{s.icon}</span>{data.label}</div>
      {!data.boundary && <div className="fn-sub">{s.label} · {STATUS[data.status] ?? data.status}</div>}<Handle type="source" position={Position.Bottom} />
    </div>
  );
}
const nodeTypes = { fnode: FlowNode };

function Inner({ topo, run }: { topo: Topology; run: Run | null }) {
  const [sel, setSel] = useState<string | null>(null);
  const [step, setStep] = useState<number | null>(null);   // null = whole recorded path
  const [playing, setPlaying] = useState(false);
  const rf = useReactFlow();
  const pos = useMemo(() => layout(topo), [topo]);
  const path = run?.execution.path ?? [];
  const shown = step === null ? path : path.slice(0, step);
  useEffect(() => { setStep(null); setPlaying(false); setSel(null); }, [run?.run_id]);
  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => setStep((s) => { const n = (s ?? 0) + 1; if (n >= path.length) { setPlaying(false); return null; } return n; }), 800);
    return () => clearInterval(t);
  }, [playing, path.length]);

  const status = (id: string) => {
    if (!run) return "not_executed";
    if (id === "__start__" || id === "__end__") return shown.includes(id) ? "completed" : "not_executed";
    const real = run.execution.node_status[id];
    return shown.includes(id) || (step === null && real !== "skipped" && real !== "not_executed") ? real : (step === null ? real : "not_executed");
  };
  const nodes: Node<NData>[] = topo.nodes.map((n) => ({ id: n.id, type: "fnode", position: pos[n.id] ?? { x: 0, y: 0 }, draggable: false,
    data: { label: n.label, source: n.decision_source, status: status(n.id), selected: sel === n.id, boundary: n.kind === "boundary" } }));
  const pairs = new Set(shown.slice(1).map((n, i) => `${shown[i]}>${n}`));
  const edges: Edge[] = topo.edges.map((e) => {
    const on = pairs.has(`${e.source}>${e.target}`);
    return { id: `${e.source}>${e.target}`, source: e.source, target: e.target, animated: false, markerEnd: { type: MarkerType.ArrowClosed, color: on ? "#1f9d6b" : "#a8b3c1" },
      style: { stroke: on ? "#1f9d6b" : "#a8b3c1", strokeWidth: on ? 3 : 1.3, strokeDasharray: e.conditional && !on ? "6 4" : undefined, opacity: run && !on ? 0.55 : 1 } };
  });
  const info = sel ? topo.nodes.find((n) => n.id === sel) : null;
  const det = sel && run ? run.execution.node_details[sel] : null;
  const rec: Rec | null = run?.final?.recommendation ?? run?.recommendation ?? null;
  const cites = rec && sel && ["recommend", "validate_output", "submit_review", "retrieve_policies", "investigate_policy"].includes(sel) ? rec.citations : [];

  return (
    <div className="flow-layout">
      <div className="flow-wrap" aria-label="Workflow graph">
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.12 }} minZoom={0.2} maxZoom={1.6} nodesConnectable={false}
          onNodeClick={(_, n) => setSel(n.id)} proOptions={{ hideAttribution: true }}>
          <Background gap={20} /><Controls showInteractive={false} />
        </ReactFlow>
        <button className="btn fit-btn" onClick={() => rf.fitView({ padding: 0.12, duration: 200 })}>Fit to view</button>
      </div>
      <div className="flow-side">
        <Card title="Legend" subtitle={topo.source}>
          <div className="legend">{Object.entries(STATUS).filter(([k]) => k !== "running").map(([k, v]) => <span key={k} className={`lg st-${k}`}>{v}</span>)}</div>
          <p className="muted">Border color shows the decision source: <strong>✦ LLM</strong>, <strong>≡ rules</strong>, <strong>⚒ tool</strong>, <strong>☝ human</strong>. Dashed lines are conditional routes; the green path is the recorded one. “Running” is not shown: the API is synchronous, so there are no live events, only a replay of the recorded run.</p>
        </Card>
        {run && path.length > 0 && <Card title="Replay of the recorded path" subtitle="Not live: steps come from the stored trace.">
          <div className="filters"><button className="btn" onClick={() => { setStep(1); setPlaying(true); }}>Replay</button>
            <button className="btn btn-ghost" onClick={() => { setPlaying(false); setStep((s) => Math.max(1, (s ?? path.length) - 1)); }}>Back</button>
            <button className="btn btn-ghost" onClick={() => { setPlaying(false); setStep((s) => (s === null ? null : s + 1 >= path.length ? null : s + 1)); }}>Next</button>
            <button className="btn btn-ghost" onClick={() => { setPlaying(false); setStep(null); }}>Show all</button></div>
          <p className="muted">Step {step ?? path.length} of {path.length}: {shown[shown.length - 1]}</p></Card>}
        <Card title={info ? `Node inspector: ${info.label}` : "Node inspector"} subtitle={info ? `${info.id}` : "Click a node."}>
          {!info ? <p className="muted">Select a node to see its purpose, decision source, status, tool calls and evidence.</p> : <>
            <p>{info.purpose}</p>
            <p><span className={`pill src-pill-${info.decision_source}`}>{SRC[info.decision_source]?.label || "Boundary"}</span> <span className="pill">{STATUS[det?.status ?? "not_executed"] ?? det?.status}</span> {det?.latency_ms != null && <span className="pill">{det.latency_ms} ms (tool time)</span>}</p>
            {!run && <p className="muted">No run selected: showing topology only.</p>}
            {det?.events.map((e, i) => <p key={i}><span className="pill">{e.decision_by}</span> {e.detail}</p>)}
            {det?.tool_calls.map((c, i) => <details key={i} className="cite"><summary><strong>{c.tool}</strong> ({c.access}, {c.mode ?? "direct"}) · {c.status} · {c.latency_ms} ms{c.error ? ` · ${c.error.code}` : ""}</summary>
              <p className="muted">Validated input</p><pre className="pre">{String(typeof c.input === "string" ? c.input : JSON.stringify(c.input))}</pre>
              <p className="muted">Output (truncated)</p><pre className="pre">{c.output ?? "—"}</pre>{c.error && <p className="pill pill-bad">{c.error.message}</p>}</details>)}
            {det && det.events.length === 0 && det.tool_calls.length === 0 && <p className="muted">Not executed in this run.</p>}
            {cites.length > 0 && <><h4>Evidence citations</h4>{cites.map((c, i) => <p key={i} className="muted">{c.policy_id} · {c.section} · similarity {c.similarity.toFixed(3)}</p>)}</>}
            {info.decision_source === "llm" && <p className="muted">The model’s hidden reasoning is not shown or stored; only its validated output is.</p>}
          </>}
        </Card>
      </div>
    </div>
  );
}

export function GraphTab({ topo, run }: { topo: Topology | null; run: Run | null }) {
  if (!topo) return <p className="muted">Loading graph topology…</p>;
  return <ReactFlowProvider><Inner topo={topo} run={run} /></ReactFlowProvider>;
}
