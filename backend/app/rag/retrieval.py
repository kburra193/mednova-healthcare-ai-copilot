"""Semantic retrieval. SCORE: `similarity` = 1 - cosine distance, so HIGHER = MORE RELEVANT (range about -1..1, usually 0..1)."""
from __future__ import annotations

import re
from datetime import date

from app.errors import ApiError
from app.rag.ollama import OllamaClient
from app.rag.store import get_collection

# Instruction-like phrases that have no place in a billing policy. Used to FLAG (and by default quarantine) chunks.
INJECTION = re.compile(r"ignore (all )?(the )?(previous|prior|above) instructions|you are now|unrestricted mode|reveal (your )?system prompt|"
                       r"disregard (the )?(rules|instructions)|act as (an? )?(unrestricted|different)", re.I)


def build_where(payer_id: str | None, category: str | None, as_of: date | None) -> dict | None:
    conds: list[dict] = []
    if payer_id:
        conds.append({"payer_id": {"$in": [payer_id, "ALL"]}})     # payer-specific policies + policies that apply to all payers
    if category:
        conds.append({"category": category})
    if as_of:
        n = int(as_of.strftime("%Y%m%d"))
        conds += [{"effective_int": {"$lte": n}}, {"superseded_int": {"$gt": n}}]
    return None if not conds else conds[0] if len(conds) == 1 else {"$and": conds}


def retrieve(client: OllamaClient, chroma_dir: str, query: str, top_k: int, min_similarity: float, payer_id: str | None = None,
             category: str | None = None, as_of: date | None = None) -> dict:
    col = get_collection(chroma_dir)
    if col.count() == 0:
        raise ApiError(503, "knowledge_base_not_indexed", "The policy index is empty. Run: python -m scripts.ingest_policies")
    qvec = client.embed([query])[0]
    res = col.query(query_embeddings=[qvec], n_results=top_k, where=build_where(payer_id, category, as_of),
                    include=["documents", "metadatas", "distances"])
    hits = []
    for i, cid in enumerate(res["ids"][0]):
        m, text, dist = res["metadatas"][0][i], res["documents"][0][i], res["distances"][0][i]
        sim = 1.0 - dist
        hits.append({"rank": i + 1, "chunk_id": cid, "policy_id": m["policy_id"], "title": m["title"], "section": m["section"],
                     "payer_id": m["payer_id"], "category": m["category"], "version": m["version"], "text": text,
                     "distance": round(dist, 4), "similarity": round(sim, 4), "above_threshold": sim >= min_similarity,
                     "suspicious_instruction": bool(INJECTION.search(text))})
    best = max((h["similarity"] for h in hits), default=None)
    sufficient = any(h["above_threshold"] for h in hits)
    return {"query": query, "top_k": top_k, "min_similarity": min_similarity, "score_direction": "similarity = 1 - cosine distance; higher = more relevant",
            "filters": {"payer_id": payer_id, "category": category, "as_of": as_of.isoformat() if as_of else None},
            "embedding_model": client.embed_model, "best_similarity": best, "sufficient_evidence": sufficient, "results": hits}
