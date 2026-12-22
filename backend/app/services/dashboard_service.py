from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app import schemas
from app.constants import ClaimStatus, AuthorizationStatus
from app.models import Claim, ClaimOutcome, DenialReason, Hospital
from app.services.common import rate, usd0
from app.services.filters import ClaimFilters

DENIED = ClaimStatus.DENIED.value


def _is(status: ClaimStatus):
    return case((ClaimOutcome.claim_status == status.value, 1), else_=0)


def summary(db: Session, f: ClaimFilters) -> schemas.DashboardSummary:
    stmt = (
        select(
            func.count(),
            func.sum(_is(ClaimStatus.PAID)),
            func.sum(_is(ClaimStatus.DENIED)),
            func.sum(_is(ClaimStatus.PENDING)),
            func.coalesce(func.sum(Claim.billed_amount_cents), 0),
            func.coalesce(func.sum(case((ClaimOutcome.claim_status == DENIED, Claim.billed_amount_cents), else_=0)), 0),
            func.coalesce(func.sum(ClaimOutcome.paid_amount_cents), 0),
            func.sum(case(((ClaimOutcome.claim_status == DENIED)
                           & (Claim.authorization_status == AuthorizationStatus.NOT_OBTAINED.value), 1), else_=0)),
        )
        .select_from(Claim).join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .where(*f.conditions())
    )
    total, paid, denied, pending, billed, denied_billed, paid_amt, denied_noauth = db.execute(stmt).one()
    paid, denied, pending, denied_noauth = (paid or 0), (denied or 0), (pending or 0), (denied_noauth or 0)
    return schemas.DashboardSummary(
        total_claims=total, paid_claims=paid, denied_claims=denied, pending_claims=pending,
        denial_rate=rate(denied, total),
        adjudicated_denial_rate=rate(denied, paid + denied) if (paid + denied) else None,
        total_billed_usd=usd0(billed), denied_billed_usd=usd0(denied_billed), paid_amount_usd=usd0(paid_amt),
        average_billed_usd=usd0(billed // total) if total else 0.0,
        denied_missing_authorization=denied_noauth,
    )


def by_hospital(db: Session, f: ClaimFilters) -> list[schemas.HospitalDenial]:
    stmt = (
        select(Hospital.hospital_id, Hospital.name, func.count(), func.sum(_is(ClaimStatus.DENIED)),
               func.coalesce(func.sum(case((ClaimOutcome.claim_status == DENIED, Claim.billed_amount_cents), else_=0)), 0))
        .select_from(Claim).join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .join(Hospital, Hospital.hospital_id == Claim.hospital_id)
        .where(*f.conditions()).group_by(Hospital.hospital_id, Hospital.name).order_by(Hospital.hospital_id)
    )
    return [schemas.HospitalDenial(hospital_id=h, hospital_name=n, total_claims=t, denied_claims=d or 0,
                                   denial_rate=rate(d or 0, t), denied_billed_usd=usd0(amt))
            for h, n, t, d, amt in db.execute(stmt).all()]


def by_reason(db: Session, f: ClaimFilters) -> list[schemas.ReasonDenial]:
    stmt = (
        select(DenialReason.reason_code, DenialReason.description, DenialReason.category, func.count(),
               func.coalesce(func.sum(Claim.billed_amount_cents), 0))
        .select_from(Claim).join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .join(DenialReason, DenialReason.reason_code == ClaimOutcome.denial_reason_code)
        .where(ClaimOutcome.claim_status == DENIED, *f.conditions())
        .group_by(DenialReason.reason_code, DenialReason.description, DenialReason.category)
        .order_by(func.count().desc(), DenialReason.reason_code)
    )
    rows = db.execute(stmt).all()
    total = sum(r[3] for r in rows)
    return [schemas.ReasonDenial(reason_code=c, description=d, category=cat, denied_claims=n,
                                 share_of_denials=rate(n, total), denied_billed_usd=usd0(amt))
            for c, d, cat, n, amt in rows]


def by_month(db: Session, f: ClaimFilters) -> list[schemas.MonthlyDenial]:
    month = func.strftime("%Y-%m", Claim.submission_date)
    stmt = (
        select(month, func.count(), func.sum(_is(ClaimStatus.DENIED)))
        .select_from(Claim).join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .where(*f.conditions()).group_by(month).order_by(month)
    )
    return [schemas.MonthlyDenial(month=m, total_claims=t, denied_claims=d or 0, denial_rate=rate(d or 0, t))
            for m, t, d in db.execute(stmt).all()]
