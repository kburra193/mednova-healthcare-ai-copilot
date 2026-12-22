"""Shared filter model used by dashboard and claims queries."""
from dataclasses import dataclass
from datetime import date

from sqlalchemy import or_

from app.models import Claim, ClaimOutcome


@dataclass
class ClaimFilters:
    search: str | None = None
    hospital_id: str | None = None
    payer_id: str | None = None
    status: str | None = None
    denial_reason: str | None = None
    authorization_status: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    min_amount_cents: int | None = None
    max_amount_cents: int | None = None

    def conditions(self) -> list:
        c = []
        if self.search:
            term = self.search.strip()
            pattern = f"%{term.replace('%', '').replace('_', '')}%"
            c.append(or_(Claim.claim_id.like(pattern), Claim.patient_id.like(pattern),
                         Claim.procedure_code.like(pattern)))
        if self.hospital_id:
            c.append(Claim.hospital_id == self.hospital_id)
        if self.payer_id:
            c.append(Claim.payer_id == self.payer_id)
        if self.status:
            c.append(ClaimOutcome.claim_status == self.status)
        if self.denial_reason:
            c.append(ClaimOutcome.denial_reason_code == self.denial_reason)
        if self.authorization_status:
            c.append(Claim.authorization_status == self.authorization_status)
        if self.date_from:
            c.append(Claim.submission_date >= self.date_from)
        if self.date_to:
            c.append(Claim.submission_date <= self.date_to)
        if self.min_amount_cents is not None:
            c.append(Claim.billed_amount_cents >= self.min_amount_cents)
        if self.max_amount_cents is not None:
            c.append(Claim.billed_amount_cents <= self.max_amount_cents)
        return c
