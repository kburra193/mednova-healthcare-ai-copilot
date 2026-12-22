"""Idempotent initialisation of the operational tables (predictions and reviews).

Safe to run any number of times against an existing database: it only creates what is missing and never
touches the `claims` or `claim_outcomes` data.
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

from app.models import Base
from app.models_ops import AUDIT_TRIGGERS, OPERATIONAL_TABLES, _agent_tables


def ensure_operational_schema(engine: Engine) -> bool:
    """Create missing operational tables and audit triggers. Returns False if the claims data is not initialised."""
    if not inspect(engine).has_table("claims"):
        return False        # never create an empty claims schema by accident; scripts.init_db owns that
    Base.metadata.create_all(engine, tables=OPERATIONAL_TABLES + _agent_tables(), checkfirst=True)
    with engine.begin() as conn:
        for ddl in AUDIT_TRIGGERS:
            conn.execute(text(ddl))
    return True
