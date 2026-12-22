"""Reproducible ingestion: policies -> chunks -> real embeddings (Ollama) -> persistent Chroma index.

Idempotent: a policy whose content + chunking parameters + embedding model are unchanged is skipped.
`rebuild=True` drops the collection first. Metrics are written next to the index.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from app.rag.chunking import chunk_policy
from app.rag.ollama import OllamaClient
from app.rag.policies import FAR_FUTURE, Policy, load_policies
from app.rag.store import get_collection

METRICS_FILE = "ingestion_metrics.json"
BATCH = 32


def _int(d) -> int:
    return int(d.strftime("%Y%m%d"))


def embed_text(policy: Policy, section: str, text: str) -> str:
    """What is embedded: the chunk with its provenance header, so 'Summit Care ... timely filing' matches its payer."""
    return f"{policy.title} | {section}\n{text}"


def ingest(client: OllamaClient, policies_dir: str, chroma_dir: str, chunk_size: int, overlap: int, rebuild: bool = False) -> dict:
    t0 = time.perf_counter()
    policies = load_policies(policies_dir)
    col = get_collection(chroma_dir, reset=rebuild)
    stats = {"documents_seen": len(policies), "documents_indexed": 0, "documents_skipped_unchanged": 0, "chunks_written": 0}
    for p in policies:
        sig = hashlib.sha256(f"{p.content_hash}|{chunk_size}|{overlap}|{client.embed_model}".encode()).hexdigest()
        existing = col.get(where={"policy_id": p.policy_id}, include=["metadatas"])
        if existing["ids"] and all(m.get("signature") == sig for m in existing["metadatas"]):
            stats["documents_skipped_unchanged"] += 1
            continue
        if existing["ids"]:
            col.delete(ids=existing["ids"])                     # changed document: replace, never duplicate
        chunks = chunk_policy(p, chunk_size, overlap)
        vectors: list[list[float]] = []
        for i in range(0, len(chunks), BATCH):
            vectors += client.embed([embed_text(p, c.section, c.text) for c in chunks[i:i + BATCH]])
        col.upsert(
            ids=[c.chunk_id for c in chunks], embeddings=vectors, documents=[c.text for c in chunks],
            metadatas=[{"policy_id": p.policy_id, "title": p.title, "payer_id": p.payer_id, "category": p.category, "version": p.version,
                        "effective_int": _int(p.effective_date), "superseded_int": _int(p.superseded_date or FAR_FUTURE),
                        "section": c.section, "chunk_index": c.index, "signature": sig, "adversarial_fixture": p.adversarial_fixture}
                       for c in chunks])
        stats["documents_indexed"] += 1
        stats["chunks_written"] += len(chunks)
    metrics = {**stats, "total_chunks_in_index": col.count(), "embedding_model": client.embed_model,
               "embedding_dimensions": len(vectors[0]) if stats["chunks_written"] else None,
               "chunk_size": chunk_size, "chunk_overlap": overlap, "rebuild": rebuild,
               "elapsed_seconds": round(time.perf_counter() - t0, 2),
               "finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    prior = read_metrics(chroma_dir)
    if prior and not stats["chunks_written"]:
        metrics["embedding_dimensions"] = prior.get("embedding_dimensions")
    Path(chroma_dir).mkdir(parents=True, exist_ok=True)
    (Path(chroma_dir) / METRICS_FILE).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def read_metrics(chroma_dir: str) -> dict | None:
    f = Path(chroma_dir) / METRICS_FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
