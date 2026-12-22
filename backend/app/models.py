"""ORM models.

Leakage control: everything knowable at claim submission lives in `claims`
(plus reference tables). Everything learned afterwards lives in `claim_outcomes`.
Future ML training should read only from the `claim_features` view and join
labels from `claim_outcomes` explicitly.
"""
from datetime import date

from sqlalchemy import (
    BigInteger, CheckConstraint, Date, ForeignKey, Index, Integer, String, Boolean,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.constants import AuthorizationStatus, ClaimStatus


class Base(DeclarativeBase):
    pass


def _in(col: str, enum_cls) -> str:
    return f"{col} IN ({', '.join(repr(e.value) for e in enum_cls)})"


class Hospital(Base):
    __tablename__ = "hospitals"
    hospital_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    region: Mapped[str] = mapped_column(String(40), nullable=False)
    facility_type: Mapped[str] = mapped_column(String(40), nullable=False)


class Payer(Base):
    __tablename__ = "payers"
    payer_id: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    payer_type: Mapped[str] = mapped_column(String(30), nullable=False)
    timely_filing_days: Mapped[int] = mapped_column(Integer, nullable=False)


class Procedure(Base):
    __tablename__ = "procedures"
    procedure_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    description: Mapped[str] = mapped_column(String(120), nullable=False)
    service_category: Mapped[str] = mapped_column(String(40), nullable=False)
    requires_authorization: Mapped[bool] = mapped_column(Boolean, nullable=False)


class DenialReason(Base):
    __tablename__ = "denial_reasons"
    reason_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)


class Claim(Base):
    """Pre-submission facts only. No outcome columns belong here."""
    __tablename__ = "claims"
    claim_id: Mapped[str] = mapped_column(String(12), primary_key=True)
    hospital_id: Mapped[str] = mapped_column(ForeignKey("hospitals.hospital_id"), nullable=False)
    payer_id: Mapped[str] = mapped_column(ForeignKey("payers.payer_id"), nullable=False)
    procedure_code: Mapped[str] = mapped_column(ForeignKey("procedures.procedure_code"), nullable=False)
    patient_id: Mapped[str] = mapped_column(String(12), nullable=False)       # synthetic token
    patient_age_band: Mapped[str] = mapped_column(String(10), nullable=False)
    diagnosis_code: Mapped[str] = mapped_column(String(12), nullable=False)   # synthetic code
    place_of_service: Mapped[str] = mapped_column(String(20), nullable=False)
    billed_amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)  # USD cents
    date_of_service: Mapped[date] = mapped_column(Date, nullable=False)
    submission_date: Mapped[date] = mapped_column(Date, nullable=False)
    authorization_status: Mapped[str] = mapped_column(String(16), nullable=False)

    hospital: Mapped[Hospital] = relationship()
    payer: Mapped[Payer] = relationship()
    procedure: Mapped[Procedure] = relationship()
    outcome: Mapped["ClaimOutcome"] = relationship(back_populates="claim", uselist=False)

    __table_args__ = (
        CheckConstraint(_in("authorization_status", AuthorizationStatus), name="ck_claims_auth_status"),
        CheckConstraint("billed_amount_cents > 0", name="ck_claims_amount_positive"),
        CheckConstraint("submission_date >= date_of_service", name="ck_claims_dates"),
        Index("ix_claims_hospital", "hospital_id"),
        Index("ix_claims_payer", "payer_id"),
        Index("ix_claims_procedure", "procedure_code"),
        Index("ix_claims_submission_date", "submission_date"),
        Index("ix_claims_auth_status", "authorization_status"),
        Index("ix_claims_patient", "patient_id"),
        Index("ix_claims_amount", "billed_amount_cents"),
        Index("ix_claims_hospital_date", "hospital_id", "submission_date"),
    )


class ClaimOutcome(Base):
    """Information learned AFTER submission (labels / post-hoc fields). Never use as ML features."""
    __tablename__ = "claim_outcomes"
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id"), primary_key=True)
    claim_status: Mapped[str] = mapped_column(String(10), nullable=False)
    denial_reason_code: Mapped[str | None] = mapped_column(ForeignKey("denial_reasons.reason_code"))
    adjudication_date: Mapped[date | None] = mapped_column(Date)
    paid_amount_cents: Mapped[int | None] = mapped_column(BigInteger)

    claim: Mapped[Claim] = relationship(back_populates="outcome")

    __table_args__ = (
        CheckConstraint(_in("claim_status", ClaimStatus), name="ck_outcomes_status"),
        CheckConstraint(
            "(claim_status = 'DENIED') = (denial_reason_code IS NOT NULL)",
            name="ck_outcomes_reason_iff_denied",
        ),
        CheckConstraint(
            "(claim_status = 'PENDING') = (adjudication_date IS NULL)",
            name="ck_outcomes_adjudicated_iff_not_pending",
        ),
        Index("ix_outcomes_status", "claim_status"),
        Index("ix_outcomes_reason", "denial_reason_code"),
        Index("ix_outcomes_status_reason", "claim_status", "denial_reason_code"),
    )


# Pre-submission feature view: the only sanctioned source of ML features (no outcome columns).
CLAIM_FEATURES_VIEW_SQL = """
CREATE VIEW IF NOT EXISTS claim_features AS
SELECT c.claim_id, c.hospital_id, c.payer_id, c.procedure_code, p.service_category,
       p.requires_authorization, c.patient_age_band, c.diagnosis_code, c.place_of_service,
       c.billed_amount_cents, c.date_of_service, c.submission_date,
       CAST(julianday(c.submission_date) - julianday(c.date_of_service) AS INTEGER)
           AS submission_lag_days,
       c.authorization_status, py.timely_filing_days, py.payer_type
FROM claims c
JOIN procedures p ON p.procedure_code = c.procedure_code
JOIN payers py ON py.payer_id = c.payer_id
"""
