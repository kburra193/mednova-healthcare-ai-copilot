"""Run lifecycle around the compiled graph: start, inspect, resume. Checkpoints persist in a separate SQLite file (thread_id = run_id)."""
from __future__ import annotations

import sqlite3
import threading
import uuid
from datetime import datetime, timezone

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent import graph as G
from app.agent import viz
from app.agent.tools import ToolContext
from app.config import Settings
from app.errors import ApiError
from app.ml.service import get_model_service
from app.models_agent import AgentRun, AgentWorkItem
from app.rag.ollama import get_client
from app.services import reviews_service

_lock = threading.Lock()
_graphs: dict[str, tuple] = {}


def get_graph(path: str):
    """One compiled graph + SqliteSaver per checkpoint file (the saver holds one connection, guarded by a lock)."""
    with _lock:
        if path not in _graphs:
            conn = sqlite3.connect(path, check_same_thread=False)
            saver = SqliteSaver(conn)
            _graphs[path] = (G.build_graph(saver), conn)
        return _graphs[path][0]


def reset_graphs() -> None:
    """Drop cached graphs/connections (used by tests to simulate a process restart: state must come back from disk)."""
    with _lock:
        for _, conn in _graphs.values():
            conn.close()
        _graphs.clear()


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _attach(run_id: str, db: Session, s: Settings, ollama=None, model_service=None) -> ToolContext:
    ctx = ToolContext(db=db, ollama=ollama or get_client(), settings=s, model_service=model_service or get_model_service,
                      max_calls=s.agent_max_tool_calls)
    import time
    ctx.deadline = time.monotonic() + s.agent_time_budget_s
    G.CONTEXTS[run_id] = ctx
    return ctx


def _config(run_id: str, s: Settings) -> dict:
    return {"configurable": {"thread_id": run_id}, "recursion_limit": s.agent_recursion_limit}


def _pending(graph, cfg) -> dict | None:
    for t in graph.get_state(cfg).tasks:
        for i in t.interrupts:
            return i.value
    return None


def _sync_row(db: Session, run_id: str, state: dict, paused: bool) -> None:
    row = db.get(AgentRun, run_id)
    ap = state.get("approval") or {}
    row.intent, row.claim_id = state.get("intent"), state.get("claim_id")
    row.review_id = ap.get("review_id")
    row.status = "awaiting_human_decision" if paused else state.get("status", "completed")
    row.updated_at = _now()
    db.commit()


def _run(db, graph, run_id, s, inp):
    cfg = _config(run_id, s)
    try:
        graph.invoke(inp, cfg)
    except GraphRecursionError:
        msg = "Workflow iteration limit reached; the run was stopped."
        err = {"code": "iteration_limit", "message": msg}
        graph.update_state(cfg, {"status": "failed", "errors": [err], "final": {"status": "failed", "message": msg, "errors": [err]}}, as_node="final_response")
    finally:
        G.CONTEXTS.pop(run_id, None)
    return view(db, graph, run_id, s)


def start_run(db: Session, s: Settings, question: str, submit_for_review: bool, actor_id: str, ollama=None, model_service=None, use_mcp: bool = False) -> dict:
    run_id = str(uuid.uuid4())
    db.add(AgentRun(run_id=run_id, question=(question or "")[:1000], status="running", actor_id=actor_id or "analyst_01", created_at=_now(), updated_at=_now()))
    db.commit()
    graph = get_graph(s.checkpoint_db)
    _attach(run_id, db, s, ollama, model_service)
    return _run(db, graph, run_id, s, {"run_id": run_id, "question": question or "", "submit_for_review": bool(submit_for_review), "use_mcp": bool(use_mcp),
                                       "actor_id": actor_id or "analyst_01", "tool_calls": [], "trace": [], "errors": []})


