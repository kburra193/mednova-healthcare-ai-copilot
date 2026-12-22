"""Human review workflow. Decisions are recorded for audit only; nothing is sent to a payer or external system.

NOTE: reviewer identities are SYNTHETIC. Authentication and server-enforced RBAC are NOT implemented (planned).
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas_ops import AssignmentRequest, CommentRequest, CreateReviewRequest, EnqueueRequest, StatusChangeRequest
from app.services import reviews_service as svc

router = APIRouter(prefix="/reviews", tags=["claim reviews"])


@router.get("/reviewers", summary="Synthetic reviewer identities (NOT real authentication)")
def reviewers():
    return {"reviewers": svc.SYNTHETIC_REVIEWERS, "note": "Simulated identities. No authentication or RBAC is enforced."}


@router.get("/summary", summary="Review KPIs and chart data")
def summary(db: Session = Depends(get_db)):
    return svc.kpis(db)


@router.post("", summary="Submit a saved prediction for human review (idempotent per prediction)")
def create(req: CreateReviewRequest, db: Session = Depends(get_db)):
    data, created = svc.create_review(db, req.prediction_run_id, req.actor_id, req.comment)
    return JSONResponse(data | {"created": created}, status_code=201 if created else 200)


@router.post("/enqueue-high-risk", summary="Queue saved HIGH-risk predictions by a documented deterministic rule")
def enqueue(req: EnqueueRequest, db: Session = Depends(get_db)):
    return svc.enqueue_high_risk(db, req.actor_id, req.limit)


@router.get("", summary="Review queue (filter + paginate)")
def queue(hospital_id: Annotated[str | None, Query(pattern=r"^H\d{2}$")] = None,
          payer_id: Annotated[str | None, Query(pattern=r"^P\d{2}$")] = None,
          risk_level: Annotated[str | None, Query(pattern="^(LOW|MEDIUM|HIGH)$")] = None,
          status: Annotated[str | None, Query(pattern="^(PENDING|APPROVED|REJECTED|NEEDS_REVIEW)$")] = None,
          assignee: Annotated[str | None, Query(pattern=r"^([a-z]+_\d{2}|unassigned)$")] = None,
          claim_id: Annotated[str | None, Query(max_length=20)] = None,
          page: Annotated[int, Query(ge=1, le=100_000)] = 1, page_size: Annotated[int, Query(ge=1, le=100)] = 25,
          db: Session = Depends(get_db)):
    return svc.list_reviews(db, dict(hospital_id=hospital_id, payer_id=payer_id, risk_level=risk_level, status=status,
                                     assignee=assignee, claim_id=claim_id), page, page_size)


@router.get("/{review_id}", summary="Review details with prediction, explanation and previous decisions")
def one(review_id: int, db: Session = Depends(get_db)):
    return svc.get_review(db, review_id)


@router.get("/{review_id}/audit", summary="Append-only audit history")
def audit(review_id: int, db: Session = Depends(get_db)):
    return {"review_id": review_id, "events": svc.audit_history(db, review_id)}


@router.post("/{review_id}/status", summary="Approve / reject / mark needs-review. Reason required; optimistic concurrency")
def status(review_id: int, req: StatusChangeRequest, db: Session = Depends(get_db)):
    return svc.change_status(db, review_id, req.expected_version, req.actor_id, req.new_status, req.reason)


@router.post("/{review_id}/assignment", summary="Assign to a synthetic analyst (or unassign)")
def assignment(review_id: int, req: AssignmentRequest, db: Session = Depends(get_db)):
    return svc.assign(db, review_id, req.expected_version, req.actor_id, req.assignee_id, req.comment)


@router.post("/{review_id}/comments", summary="Add a comment")
def comment(review_id: int, req: CommentRequest, db: Session = Depends(get_db)):
    return svc.add_comment(db, review_id, req.expected_version, req.actor_id, req.comment)
