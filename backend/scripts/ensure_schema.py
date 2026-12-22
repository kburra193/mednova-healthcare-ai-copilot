"""Create the prediction/review tables on an existing database (idempotent; preserves all claims data).

Usage (from backend/):  python -m scripts.ensure_schema
"""
import sys

from sqlalchemy import inspect, text

from app.config import get_settings
from app.database import make_engine
from app.db_init import ensure_operational_schema


def main() -> int:
    engine = make_engine(get_settings().database_url)
    if not ensure_operational_schema(engine):
        print("Database not initialised. Run: python -m scripts.init_db --reset")
        return 1
    with engine.connect() as c:
        n = c.execute(text("SELECT COUNT(*) FROM claims")).scalar_one()
    print(f"Operational tables ready. Claims preserved: {n:,}. Tables: " +
          ", ".join(t for t in sorted(inspect(engine).get_table_names()) if t.startswith(("ml_", "claim_review"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
