from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.routers.deps import FiltersDep
from app.services import dashboard_service as svc

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=schemas.DashboardSummary, summary="Dashboard KPI summary")
def summary(filters: FiltersDep, db: Session = Depends(get_db)):
    return svc.summary(db, filters)


@router.get("/denials-by-hospital", response_model=list[schemas.HospitalDenial],
            summary="Denial breakdown by hospital")
def denials_by_hospital(filters: FiltersDep, db: Session = Depends(get_db)):
    return svc.by_hospital(db, filters)


@router.get("/denials-by-reason", response_model=list[schemas.ReasonDenial],
            summary="Denial breakdown by reason")
def denials_by_reason(filters: FiltersDep, db: Session = Depends(get_db)):
    return svc.by_reason(db, filters)


@router.get("/denials-by-month", response_model=list[schemas.MonthlyDenial],
            summary="Monthly denial trend (by submission month)")
def denials_by_month(filters: FiltersDep, db: Session = Depends(get_db)):
    return svc.by_month(db, filters)
