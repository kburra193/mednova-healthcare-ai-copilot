"""Phase 3 endpoints: policy knowledge base, semantic search, grounded Q&A, read-only claim investigation.

Everything here is read-only with respect to claims, predictions and reviews. Synthetic, fictional documents only.
"""
import json
from datetime import date
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Path as PathParam, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import ApiError
from app.ml.service import get_model_service
from app.rag import generation, investigate as inv
from app.rag.ingest import read_metrics
from app.rag.ollama import OllamaClient, get_client
from app.rag.policies import load_policies
from app.rag.retrieval import retrieve
from app.rag.store import get_collection

router = APIRouter(prefix="/rag", tags=["rag (policy knowledge base)"])

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
PayerId = Annotated[str | None, StringConstraints(pattern=r"^P\d{2}$")]


class _Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchRequest(_Req):
    query: Text
    top_k: int = Field(4, ge=1, le=10)
    payer_id: PayerId = None
    category: Annotated[str | None, StringConstraints(max_length=40)] = None
    as_of: date | None = None
    min_similarity: float | None = Field(None, ge=-1, le=1, description="Cosine similarity cut-off; default from settings")


class AskRequest(SearchRequest):
    compare_direct: bool = Field(False, description="Also ask the same model with NO retrieval (shown as potentially unsupported)")
    quarantine_suspicious: bool = True


class InvestigateRequest(_Req):
    claim_id: Annotated[str, StringConstraints(pattern=r"^CLM-\d{4,12}$")]
    include_prediction: bool = False


def _client(s: Settings = Depends(get_settings)) -> OllamaClient:
    return get_client()


@router.get("/health", summary="Ollama availability, model presence and index status")
def health(s: Settings = Depends(get_settings), client: OllamaClient = Depends(_client)):
    out = {"ollama": {"url": s.ollama_url, "reachable": False, "version": None}, "chat_model": {"name": s.chat_model, "available": False},
           "embedding_model": {"name": s.embed_model, "available": False}, "index": {"indexed": False, "chunks": 0}, "ready": False}
    try:
        out["ollama"].update(reachable=True, version=client.version())
        names = client.models()
        out["chat_model"]["available"] = any(n == s.chat_model or n.split(":")[0] == s.chat_model for n in names)
        out["embedding_model"]["available"] = any(n.split(":")[0] == s.embed_model.split(":")[0] for n in names)
    except ApiError as e:
        out["ollama"]["error"] = e.message
    try:
        n = get_collection(s.chroma_dir).count()
    except Exception:  # noqa: BLE001
        n = 0
    out["index"] = {"indexed": n > 0, "chunks": n, "metrics": read_metrics(s.chroma_dir),
                    "documents_on_disk": len(list(Path(s.policies_dir).glob("*.md")))}
    out["thresholds"] = {"min_similarity": s.min_similarity, "top_k": s.top_k, "chunk_size": s.chunk_size, "chunk_overlap": s.chunk_overlap,
                         "score_direction": "similarity = 1 - cosine distance; higher = more relevant"}
    out["ready"] = out["ollama"]["reachable"] and out["chat_model"]["available"] and out["embedding_model"]["available"] and out["index"]["indexed"]
    return out


@router.get("/policies", summary="List policy documents (metadata only)")
def policies(payer_id: PayerId = None, category: Annotated[str | None, Query(max_length=40)] = None, q: Annotated[str | None, Query(max_length=60)] = None,
             as_of: date | None = None, s: Settings = Depends(get_settings)):
    items = []
    for p in load_policies(s.policies_dir):
        if payer_id and p.payer_id not in (payer_id, "ALL"):
            continue
        if category and p.category != category:
            continue
        if q and q.lower() not in (p.policy_id + " " + p.title).lower():
            continue
        if as_of and not p.applies_on(as_of):
            continue
        items.append(p.meta())
    cats = sorted({p.category for p in load_policies(s.policies_dir)})
    return {"items": items, "total": len(items), "categories": cats}


@router.get("/policies/{policy_id}", summary="One policy document: metadata, sections and full text")
def policy(policy_id: Annotated[str, PathParam(pattern=r"^POL-[A-Z0-9-]+$")], s: Settings = Depends(get_settings)):
    for p in load_policies(s.policies_dir):
        if p.policy_id == policy_id:
            return p.meta() | {"preamble": p.preamble, "sections_text": [{"heading": x.heading, "text": x.text} for x in p.sections]}
    raise ApiError(404, "policy_not_found", f"Policy {policy_id} does not exist.")


@router.post("/search", summary="Semantic search over policy chunks (score: higher similarity = more relevant)")
def search(req: SearchRequest, s: Settings = Depends(get_settings), client: OllamaClient = Depends(_client)):
    return retrieve(client, s.chroma_dir, req.query, req.top_k, req.min_similarity if req.min_similarity is not None else s.min_similarity,
                    req.payer_id, req.category, req.as_of)


@router.post("/ask", summary="Grounded answer with validated citations (local LLM via Ollama)")
def ask(req: AskRequest, s: Settings = Depends(get_settings), client: OllamaClient = Depends(_client)):
    r = retrieve(client, s.chroma_dir, req.query, req.top_k, req.min_similarity if req.min_similarity is not None else s.min_similarity,
                 req.payer_id, req.category, req.as_of)
    out = generation.answer_question(client, req.query, r, req.quarantine_suspicious)
    out["retrieval"] = r
    if req.compare_direct:
        out["direct_answer"] = generation.direct_answer(client, req.query)
    return out


@router.post("/investigate", summary="Read-only claim policy investigation (facts + optional ML estimate + cited policy evidence)")
def investigate(req: InvestigateRequest, db: Session = Depends(get_db), s: Settings = Depends(get_settings), client: OllamaClient = Depends(_client)):
    pred, note = None, None
    if req.include_prediction:
        f = inv.load_facts(db, req.claim_id)
        try:
            svc = get_model_service()
            row = db.execute(__import__("sqlalchemy").text(
                "SELECT hospital_id, payer_id, procedure_code, billed_amount_cents, authorization_status, submission_lag_days, patient_age_band, place_of_service "
                "FROM claim_features WHERE claim_id=:c"), {"c": req.claim_id}).mappings().one()
            cmp = svc.compare({**{k: row[k] for k in row.keys() if k != "billed_amount_cents"}, "billed_amount_usd": row["billed_amount_cents"] / 100})
            lr, xg = cmp["results"]
            pred = {"xgboost": {k: xg[k] for k in ("probability", "risk_level", "decision_threshold")},
                    "logistic_regression": {k: lr[k] for k in ("probability", "risk_level", "decision_threshold")}, "model_version": xg["model_version"]}
        except ApiError as e:
            note = f"Prediction unavailable: {e.message}"
        _ = f
    return inv.investigate(db, client, s.chroma_dir, s.top_k, s.min_similarity, req.claim_id, pred, note)


@router.get("/evaluation", summary="Latest saved RAG evaluation results (produced by scripts.evaluate_rag)")
def evaluation(s: Settings = Depends(get_settings)):
    f = Path(s.eval_dir) / "results.json"
    if not f.is_file():
        raise ApiError(404, "evaluation_not_run", "No evaluation results yet. Run: python -m scripts.evaluate_rag")
    return json.loads(f.read_text(encoding="utf-8"))
