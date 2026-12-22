"""Operational tables: saved predictions and human claim reviews.

These tables only REFERENCE claims. They never modify `claims` or `claim_outcomes`, and a review decision is a
human judgement about a MODEL RECOMMENDATION, not a confirmed claim denial label.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.constants import PredictionType, ReviewStatus
from app.models import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)   # stored as naive UTC


def _in(col: str, enum_cls) -> str:
    return f"{col} IN ({', '.join(repr(e.value) for e in enum_cls)})"


class MlPredictionRun(Base):
    """One scoring event: the validated input snapshot plus (in `results`) what each model said."""
    __tablename__ = "ml_prediction_runs"
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    claim_id: Mapped[str | None] = mapped_column(ForeignKey("claims.claim_id"))
    prediction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    hospital_id: Mapped[str] = mapped_column(String(8), nullable=False)    # denormalised from the snapshot for filtering
    payer_id: Mapped[str] = mapped_column(String(8), nullable=False)
    input_snapshot: Mapped[str] = mapped_column(Text, nullable=False)      # JSON of the validated inputs
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    results: Mapped[list["MlPredictionResult"]] = relationship(back_populates="run", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint(_in("prediction_type", PredictionType), name="ck_runs_type"),
        CheckConstraint("(prediction_type = 'ORIGINAL_CLAIM') <= (claim_id IS NOT NULL)", name="ck_runs_original_has_claim"),
        Index("ix_runs_claim", "claim_id"),
        Index("ix_runs_created", "created_at"),
        Index("ix_runs_type", "prediction_type"),
        Index("ix_runs_hospital", "hospital_id"),
        Index("ix_runs_payer", "payer_id"),
    )


class MlPredictionResult(Base):
    """One model's output within a run. Comparison mode stores two rows under the same run."""
    __tablename__ = "ml_prediction_results"
    result_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("ml_prediction_runs.run_id", ondelete="CASCADE"), nullable=False)
    model_name: Mapped[str] = mapped_column(String(30), nullable=False)
    model_version: Mapped[str] = mapped_column(String(60), nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(8), nullable=False)
    decision_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    raw_log_odds: Mapped[float | None] = mapped_column(Float)
    shap_json: Mapped[str | None] = mapped_column(Text)                    # XGBoost only

    run: Mapped[MlPredictionRun] = relationship(back_populates="results")

    __table_args__ = (
        UniqueConstraint("run_id", "model_name", name="uq_result_run_model"),
        CheckConstraint("model_name IN ('xgboost', 'logistic_regression')", name="ck_result_model"),
        CheckConstraint("risk_level IN ('LOW', 'MEDIUM', 'HIGH')", name="ck_result_risk"),
        CheckConstraint("probability >= 0 AND probability <= 1", name="ck_result_prob"),
        Index("ix_results_run", "run_id"),
        Index("ix_results_model_risk", "model_name", "risk_level"),
    )


class ClaimReview(Base):
    """A human decision-support record about ONE saved prediction. Not an insurer decision."""
    __tablename__ = "claim_reviews"
    review_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), nullable=False)
    prediction_run_id: Mapped[str] = mapped_column(ForeignKey("ml_prediction_runs.run_id"), nullable=False)
    review_status: Mapped[str] = mapped_column(String(14), nullable=False, default=ReviewStatus.PENDING.value)
    reviewer_id: Mapped[str | None] = mapped_column(String(32))            # last actor (synthetic identity)
    assigned_analyst_id: Mapped[str | None] = mapped_column(String(32))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    latest_comment: Mapped[str | None] = mapped_column(Text)
    proposed_action: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    record_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)   # optimistic concurrency token

    audit: Mapped[list["ClaimReviewAudit"]] = relationship(back_populates="review")

    __table_args__ = (
        CheckConstraint(_in("review_status", ReviewStatus), name="ck_reviews_status"),
        UniqueConstraint("prediction_run_id", name="uq_reviews_run"),      # one review per saved prediction
        Index("ix_reviews_claim", "claim_id"),
        Index("ix_reviews_status", "review_status"),
        Index("ix_reviews_assignee", "assigned_analyst_id"),
        Index("ix_reviews_updated", "updated_at"),
    )


class ClaimReviewAudit(Base):
    """Append-only event history (UPDATE and DELETE are blocked by database triggers)."""
    __tablename__ = "claim_review_audit"
    audit_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("claim_reviews.review_id"), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(32), nullable=False)
    action_type: Mapped[str] = mapped_column(String(20), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(14))
    new_status: Mapped[str | None] = mapped_column(String(14))
    previous_assignee: Mapped[str | None] = mapped_column(String(32))
    new_assignee: Mapped[str | None] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)
    review_version: Mapped[int] = mapped_column(Integer, nullable=False)   # record_version AFTER this event
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    review: Mapped[ClaimReview] = relationship(back_populates="audit")

    __table_args__ = (
        CheckConstraint("action_type IN ('CREATED', 'AUTO_ENQUEUED', 'STATUS_CHANGED', 'ASSIGNED', 'COMMENTED')", name="ck_audit_action"),
        Index("ix_audit_review", "review_id", "audit_id"),
        Index("ix_audit_created", "created_at"),
    )


AUDIT_TRIGGERS = [
    """CREATE TRIGGER IF NOT EXISTS trg_audit_no_update BEFORE UPDATE ON claim_review_audit
       BEGIN SELECT RAISE(ABORT, 'claim_review_audit is append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete BEFORE DELETE ON claim_review_audit
       BEGIN SELECT RAISE(ABORT, 'claim_review_audit is append-only'); END""",
]

OPERATIONAL_TABLES = [MlPredictionRun.__table__, MlPredictionResult.__table__, ClaimReview.__table__, ClaimReviewAudit.__table__]


def _agent_tables():  # imported lazily: models_agent imports this module
    from app.models_agent import AgentRun, AgentWorkItem
    return [AgentRun.__table__, AgentWorkItem.__table__]
