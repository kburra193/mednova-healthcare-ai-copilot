"""Agent workflow bookkeeping: run index and internal work items. LangGraph checkpoints live in a separate SQLite file."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models_ops import utcnow


class AgentRun(Base):
    __tablename__ = "agent_runs"
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str | None] = mapped_column(String(30))
    claim_id: Mapped[str | None] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    review_id: Mapped[int | None] = mapped_column(ForeignKey("claim_reviews.review_id"))
    actor_id: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    __table_args__ = (Index("ix_agent_runs_status", "status"), Index("ix_agent_runs_created", "created_at"))


class AgentWorkItem(Base):
    """The only 'approved internal workflow action': an internal to-do. Nothing external is ever contacted."""
    __tablename__ = "agent_work_items"
    item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("agent_runs.run_id"), nullable=False)
    review_id: Mapped[int] = mapped_column(ForeignKey("claim_reviews.review_id"), nullable=False)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), nullable=False)
    action_text: Mapped[str] = mapped_column(String(300), nullable=False)
    steps_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    __table_args__ = (UniqueConstraint("run_id", name="uq_work_item_run"),)