def view(db: Session, graph, run_id: str, s: Settings) -> dict:
    cfg = _config(run_id, s)
    snap = graph.get_state(cfg)
    st = snap.values
    if not st:
        raise ApiError(404, "run_not_found", f"Run {run_id} has no checkpoint.")
    pending = _pending(graph, cfg)
    paused = pending is not None
    _sync_row(db, run_id, st, paused)
    ap = st.get("approval")
    if paused and ap and ap.get("review_id"):       # show the live review status, not the one captured at pause time
        db.expire_all()
        ap = {**ap, "status": reviews_service.get_review(db, ap["review_id"])["review_status"]}
    row = db.get(AgentRun, run_id)
    return {"run_id": run_id, "status": row.status, "paused": paused, "question": st.get("question"), "intent": st.get("intent"),
            "intent_source": st.get("intent_source"), "claim_id": st.get("claim_id"), "pending_interrupt": pending,
            "approval": ap, "trace": st.get("trace", []), "tool_calls": st.get("tool_calls", []), "errors": st.get("errors", []),
            "final": (st.get("final") if not paused else None), "recommendation": st.get("recommendation"),
            "execution": viz.execution(st, paused, row.status), "state": viz.state_summary(st),
            "created_at": row.created_at.isoformat() + "Z", "updated_at": row.updated_at.isoformat() + "Z"}


def state_history(db: Session, s: Settings, run_id: str) -> list[dict]:
    if db.get(AgentRun, run_id) is None:
        raise ApiError(404, "run_not_found", f"Run {run_id} does not exist.")
    return viz.state_history(get_graph(s.checkpoint_db), _config(run_id, s))


def get_run(db: Session, s: Settings, run_id: str) -> dict:
    if db.get(AgentRun, run_id) is None:
        raise ApiError(404, "run_not_found", f"Run {run_id} does not exist.")
    return view(db, get_graph(s.checkpoint_db), run_id, s)


def list_runs(db: Session, limit: int = 20) -> list[dict]:
    rows = db.scalars(select(AgentRun).order_by(AgentRun.created_at.desc()).limit(limit)).all()
    return [{"run_id": r.run_id, "question": r.question, "intent": r.intent, "claim_id": r.claim_id, "status": r.status, "review_id": r.review_id,
             "created_at": r.created_at.isoformat() + "Z"} for r in rows]


def resume_run(db: Session, s: Settings, run_id: str, decision: str | None, actor_id: str | None, reason: str | None, ollama=None, model_service=None) -> dict:
    row = db.get(AgentRun, run_id)
    if row is None:
        raise ApiError(404, "run_not_found", f"Run {run_id} does not exist.")
    graph = get_graph(s.checkpoint_db)
    cfg = _config(run_id, s)
    snap = graph.get_state(cfg)
    if _pending(graph, cfg) is None:
        raise ApiError(409, "not_paused", "This run is not waiting for a human decision.")
    review_id = (snap.values.get("approval") or {}).get("review_id")
    if decision:
        if decision not in ("APPROVED", "REJECTED", "NEEDS_REVIEW"):
            raise ApiError(422, "invalid_decision", "decision must be APPROVED, REJECTED or NEEDS_REVIEW.")
        if not reason or len(reason.strip()) < 3:
            raise ApiError(422, "reason_required", "A reason of at least 3 characters is required.")
        cur = reviews_service.get_review(db, review_id)
        reviews_service.change_status(db, review_id, cur["record_version"], actor_id or "", decision, reason.strip())   # audited, version-checked
    else:                                           # decision may already have been taken in the Claims Review page
        if reviews_service.get_review(db, review_id)["review_status"] == "PENDING":
            raise ApiError(409, "decision_required", "The review is still PENDING. Decide it (Approve / Reject / Needs Review) first.")
    _attach(run_id, db, s, ollama, model_service)
    return _run(db, graph, run_id, s, Command(resume=True))


def work_items(db: Session, run_id: str) -> list[dict]:
    return [{"item_id": i.item_id, "action": i.action_text, "status": i.status} for i in db.scalars(select(AgentWorkItem).where(AgentWorkItem.run_id == run_id))]
