import { useMemo, useState } from "react";
import { Background, Controls, Handle, MarkerType, Position, ReactFlow, ReactFlowProvider, useReactFlow } from "@xyflow/react";
import type { Edge, Node, NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useApi } from "../api/useApi";
import { Card } from "../components/Ui";
import type { Run } from "./agentTypes";

interface Comp { id: string; name: string; type: string; responsibility: string; technology: string; tools: string[]; nodes: string[]; inputs: string; outputs: string; security: string }
interface Arch { types: Record<string, string>; components: Comp[]; edges: { source: string; target: string; label: string; mode: string }[]; note: string }
const ICON: Record<string, string> = { human: "☝", software: "▣", orchestrator: "⇄", llm_component: "✦", service: "≡", model: "◈", storage: "▤", runtime: "⚙", mcp: "⌘", toolset: "⚒" };
const POS: Record<string, [number, number]> = {
  analyst: [0, 0], ui_api: [0, 130], orchestrator: [0, 260], mcp_client: [520, 260], mcp_server: [520, 390], mcp_tools: [520, 520],
  claims: [-540, 560], ml: [-180, 560], policy: [180, 560], recommender: [560, 700],
  governance: [-360, 740], human: [0, 740], executor: [360, 880],
  sqlite: [-540, 900], models: [-180, 900], chroma: [180, 900], ollama: [560, 880],
};
type D = { c: Comp; typeLabel: string; active: boolean | null; selected: boolean };
function ArchNode({ data }: NodeProps<Node<D>>) {
  const { c } = data;
  return (
    <div className={`anode at-${c.type} ${data.selected ? "sel" : ""} ${data.active === true ? "act" : data.active === false ? "dim" : ""}`}>
      <Handle type="target" position={Position.Top} />
      <div className="fn-title"><span className="fn-icon" aria-hidden>{ICON[c.type]}</span>{c.name}</div>
      <div className="fn-sub">{data.typeLabel}</div><Handle type="source" position={Position.Bottom} />
    </div>
  );
}
const nodeTypes = { anode: ArchNode };

function Inner({ arch, run }: { arch: Arch; run: Run | null }) {
  const [sel, setSel] = useState<string | null>(null);
  const rf = useReactFlow();
  const active = useMemo(() => {
    if (!run) return null;
    const st = run.execution.node_status;
    const ran = new Set(Object.entries(st).filter(([, v]) => ["completed", "failed", "awaiting_human"].includes(v)).map(([k]) => k));
    const a: Record<string, boolean> = {};
    arch.components.forEach((c) => { a[c.id] = c.nodes.some((n) => ran.has(n)); });
    a.analyst = a.ui_api = a.orchestrator = true;   // any run goes through the UI, API and the graph engine
    const usedMcp = run.tool_calls.some((c) => c.mode === "mcp");
    a.mcp_client = a.mcp_server = a.mcp_tools = usedMcp;
    ["sqlite", "models", "chroma", "ollama"].forEach((i) => { a[i] = arch.edges.some((e) => (e.target === i && a[e.source]) || (e.source === i && a[e.target])); });
    return a;
  }, [run, arch]);
  const nodes: Node<D>[] = arch.components.map((c) => ({ id: c.id, type: "anode", draggable: false, position: { x: POS[c.id][0], y: POS[c.id][1] },
    data: { c, typeLabel: arch.types[c.type], active: active ? active[c.id] : null, selected: sel === c.id } }));
  const edges: Edge[] = arch.edges.map((e) => { const on = !!(active && active[e.source] && active[e.target]); const mcp = e.mode === "mcp";
    return { id: `${e.source}>${e.target}`, source: e.source, target: e.target, label: e.label, markerEnd: { type: MarkerType.ArrowClosed, color: mcp ? "#7a4fd0" : undefined },
      style: { stroke: mcp ? "#7a4fd0" : on ? "#1f9d6b" : "#8b97a6", strokeWidth: on || mcp ? 2.5 : 1.3, strokeDasharray: mcp ? "7 4" : undefined, opacity: mcp && active && !on ? 0.35 : 1 }, labelStyle: { fontSize: 12, fill: mcp ? "#5b34a8" : undefined } }; });
  const c = arch.components.find((x) => x.id === sel);
  return (
    <div className="flow-layout">
      <div className="flow-wrap" aria-label="Agent architecture">
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.1 }} minZoom={0.2} maxZoom={1.6} nodesConnectable={false}
          onNodeClick={(_, n) => setSel(n.id)} proOptions={{ hideAttribution: true }}><Background gap={20} /><Controls showInteractive={false} /></ReactFlow>
        <button className="btn fit-btn" onClick={() => rf.fitView({ padding: 0.1, duration: 200 })}>Fit to view</button>
      </div>
      <div className="flow-side">
        <Card title="Legend" subtitle="Logical architecture, not a runtime trace">
          <div className="legend">{Object.entries(arch.types).map(([k, v]) => <span key={k} className={`lg at-${k}`}>{ICON[k]} {v}</span>)}</div>
          <p className="muted"><strong>Purple dashed edges = MCP-mediated</strong> (JSON-RPC over stdio, opt-in per run); solid grey/green = direct in-process calls or logical flow. {arch.note} {run ? "Green outline: the component’s real workflow nodes ran in the selected run (infrastructure is inferred from connected components); faded: not used." : "Select or run a workflow to highlight the components it used."}</p>
        </Card>
        <Card title={c ? c.name : "Component inspector"} subtitle={c ? arch.types[c.type] : "Click a component."}>
          {!c ? <p className="muted">Select a component to see its responsibility, technology, tools, inputs/outputs, related workflow nodes and security rules.</p> : <>
            <p>{c.responsibility}</p>
            <dl className="statelist"><dt>Technology</dt><dd>{c.technology}</dd><dt>Related tools</dt><dd>{c.tools.length ? c.tools.join(", ") : "none"}</dd>
              <dt>Related graph nodes</dt><dd>{c.nodes.length ? c.nodes.map((n) => `${n}${run ? ` (${run.execution.node_status[n]?.replace("_", " ")})` : ""}`).join(", ") : "none (not a graph node)"}</dd>
              <dt>Inputs</dt><dd>{c.inputs}</dd><dt>Outputs</dt><dd>{c.outputs}</dd><dt>Security / approval</dt><dd>{c.security}</dd></dl></>}
        </Card>
      </div>
    </div>
  );
}

export function ArchTab({ run }: { run: Run | null }) {
  const arch = useApi<Arch>("/api/v1/agent/architecture");
  if (!arch.data) return <p className="muted">Loading architecture…</p>;
  return <ReactFlowProvider><Inner arch={arch.data} run={run} /></ReactFlowProvider>;
}
