"""Graph topology (read from the COMPILED LangGraph) and per-run execution overlay (built from the recorded trace and tool calls)."""
from __future__ import annotations

import json

from app.agent import graph as G

# Metadata for each real node. A test asserts these keys equal the compiled graph's nodes, so nothing here can be invented.
NODE_META = {
    "validate_input": ("Validate input", "deterministic", "Length limits, one claim per request, claim-id extraction, synthetic actor check."),
    "classify_intent": ("Classify intent", "llm", "LLM returns JSON validated by Pydantic; keyword rules are the fallback and can override."),
    "fetch_claim": ("Fetch claim", "tool", "get_claim_details: verified claim facts and recorded outcome."),
    "predict_risk": ("Predict risk", "tool", "predict_denial_risk and explain_prediction (ML + SHAP)."),
    "retrieve_policies": ("Retrieve policies", "tool", "search_policies over the policy knowledge base (payer and date filtered)."),
    "investigate_policy": ("Investigate policy", "tool", "investigate_claim_policy: read-only Phase 3 investigation."),
    "recommend": ("Draft recommendation", "llm", "LLM drafts summary, steps and missing information as validated JSON."),
    "validate_output": ("Validate output", "deterministic", "Citations, numbers and claim ids checked against evidence; business action and review eligibility by rule; one retry."),
    "submit_review": ("Submit review", "deterministic", "Only if requested: save_prediction + create_review (PENDING). The only write step."),
    "human_approval": ("Human approval", "human", "Graph pauses (interrupt). A person approves, rejects or marks needs-review."),
    "approved_action": ("Approved internal action", "deterministic", "After approval only: opens an internal work item. Nothing external."),
    "review_status": ("Review status", "tool", "get_review_status for an existing review."),
    "answer_policy": ("Answer policy question", "llm", "Grounded Q&A through the Phase 3 RAG pipeline (its own guards)."),
    "final_response": ("Final response", "deterministic", "Assembles the response; refusals and clarifications are produced here."),
}


def topology() -> dict:
    g = G.build_graph(None).get_graph()
    nodes = [{"id": n, "kind": "boundary", "label": n.strip("_").upper(), "purpose": "Graph entry point." if "start" in n else "Graph exit point.",
              "decision_source": "boundary"} if n.startswith("__") else
             {"id": n, "kind": "node", "label": NODE_META[n][0], "decision_source": NODE_META[n][1], "purpose": NODE_META[n][2]}
             for n in g.nodes]
    edges = [{"source": e.source, "target": e.target, "conditional": bool(e.conditional)} for e in g.edges]
    return {"nodes": nodes, "edges": edges, "source": "langgraph compiled StateGraph.get_graph()"}


def _short(v, n=300):
    s = json.dumps(v, default=str) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + "…"


def execution(state: dict, paused: bool, status: str) -> dict:
    """Overlay for the graph. All of it is derived from recorded trace entries and tool-call records (no live progress is claimed)."""
    trace, calls, errors = state.get("trace", []), state.get("tool_calls", []), state.get("errors", [])
    order = [t["node"] for t in trace]
    if paused and "human_approval" not in order:
        order.append("human_approval")
    done = set(order)
    failed_nodes = {c.get("node") for c in calls if c["status"] == "error"} - {None}
    if status == "failed":
        failed_nodes |= {order[-2]} if len(order) > 1 and order[-1] == "final_response" else set()
    nstat: dict[str, str] = {}
    for n in NODE_META:
        if n in done:
            nstat[n] = "failed" if n in failed_nodes else "completed"
        else:
            nstat[n] = "not_executed" if paused else "skipped"
    if paused:
        nstat["human_approval"] = "awaiting_human"
    path = ["__start__"] + [n for i, n in enumerate(order) if i == 0 or n != order[i - 1]]
    if not paused:
        path.append("__end__")
    details = {}
    for n in NODE_META:
        t = [x for x in trace if x["node"] == n]
        tc = [{"tool": c["tool"], "access": c["access"], "status": c["status"], "latency_ms": c["latency_ms"], "input": _short(c.get("input", {})),
               "output": c.get("output"), "error": c["error"], "mode": c.get("mode", "direct"), "server_latency_ms": c.get("server_latency_ms")} for c in calls if c.get("node") == n]
        details[n] = {"status": nstat[n], "events": [{"decision_by": x["decision_by"], "detail": x["detail"]} for x in t], "tool_calls": tc,
                      "latency_ms": sum(c["latency_ms"] for c in tc) or None}
    return {"node_status": nstat, "path": path, "node_details": details,
            "mode": "completed-run replay (the API is synchronous; no live events)"}


def state_summary(values: dict) -> dict:
    """Current state with large fields summarised, labelled unavailable where not yet set."""
    def pick(k, f=lambda v: v):
        v = values.get(k)
        return {"available": v is not None and v != [], "value": f(v) if v not in (None, []) else None}
    f = values.get("claim_facts")
    return {
        "run_id": pick("run_id"), "intent": pick("intent"), "intent_source": pick("intent_source"), "claim_id": pick("claim_id"),
        "verified_claim_facts": pick("claim_facts"),
        "historical_outcome": {"available": bool(f), "value": {"status": f["recorded_claim_status"], "reason": f["recorded_denial_reason"]} if f else None},
        "predicted_risk": pick("prediction"), "explanation": pick("explanation"),
        "policy_evidence": pick("policy_evidence", lambda v: [{"policy_id": h["policy_id"], "section": h["section"], "similarity": h["similarity"]} for h in v]),
        "recommendation": pick("recommendation", lambda v: {"source": v.get("source"), "summary": v.get("summary"), "claim_stage": v.get("claim_stage"),
                                                           "proposed_action": v.get("proposed_action")}),
        "review_id": {"available": bool((values.get("approval") or {}).get("review_id")), "value": (values.get("approval") or {}).get("review_id")},
        "approval_status": {"available": bool(values.get("approval")), "value": (values.get("approval") or {}).get("status")},
        "internal_action": {"available": bool((values.get("approval") or {}).get("action_taken")), "value": (values.get("approval") or {}).get("action_taken")},
        "workflow_status": pick("status"),
    }


def state_history(graph, cfg) -> list[dict]:
    """Real recorded checkpoints: what each executed step changed in the state."""
    snaps = list(reversed(list(graph.get_state_history(cfg))))
    out, prev = [], None
    for sn in snaps:
        cur = {k: json.dumps(v, default=str, sort_keys=True) for k, v in sn.values.items()}
        if prev is not None:
            changed = sorted(k for k in cur if cur[k] != prev.get(k) and k not in ("trace", "tool_calls"))
            node = prev_next[0] if prev_next else None
            out.append({"step": sn.metadata.get("step"), "node": node, "changed_keys": changed,
                        "preview": {k: _short(sn.values[k], 160) for k in changed[:6]}})
        prev, prev_next = cur, list(sn.next)
    return out
