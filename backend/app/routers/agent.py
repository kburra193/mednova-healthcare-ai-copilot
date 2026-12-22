"""Phase 4 endpoints: run the LangGraph claim workflow, inspect it, resume it after a human decision. Synthetic data only."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy.orm import Session

from app.agent import architecture, runner, viz
from app.agent.tools import TOOLS
from app.config import Settings, get_settings
from app.database import get_db

router = APIRouter(prefix="/agent", tags=["agent (LangGraph workflow)"])
Uuid = Annotated[str, StringConstraints(min_length=36, max_length=36)]


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    submit_for_review: bool = False          # the ONLY way a write can happen; never inferred by the LLM
    actor_id: str = "analyst_01"
    use_mcp: bool = False                    # route get_claim_details and search_policies through the MCP server (read-only)


class ResumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str | None = None              # APPROVED | REJECTED | NEEDS_REVIEW; omit if the review was already decided elsewhere
    actor_id: str | None = None
    reason: Annotated[str | None, StringConstraints(max_length=500)] = None


@router.get("/tools")
def tools() -> dict:
    return {"tools": [t.describe() for t in TOOLS.values()]}


@router.get("/architecture")
def agent_architecture() -> dict:
    return architecture.architecture()


@router.get("/graph")
def graph_topology() -> dict:
    return viz.topology()


@router.get("/runs/{run_id}/state-history")
def run_state_history(run_id: Uuid, db: Session = Depends(get_db), s: Settings = Depends(get_settings)) -> dict:
    return {"events": runner.state_history(db, s, run_id)}


@router.post("/runs", status_code=201)
def create_run(body: RunRequest, db: Session = Depends(get_db), s: Settings = Depends(get_settings)) -> dict:
    return runner.start_run(db, s, body.question, body.submit_for_review, body.actor_id, use_mcp=body.use_mcp)


@router.get("/runs")
def list_runs(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)) -> dict:
    return {"runs": runner.list_runs(db, limit)}


@router.get("/runs/{run_id}")
def get_run(run_id: Uuid, db: Session = Depends(get_db), s: Settings = Depends(get_settings)) -> dict:
    return {**runner.get_run(db, s, run_id), "work_items": runner.work_items(db, run_id)}


@router.post("/runs/{run_id}/resume")
def resume(run_id: Uuid, body: ResumeRequest, db: Session = Depends(get_db), s: Settings = Depends(get_settings)) -> dict:
    out = runner.resume_run(db, s, run_id, body.decision, body.actor_id, body.reason)
    return {**out, "work_items": runner.work_items(db, run_id)}
