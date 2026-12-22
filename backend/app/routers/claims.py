from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app import schemas
from app.constants import CLAIM_ID_PATTERN, SortDir, SortField
from app.database import get_db
from app.errors import ApiError
from app.routers.deps import FiltersDep
from app.services import claims_service as svc

router = APIRouter(tags=["claims"])

_ERRORS = {404: {"model": schemas.ErrorResponse}, 422: {"model": schemas.ErrorResponse}}


@router.get("/claims", response_model=schemas.ClaimPage, responses={422: _ERRORS[422]},
            summary="Claims explorer: filter, sort, paginate")
def list_claims(
    filters: FiltersDep,
    sort_by: SortField = SortField.submission_date,
    sort_dir: SortDir = SortDir.desc,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    db: Session = Depends(get_db),
):
    return svc.list_claims(db, filters, sort_by, sort_dir, page, page_size)


@router.get("/claims/{claim_id}", response_model=schemas.ClaimDetail, responses=_ERRORS,
            summary="Individual claim details")
def get_claim(claim_id: Annotated[str, Path(pattern=CLAIM_ID_PATTERN, examples=["CLM-0000001"])],
              db: Session = Depends(get_db)):
    claim = svc.get_claim(db, claim_id)
    if claim is None:
        raise ApiError(404, "claim_not_found", f"Claim {claim_id} was not found.")
    return claim


@router.get("/reference/filters", response_model=schemas.FilterOptions,
            summary="Values for filter dropdowns (hospitals, payers, statuses, reasons)")
def filter_options(db: Session = Depends(get_db)):
    return svc.filter_options(db)
