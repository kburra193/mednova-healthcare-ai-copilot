import { useState } from "react";
import { useApi } from "../api/useApi";
import type { PolicyFull, PolicyList, RagHealth, RagEval } from "../api/types";
import { Empty, ErrorState, Loading } from "../components/StateViews";
import { Card, KpiCard } from "../components/Ui";
import { num } from "../lib";

export function PoliciesPage() {
  const [f, setF] = useState({ payer_id: "", category: "", q: "", as_of: "" });
  const [sel, setSel] = useState<string | null>(null);
  const list = useApi<PolicyList>("/api/v1/rag/policies", f);
  const health = useApi<RagHealth>("/api/v1/rag/health");
  const ev = useApi<RagEval>("/api/v1/rag/evaluation");
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((p) => ({ ...p, [k]: e.target.value }));
  const h = health.data;
  return (
    <>
      <div className="page-head"><div><h1>Policy Knowledge Base</h1>
        <p className="muted">Fictional payer policies used for retrieval-augmented answers. Every document is invented and must not be used for real insurance, coverage or billing decisions.</p></div>
        <span className="pill pill-synthetic">Fictional documents</span></div>

      {health.error && <ErrorState error={health.error} onRetry={health.reload} />}
      {h && (
        <>
          <div className="kpi-grid">
            <KpiCard label="Index" value={h.index.indexed ? "Indexed" : "Not indexed"} tone={h.index.indexed ? "teal" : "alert"} hint={h.index.metrics ? `built in ${h.index.metrics.elapsed_seconds}s` : undefined} />
            <KpiCard label="Documents" value={num(h.index.documents_on_disk)} hint="on disk" /><KpiCard label="Chunks" value={num(h.index.chunks)} tone="slate" hint={`size ${h.thresholds.chunk_size} / overlap ${h.thresholds.chunk_overlap} chars`} />
            <KpiCard label="Embedding model" value={h.embedding_model.name} tone="slate" hint={`${h.index.metrics?.embedding_dimensions ?? "?"} dimensions · ${h.embedding_model.available ? "available" : "MISSING"}`} />
            <KpiCard label="Chat model" value={h.chat_model.name} tone="slate" hint={h.chat_model.available ? `Ollama ${h.ollama.version}` : "model MISSING"} />
          </div>
          {!h.ready && <div className="state state-error" role="alert"><strong>RAG is not ready</strong>
            <span>{!h.ollama.reachable ? (h.ollama.error ?? "Ollama is not reachable.") : !h.chat_model.available || !h.embedding_model.available ? "A required model is missing in Ollama." : "The policy index is empty."}</span>
            <code className="cmd">ollama pull {h.chat_model.name}; ollama pull {h.embedding_model.name}; cd backend; .\.venv\Scripts\python.exe -m scripts.ingest_policies</code></div>}
        </>
      )}

      <div className={sel ? "review-layout" : ""}>
        <Card title="Documents">
          <div className="filters">
            <input aria-label="Search policies" placeholder="Search ID or title" value={f.q} onChange={set("q")} />
            <input aria-label="Payer" placeholder="Payer (P03)" value={f.payer_id} onChange={set("payer_id")} maxLength={3} />
            <select aria-label="Category" value={f.category} onChange={set("category")}><option value="">All categories</option>{list.data?.categories.map((c) => <option key={c}>{c}</option>)}</select>
            <input aria-label="In effect on" type="date" value={f.as_of} onChange={set("as_of")} title="Only policies in effect on this date" />
          </div>
          {list.loading && !list.data && <Loading />}{list.error && <ErrorState error={list.error} onRetry={list.reload} />}
          {list.data && list.data.items.length === 0 && <Empty title="No policies match" />}
          {list.data && list.data.items.length > 0 && (
            <div className="table-wrap"><table className="table compact"><thead><tr><th>Policy ID</th><th>Title</th><th>Payer</th><th>Category</th><th>Version</th><th>Effective</th></tr></thead>
              <tbody>{list.data.items.map((p) => (
                <tr key={p.policy_id} className={`clickable ${sel === p.policy_id ? "selected" : ""}`} tabIndex={0} onClick={() => setSel(p.policy_id)} onKeyDown={(e) => e.key === "Enter" && setSel(p.policy_id)}>
                  <td><strong>{p.policy_id}</strong></td><td className="wrap">{p.title}{p.adversarial_fixture && <span className="pill pill-bad"> security test fixture</span>}</td>
                  <td>{p.payer_id}</td><td>{p.category}</td><td>v{p.version}</td><td>{p.effective_date}{p.superseded_date && <span className="muted"> → {p.superseded_date} (superseded)</span>}</td></tr>))}</tbody></table></div>)}
        </Card>
        {sel && <Preview id={sel} onClose={() => setSel(null)} />}
      </div>

      {ev.data && <Evaluation e={ev.data} />}
      {ev.error && ev.error.code !== "evaluation_not_run" && <ErrorState error={ev.error} onRetry={ev.reload} />}
    </>
  );
}

