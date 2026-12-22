"""Typed tools over EXISTING services. No raw SQL access for the LLM; each tool is a fixed, parameterised capability.

access = "read": no state change. access = "write": changes the operational tables (prediction history / review queue only), and is
refused unless the workflow has deterministically enabled writes for that step. Nothing here touches claims or outcomes.
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.agent import schemas as S
from app.config import Settings
from app.errors import ApiError
from app.ml.service import ModelService
from app.models import Claim, ClaimOutcome
from app.models_ops import ClaimReview
from app.rag import investigate as inv
from app.rag.ollama import OllamaClient
from app.rag.retrieval import retrieve
from app.services import predictions_service, reviews_service
from app.services.filters import ClaimFilters


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


@dataclass
class ToolContext:
    db: Session
    ollama: OllamaClient
    settings: Settings
    model_service: Callable[[], ModelService]
    max_calls: int = 12
    deadline: float = field(default_factory=lambda: time.monotonic() + 150)
    writes_enabled: bool = False
    calls: list[dict] = field(default_factory=list)
    memo: dict = field(default_factory=dict)

    def time_left(self) -> float:
        return self.deadline - time.monotonic()


@dataclass
class Tool:
    name: str
    purpose: str
    access: str                       # "read" | "write"
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    fn: Callable[[ToolContext, Any], dict]

    def describe(self) -> dict:
        return {"name": self.name, "purpose": self.purpose, "access": self.access,
                "input_schema": self.input_model.model_json_schema(), "output_schema": self.output_model.model_json_schema()}


def _claim_features_row(db: Session, claim_id: str) -> dict:
    row = db.execute(text("SELECT hospital_id, payer_id, procedure_code, billed_amount_cents, authorization_status, submission_lag_days, "
                          "patient_age_band, place_of_service FROM claim_features WHERE claim_id=:c"), {"c": claim_id}).mappings().first()
    if not row:
        raise ApiError(404, "claim_not_found", f"Claim {claim_id} was not found.")
    d = dict(row)
    d["billed_amount_usd"] = d.pop("billed_amount_cents") / 100
    return d


def _compare(ctx: ToolContext, claim_id: str) -> dict:
    if claim_id not in ctx.memo:
        ctx.memo[claim_id] = ctx.model_service().compare(_claim_features_row(ctx.db, claim_id))
    return ctx.memo[claim_id]


# ----------------------------------- implementations -----------------------------------
def _get_claim(ctx, a: S.GetClaimIn) -> dict:
    f = inv.load_facts(ctx.db, a.claim_id)
    return {"claim_id": f["claim_id"], "hospital": f["hospital"], "payer_id": f["payer_id"], "payer": f["payer"], "payer_type": f["payer_type"],
            "procedure_code": f["procedure_code"], "procedure": f["procedure"], "service_category": f["service_category"],
            "requires_authorization": bool(f["requires_authorization"]), "authorization_status": f["authorization_status"],
            "billed_amount_usd": f["billed_amount_usd"], "date_of_service": str(f["date_of_service"]), "submission_date": str(f["submission_date"]),
            "submission_lag_days": f["submission_lag_days"], "timely_filing_days": f["timely_filing_days"],
            "recorded_claim_status": f["claim_status"], "recorded_denial_reason": f["denial_reason_description"], "recorded_denial_code": f["denial_reason_code"]}


def _search_claims(ctx, a: S.SearchClaimsIn) -> dict:
    f = ClaimFilters(hospital_id=a.hospital_id, payer_id=a.payer_id, status=a.status, authorization_status=a.authorization_status)
    conds = f.conditions()
    base = select(Claim, ClaimOutcome.claim_status).join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id).where(*conds)
    total = ctx.db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = ctx.db.execute(base.order_by(Claim.claim_id).limit(a.limit)).all()
    return {"total": total, "claims": [{"claim_id": c.claim_id, "hospital_id": c.hospital_id, "payer_id": c.payer_id, "procedure_code": c.procedure_code,
                                        "billed_amount_usd": c.billed_amount_cents / 100, "status": st} for c, st in rows]}


def _predict(ctx, a: S.ClaimOnlyIn) -> dict:
    c = _compare(ctx, a.claim_id)
    lr, xg = c["results"]
    sc = lambda r: {"probability": r["probability"], "risk_level": r["risk_level"], "decision_threshold": r["decision_threshold"]}  # noqa: E731
    return {"claim_id": a.claim_id, "model_version": xg["model_version"], "xgboost": sc(xg), "logistic_regression": sc(lr)}


def _explain(ctx, a: S.ClaimOnlyIn) -> dict:
    e = _compare(ctx, a.claim_id)["results"][1]["explanation"]
    return {"claim_id": a.claim_id, "units": e["units"], "base_value_log_odds": e["base_value_log_odds"], "model_log_odds": e["model_log_odds"],
            "additivity_error": e["additivity_error"], "note": e["note"],
            "top_contributions": [{"label": c["label"], "value": c["value"], "contribution": c["contribution"]} for c in e["contributions"][:5]]}


def _search_policies(ctx, a: S.SearchPoliciesIn) -> dict:
    s = ctx.settings
    r = retrieve(ctx.ollama, s.chroma_dir, a.query, a.top_k, s.min_similarity, a.payer_id, None, date.fromisoformat(a.as_of) if a.as_of else None)
    return {"query": a.query, "best_similarity": r["best_similarity"], "sufficient_evidence": r["sufficient_evidence"],
            "hits": [{k: h[k] for k in ("policy_id", "section", "title", "payer_id", "similarity", "above_threshold", "suspicious_instruction", "text")} for h in r["results"]]}


def _investigate(ctx, a: S.ClaimOnlyIn) -> dict:
    s = ctx.settings
    r = inv.investigate(ctx.db, ctx.ollama, s.chroma_dir, s.top_k, s.min_similarity, a.claim_id, None, "Not requested by this tool.")
    return {"claim_id": a.claim_id, "policy_checks": r["policy_checks"], "policy_evidence": r["policy_evidence"],
            "suggested_investigation_steps": r["suggested_investigation_steps"], "missing_information": r["missing_information"],
            "citations": r["citations"], "llm_status": r["llm"]["status"], "read_only": r["read_only"]}


def _save_prediction(ctx, a: S.SavePredictionIn) -> dict:
    inp = _claim_features_row(ctx.db, a.claim_id)
    run, created = predictions_service.save_prediction(ctx.db, ctx.model_service(), inp, a.claim_id, a.idempotency_key)
    xg = next(r for r in run["results"] if r["model_name"] == "xgboost")
    return {"run_id": run["run_id"], "prediction_type": run["prediction_type"], "created": created,
            "xgboost_probability": xg["probability"], "xgboost_risk_level": xg["risk_level"]}


def _review_out(r: dict, created: bool | None = None) -> dict:
    return {"review_id": r["review_id"], "claim_id": r["claim_id"], "review_status": r["review_status"], "record_version": r["record_version"],
            "proposed_action": r["proposed_action"], "assigned_analyst_id": r["assigned_analyst_id"], "latest_comment": r.get("latest_comment"), "created": created}


def _create_review(ctx, a: S.CreateReviewIn) -> dict:
    r, created = reviews_service.create_review(ctx.db, a.prediction_run_id, a.actor_id, a.comment, a.proposed_action)
    return _review_out(r, created)


def _review_status(ctx, a: S.ReviewStatusIn) -> dict:
    if a.review_id is None and a.claim_id is None:
        raise ToolError("invalid_input", "Provide review_id or claim_id.")
    rid = a.review_id
    if rid is None:
        rid = ctx.db.scalar(select(ClaimReview.review_id).where(ClaimReview.claim_id == a.claim_id).order_by(ClaimReview.review_id.desc()).limit(1))
        if rid is None:
            raise ToolError("no_review", f"Claim {a.claim_id} has no review.")
    ctx.db.expire_all()
    return _review_out(reviews_service.get_review(ctx.db, rid))


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("get_claim_details", "Verified facts about one claim from the database (including its recorded synthetic outcome).", "read", S.GetClaimIn, S.ClaimFactsOut, _get_claim),
    Tool("search_claims", "Find up to 10 claims by hospital, payer, status or authorization status (fixed filters, no free SQL).", "read", S.SearchClaimsIn, S.SearchClaimsOut, _search_claims),
    Tool("predict_denial_risk", "Denial-probability estimates from both ML models for a stored claim, using pre-submission fields only.", "read", S.ClaimOnlyIn, S.PredictionOut, _predict),
    Tool("explain_prediction", "Top SHAP contributions (log-odds, pre-calibration) behind the XGBoost estimate.", "read", S.ClaimOnlyIn, S.ExplanationOut, _explain),
    Tool("search_policies", "Semantic search over the fictional policy knowledge base (payer and effective-date filters).", "read", S.SearchPoliciesIn, S.SearchPoliciesOut, _search_policies),
    Tool("investigate_claim_policy", "Read-only claim policy investigation: deterministic checks, retrieved policy evidence, drafted steps.", "read", S.ClaimOnlyIn, S.InvestigateOut, _investigate),
    Tool("save_prediction", "Persist both model predictions for a stored claim to prediction history (server recomputes).", "write", S.SavePredictionIn, S.SavePredictionOut, _save_prediction),
    Tool("create_review", "Create a PENDING human review for a saved original-claim prediction. Never approves anything.", "write", S.CreateReviewIn, S.ReviewOut, _create_review),
    Tool("get_review_status", "Current status, assignee and latest comment of a review (by review id or claim id).", "read", S.ReviewStatusIn, S.ReviewOut, _review_status),
]}


@contextmanager
def writes_allowed(ctx: ToolContext):
    ctx.writes_enabled = True
    try:
        yield
    finally:
        ctx.writes_enabled = False


def call_tool(ctx: ToolContext, name: str, args: dict) -> dict:
    """Validate input -> run -> validate output; record latency and outcome. Raises ToolError on any failure."""
    tool = TOOLS.get(name)
    rec = {"tool": name, "access": tool.access if tool else "unknown", "status": "error", "latency_ms": 0, "error": None, "input": args, "mode": "direct"}
    t0 = time.perf_counter()
    try:
        if tool is None:
            raise ToolError("unknown_tool", f"No such tool: {name}")
        if len(ctx.calls) >= ctx.max_calls:
            raise ToolError("tool_budget_exceeded", f"Tool-call budget of {ctx.max_calls} exhausted.")
        if ctx.time_left() <= 0:
            raise ToolError("time_budget_exceeded", "Workflow time budget exhausted.")
        if tool.access == "write" and not ctx.writes_enabled:
            raise ToolError("write_not_permitted", f"{name} is a write tool and writes are not enabled at this step.")
        try:
            parsed = tool.input_model.model_validate(args)
        except ValidationError as e:
            raise ToolError("invalid_input", "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()))
        try:
            raw = tool.fn(ctx, parsed)
        except ApiError as e:
            ctx.db.rollback()
            raise ToolError(e.code, e.message)
        try:
            out = tool.output_model.model_validate(raw).model_dump()
        except ValidationError as e:
            raise ToolError("invalid_output", f"Tool output failed validation: {e.errors()[0]['loc']}")
        rec["status"] = "ok"
        rec["output"] = json.dumps(out, default=str)[:500]
        return out
    except ToolError as e:
        rec["error"] = {"code": e.code, "message": e.message}
        raise
    finally:
        rec["latency_ms"] = round((time.perf_counter() - t0) * 1000)
        ctx.calls.append(rec)
