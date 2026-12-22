"""Build (or refresh) the policy vector index.  Usage (from backend/):  python -m scripts.ingest_policies [--rebuild]"""
import argparse
import json
import sys

from app.config import get_settings
from app.errors import ApiError
from app.rag.ingest import ingest
from app.rag.ollama import get_client


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="drop the index and re-embed everything")
    a = ap.parse_args()
    s = get_settings()
    try:
        m = ingest(get_client(), s.policies_dir, s.chroma_dir, s.chunk_size, s.chunk_overlap, rebuild=a.rebuild)
    except ApiError as e:
        print(f"ERROR {e.code}: {e.message}")
        return 1
    print(json.dumps(m, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
