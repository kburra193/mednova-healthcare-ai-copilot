"""Run the RAG evaluation against the local index + Ollama.  Usage (from backend/): python -m scripts.evaluate_rag"""
import json
import sys
from pathlib import Path

from app.config import get_settings
from app.rag.evaluation import run
from app.rag.ollama import get_client


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated question IDs to re-run, e.g. Q14,Q15")
    ap.add_argument("--out", default="results.json", help="file name inside knowledge/eval/")
    a = ap.parse_args()
    s = get_settings()
    out = Path(s.eval_dir) / a.out
    r = run(get_client(), s.chroma_dir, str(Path(s.eval_dir) / "questions.json"), s.top_k, s.min_similarity, str(out), a.only.split(",") if a.only else None)
    print(json.dumps(r["summary"], indent=2))
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
