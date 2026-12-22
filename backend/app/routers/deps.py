"""Shared query-parameter dependencies."""
from datetime import date
from typing import Annotated

from fastapi import Depends, Query

from app.constants import AuthorizationStatus, ClaimStatus
from app.errors import ApiError
from app.services.filters import ClaimFilters


def claim_filters(
    search: Annotated[str | None, Query(max_length=50, description="Matches claim ID, patient ID or procedure code")] = None,
    hospital_id: Annotated[str | None, Query(pattern=r"^H\d{2}$")] = None,
    payer_id: Annotated[str | None, Query(pattern=r"^P\d{2}$")] = None,
    status: ClaimStatus | None = None,
    denial_reason: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,32}$")] = None,
    authorization_status: AuthorizationStatus | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    min_amount: Annotated[float | None, Query(ge=0, description="USD")] = None,
    max_amount: Annotated[float | None, Query(ge=0, description="USD")] = None,
) -> ClaimFilters:
    if date_from and date_to and date_from > date_to:
        raise ApiError(422, "validation_error", "date_from must not be after date_to.")
    if min_amount is not None and max_amount is not None and min_amount > max_amount:
        raise ApiError(422, "validation_error", "min_amount must not exceed max_amount.")
    return ClaimFilters(
        search=search, hospital_id=hospital_id, payer_id=payer_id,
        status=status.value if status else None, denial_reason=denial_reason,
        authorization_status=authorization_status.value if authorization_status else None,
        date_from=date_from, date_to=date_to,
        min_amount_cents=round(min_amount * 100) if min_amount is not None else None,
        max_amount_cents=round(max_amount * 100) if max_amount is not None else None,
    )


FiltersDep = Annotated[ClaimFilters, Depends(claim_filters)]
