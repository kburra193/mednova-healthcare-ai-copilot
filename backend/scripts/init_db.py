"""Initialise (or rebuild) the synthetic MedNova SQLite database.

Usage (from backend/):  python -m scripts.init_db [--reset] [--claims 50000] [--seed 42]
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import inspect

from app.config import get_settings
from app.database import make_engine
from app.synthetic.generator import DEFAULT_N_CLAIMS, DEFAULT_SEED, drop_schema, generate


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reset", action="store_true", help="drop and recreate all tables")
    ap.add_argument("--claims", type=int, default=DEFAULT_N_CLAIMS)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()

    url = get_settings().database_url
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = make_engine(url)

    if inspect(engine).has_table("claims"):
        if not args.reset:
            print("Database already initialised. Use --reset to rebuild it.")
            return 1
        drop_schema(engine)

    s = generate(engine, n_claims=args.claims, seed=args.seed)
    print(f"Generated {s.n_claims:,} synthetic claims (seed={s.seed}): "
          f"{s.denied:,} denied ({s.denial_rate:.2%}), {s.pending:,} pending, {s.paid:,} paid.")
    print(f"Database: {url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
