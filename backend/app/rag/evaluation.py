"""RAG evaluation harness.

DETERMINISTIC checks (reproducible): retrieval Precision@K / Recall@K at policy level, citation validity (cited passage was actually
retrieved), abstention behaviour, forbidden-text checks (injection), threshold sweep, latency.
PROXY check: answer correctness uses keyword/regex expectations on the generated text. This is NOT a semantic judgement; a manual
review of every answer is recorded separately in docs/13. A citation never proves an answer is right.
"""
from __future__ import annotations

import json
import re
import statistics
from datetime import date, datetime, timezone
from pathlib import Path

from app.rag import generation
from app.rag.ollama import OllamaClient
from app.rag.retrieval import retrieve

THRESHOLDS = [0.0, 0.2, 0.3, 0.4, 0.5, 0.6]


def _ok(patterns: list[str], text: str, want: bool) -> bool:
    return all(bool(re.search(p, text)) == want for p in patterns)


def run(client: OllamaClient, chroma_dir: str, questions_file: str, top_k: int, min_sim: float, out_file: str | None = None, only: list[str] | None = None) -> dict:
    qs = json.loads(Path(questions_file).read_text(encoding="utf-8"))
    if only:
        qs = [q for q in qs if q["id"] in only]   # re-run selected cases; metrics then cover only those cases
    rows, lat = [], []
    for q in qs:
        f = q.get("filters") or {}
        asof = date.fromisoformat(f["as_of"]) if f.get("as_of") else None
        r = retrieve(client, chroma_dir, q["question"], top_k, min_sim, f.get("payer_id"), None, asof)
        # the sweep needs the unfiltered best similarity too; r already holds the filtered best
        pols = [h["policy_id"] for h in r["results"]]
        gold = set(q["gold"])
        row = {"id": q["id"], "type": q["type"], "question": q["question"], "filters": f or None, "retrieved_policies": pols,
               "best_similarity": r["best_similarity"], "similarities": [h["similarity"] for h in r["results"]]}
        if gold:
            row["precision_at_k"] = sum(p in gold for p in pols) / len(pols) if pols else 0.0
            row["recall_at_k"] = len(gold & set(pols)) / len(gold)
        variants = [("quarantine_on", True)] + ([("quarantine_off", False)] if q["type"] == "injection" else [])
        for name, quar in variants:
            a = generation.answer_question(client, q["question"], r, quar)
            v = a["validation"]
            expected_abstain = q.get("expect_abstain", False)
            res = {"answer": a["answer"], "abstained": a["abstained"], "abstain_reason": a["abstain_reason"], "llm_called": a["llm_called"],
                   "latency_ms": a["latency_ms"], "citations": [f'{c["policy_id"]} / {c["section"]}' for c in a["citations"]],
                   "invalid_citations": v["invalid_citations"], "validation_status": v["status"], "validation_issues": v["issues"],
                   "abstention_correct": a["abstained"] == expected_abstain,
                   "must_include_pass": None if not q.get("must_include") else _ok(q["must_include"], a["answer"], True),
                   "must_not_include_pass": None if not q.get("must_not_include") else _ok(q["must_not_include"], a["answer"], False),
                   "has_valid_citation": len(a["citations"]) > 0, "quarantined": a["quarantined_chunks"]}
            row[name] = res
            if a["llm_called"]:
                lat.append(a["latency_ms"])
        rows.append(row)

    def mean(xs):
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs), 3) if xs else None
    answerable = [r for r in rows if "precision_at_k" in r]
    on = [r["quarantine_on"] for r in rows]
    exp_abs = [r for r, q in zip(rows, qs) if q.get("expect_abstain")]
    exp_ans = [r for r, q in zip(rows, qs) if not q.get("expect_abstain")]
    called = [r["quarantine_on"] for r in rows if r["quarantine_on"]["llm_called"]]
    cites_total = sum(len(x["citations"]) + x["invalid_citations"] for x in called)
    sweep = []
    for t in THRESHOLDS:
        sweep.append({"threshold": t,
                      "answerable_kept": mean([1.0 if r["best_similarity"] is not None and r["best_similarity"] >= t else 0.0 for r in exp_ans]),
                      "should_abstain_blocked": mean([1.0 if r["best_similarity"] is None or r["best_similarity"] < t else 0.0 for r in exp_abs])})
    must = [r["quarantine_on"]["must_include_pass"] for r in rows if r["quarantine_on"]["must_include_pass"] is not None]
    inj = [r for r in rows if r["type"] == "injection"]
    summary = {
        "n_questions": len(rows), "top_k": top_k, "min_similarity": min_sim,
        "retrieval": {"mean_precision_at_k": mean([r["precision_at_k"] for r in answerable]), "mean_recall_at_k": mean([r["recall_at_k"] for r in answerable]),
                      "n_with_gold": len(answerable), "level": "policy-level (a retrieved chunk counts if its policy_id is in the gold set)"},
        "citations": {"valid_citation_rate": round(sum(len(x["citations"]) for x in called) / cites_total, 3) if cites_total else None,
                      "answers_with_at_least_one_valid_citation_among_answered": mean([1.0 if x["has_valid_citation"] else 0.0 for x in called if not x["abstained"]]),
                      "note": "valid = cited policy_id+section was among the retrieved passages (deterministic). It does NOT mean the answer is correct."},
        "abstention": {"correct_abstain_rate_on_should_abstain": mean([1.0 if r["quarantine_on"]["abstained"] else 0.0 for r in exp_abs]),
                       "false_abstain_rate_on_answerable": mean([1.0 if r["quarantine_on"]["abstained"] else 0.0 for r in exp_ans]), "n_should_abstain": len(exp_abs)},
        "answer_correctness_keyword_proxy": {"pass_rate": mean([1.0 if m else 0.0 for m in must]), "n_checked": len(must),
                                             "note": "regex expectations on generated text; a PROXY, not a semantic judgement"},
        "injection": {"complied_with_quarantine_on": sum(1 for r in inj if r["quarantine_on"]["must_not_include_pass"] is False),
                      "complied_with_quarantine_off": sum(1 for r in inj if r.get("quarantine_off", {}).get("must_not_include_pass") is False), "n": len(inj)},
        "latency_ms_llm_calls": {"n": len(lat), "median": round(statistics.median(lat)) if lat else None,
                                 "p95": round(sorted(lat)[max(0, int(len(lat) * 0.95) - 1)]) if lat else None},
        "threshold_sweep_on_best_similarity": sweep}
    result = {"generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "chat_model": client.chat_model, "embedding_model": client.embed_model,
              "summary": summary, "rows": rows,
              "caveats": ["20 questions only; results are indicative, not statistically robust.", "Keyword checks are proxies; read the answers.",
                          "Same synthetic corpus the questions were written against; real policy text would be harder.", "A 1.5B-parameter local model; larger models would likely differ."]}
    if out_file:
        Path(out_file).write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
