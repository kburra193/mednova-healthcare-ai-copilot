import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas
from app.constants import SortDir, SortField
from app.models import Claim, ClaimOutcome, DenialReason, Hospital, Payer, Procedure
from app.services.common import usd, usd0
from app.services.filters import ClaimFilters

_SORT_COLUMNS = {
    SortField.claim_id: Claim.claim_id,
    SortField.submission_date: Claim.submission_date,
    SortField.billed_amount: Claim.billed_amount_cents,
    SortField.hospital: Hospital.name,
    SortField.payer: Payer.name,
    SortField.status: ClaimOutcome.claim_status,
}


def list_claims(db: Session, f: ClaimFilters, sort_by: SortField, sort_dir: SortDir,
                page: int, page_size: int) -> schemas.ClaimPage:
    base = (
        select(Claim).join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .join(Hospital, Hospital.hospital_id == Claim.hospital_id)
        .join(Payer, Payer.payer_id == Claim.payer_id)
    )
    conds = f.conditions()
    total = db.scalar(select(func.count()).select_from(base.where(*conds).subquery())) or 0

    col = _SORT_COLUMNS[sort_by]
    order = col.asc() if sort_dir == SortDir.asc else col.desc()
    stmt = (
        select(Claim.claim_id, Claim.hospital_id, Hospital.name, Claim.payer_id, Payer.name,
               Claim.procedure_code, Procedure.description, Claim.billed_amount_cents, Claim.submission_date,
               ClaimOutcome.claim_status, ClaimOutcome.denial_reason_code, DenialReason.description,
               Claim.authorization_status)
        .select_from(Claim)
        .join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .join(Hospital, Hospital.hospital_id == Claim.hospital_id)
        .join(Payer, Payer.payer_id == Claim.payer_id)
        .join(Procedure, Procedure.procedure_code == Claim.procedure_code)
        .outerjoin(DenialReason, DenialReason.reason_code == ClaimOutcome.denial_reason_code)
        .where(*conds)
        .order_by(order, Claim.claim_id.asc())  # claim_id tiebreak => stable pagination
        .limit(page_size).offset((page - 1) * page_size)
    )
    items = [
        schemas.ClaimListItem(
            claim_id=r[0], hospital_id=r[1], hospital_name=r[2], payer_id=r[3], payer_name=r[4],
            procedure_code=r[5], procedure_description=r[6], billed_amount_usd=usd0(r[7]),
            submission_date=r[8], claim_status=r[9], denial_reason_code=r[10], denial_reason=r[11],
            authorization_status=r[12])
        for r in db.execute(stmt).all()
    ]
    return schemas.ClaimPage(items=items, page=page, page_size=page_size, total_items=total,
                             total_pages=math.ceil(total / page_size) if total else 0)


def get_claim(db: Session, claim_id: str) -> schemas.ClaimDetail | None:
    stmt = (
        select(Claim, ClaimOutcome, Hospital, Payer, Procedure, DenialReason)
        .join(ClaimOutcome, ClaimOutcome.claim_id == Claim.claim_id)
        .join(Hospital, Hospital.hospital_id == Claim.hospital_id)
        .join(Payer, Payer.payer_id == Claim.payer_id)
        .join(Procedure, Procedure.procedure_code == Claim.procedure_code)
        .outerjoin(DenialReason, DenialReason.reason_code == ClaimOutcome.denial_reason_code)
        .where(Claim.claim_id == claim_id)
    )
    row = db.execute(stmt).first()
    if row is None:
        return None
    c, o, h, p, pr, dr = row
    return schemas.ClaimDetail(
        claim_id=c.claim_id,
        submission_features=schemas.SubmissionFeatures(
            hospital_id=h.hospital_id, hospital_name=h.name, payer_id=p.payer_id, payer_name=p.name,
            payer_type=p.payer_type, timely_filing_days=p.timely_filing_days,
            procedure_code=pr.procedure_code, procedure_description=pr.description,
            service_category=pr.service_category, requires_authorization=pr.requires_authorization,
            authorization_status=c.authorization_status, diagnosis_code=c.diagnosis_code,
            place_of_service=c.place_of_service, patient_id=c.patient_id, patient_age_band=c.patient_age_band,
            billed_amount_usd=usd0(c.billed_amount_cents), date_of_service=c.date_of_service,
            submission_date=c.submission_date, submission_lag_days=(c.submission_date - c.date_of_service).days),
        outcome=schemas.ClaimOutcomeOut(
            claim_status=o.claim_status, denial_reason_code=o.denial_reason_code,
            denial_reason=dr.description if dr else None, denial_category=dr.category if dr else None,
            adjudication_date=o.adjudication_date, paid_amount_usd=usd(o.paid_amount_cents)),
    )


def filter_options(db: Session) -> schemas.FilterOptions:
    from app.constants import AuthorizationStatus, ClaimStatus
    return schemas.FilterOptions(
        hospitals=[schemas.Option(value=i, label=n) for i, n in db.execute(
            select(Hospital.hospital_id, Hospital.name).order_by(Hospital.hospital_id))],
        payers=[schemas.Option(value=i, label=n) for i, n in db.execute(
            select(Payer.payer_id, Payer.name).order_by(Payer.payer_id))],
        statuses=[schemas.Option(value=s.value, label=s.value.title()) for s in ClaimStatus],
        denial_reasons=[schemas.Option(value=i, label=n) for i, n in db.execute(
            select(DenialReason.reason_code, DenialReason.description).order_by(DenialReason.reason_code))],
        authorization_statuses=[schemas.Option(value=s.value, label=s.value.replace("_", " ").title())
                                for s in AuthorizationStatus],
        date_min=db.scalar(select(func.min(Claim.submission_date))),
        date_max=db.scalar(select(func.max(Claim.submission_date))),
    )