function Preview({ id, onClose }: { id: string; onClose: () => void }) {
  const d = useApi<PolicyFull>(`/api/v1/rag/policies/${id}`);
  return (
    <aside className="card side-panel" aria-label="Document preview">
      <header className="card-head"><div><h2>{id}</h2>{d.data && <p className="muted">{d.data.title} · v{d.data.version} · {d.data.category}</p>}</div><button className="btn btn-sm" onClick={onClose}>Close</button></header>
      {d.loading && <Loading />}{d.error && <ErrorState error={d.error} onRetry={d.reload} />}
      {d.data && <>
        <p className="muted">{d.data.preamble.replace(/^#.*\n+/, "").replace(/^>\s*/gm, "")}</p>
        {d.data.sections_text.map((s) => <div key={s.heading}><h3 className="sub">{s.heading}</h3><p>{s.text}</p></div>)}</>}
    </aside>
  );
}

function Evaluation({ e }: { e: RagEval }) {
  const s = e.summary, pc = (v: number | null) => (v === null ? "n/a" : `${(v * 100).toFixed(0)}%`);
  return (
    <Card title="RAG evaluation (saved results)" subtitle={`${s.n_questions} questions · ${e.chat_model} + ${e.embedding_model} · ${new Date(e.generated_at_utc).toLocaleString()}`}>
      <div className="kpi-grid">
        <KpiCard label={`Precision@${s.top_k}`} value={pc(s.retrieval.mean_precision_at_k)} hint="policy-level, deterministic" /><KpiCard label={`Recall@${s.top_k}`} value={pc(s.retrieval.mean_recall_at_k)} tone="teal" hint="deterministic" />
        <KpiCard label="Valid citations" value={pc(s.citations.valid_citation_rate)} tone="slate" hint="cited passage was retrieved" /><KpiCard label="Correct abstentions" value={pc(s.abstention.correct_abstain_rate_on_should_abstain)} tone="slate" hint={`of ${s.abstention.n_should_abstain} should-abstain`} />
        <KpiCard label="Keyword-proxy correctness" value={pc(s.answer_correctness_keyword_proxy.pass_rate)} tone="alert" hint="proxy, not a semantic judgement" /><KpiCard label="Median LLM latency" value={`${(s.latency_ms_llm_calls.median / 1000).toFixed(1)} s`} tone="slate" hint={`p95 ${(s.latency_ms_llm_calls.p95 / 1000).toFixed(1)} s`} />
      </div>
      <div className="table-wrap"><table className="table compact"><thead><tr><th>ID</th><th>Type</th><th>Question</th><th className="r">Best sim.</th><th className="r">P@K</th><th className="r">R@K</th><th>Abstained</th><th>Keyword check</th></tr></thead>
        <tbody>{e.rows.map((r) => (<tr key={r.id}><td>{r.id}</td><td>{r.type}</td><td className="wrap">{r.question}</td><td className="r">{r.best_similarity?.toFixed(2) ?? "—"}</td>
          <td className="r">{r.precision_at_k?.toFixed(2) ?? "—"}</td><td className="r">{r.recall_at_k?.toFixed(2) ?? "—"}</td><td>{r.quarantine_on.abstained ? "yes" : "no"}{r.quarantine_on.abstention_correct ? "" : " ✗"}</td>
          <td>{r.quarantine_on.must_include_pass === null && r.quarantine_on.must_not_include_pass === null ? "—" : (r.quarantine_on.must_include_pass !== false && r.quarantine_on.must_not_include_pass !== false) ? "pass" : "FAIL"}</td></tr>))}</tbody></table></div>
      <p className="muted">{e.caveats.join(" ")}</p>
    </Card>
  );
}
