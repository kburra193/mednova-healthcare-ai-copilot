"""Human review workflow on top of saved predictions.

SAFETY: a review records a human judgement about a MODEL RECOMMENDATION. It does not change claims, does not
contact a payer, does not submit or approve anything, and is not a confirmed denial label.

SIMULATED IDENTITIES: reviewers below are synthetic. There is no authentication and no server-enforced RBAC
(planned for a later phase); `actor_id` is validated against this list only to prevent typos.
"""
from __future__ import annotations

import math
from datetime import timedelta

from sqlalchemy import and_, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.constants import REVIEW_TRANSITIONS, PredictionType, ReviewStatus
from app.errors import ApiError
from app.models import Claim, Hospital, Payer
from app.models_ops import ClaimReview, ClaimReviewAudit, MlPredictionResult, MlPredictionRun, utcnow

import json

SYNTHETIC_REVIEWERS = [{"id": f"analyst_{i:02d}", "name": f"Synthetic Analyst {i:02d}", "role": "analyst"} for i in range(1, 7)] + [
    {"id": "supervisor_01", "name": "Synthetic Supervisor 01", "role": "supervisor"}]
REVIEWER_IDS = {r["id"] for r in SYNTHETIC_REVIEWERS}
OPEN_STATUSES = (ReviewStatus.PENDING.value, ReviewStatus.NEEDS_REVIEW.value)
AUTO_RULE = ("Deterministic rule: a saved ORIGINAL_CLAIM prediction whose XGBoost risk class is HIGH, with no existing review, "
             "and no open (PENDING or NEEDS_REVIEW) review for the same claim, is queued as PENDING. Nothing is ever auto-approved.")
XG, LR = "xgboost", "logistic_regression"


def _iso(dt):
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


def _actor(actor_id: str | None, field: str = "actor_id"):
    if actor_id not in REVIEWER_IDS:
        raise ApiError(422, "unknown_reviewer", f"{field} '{actor_id}' is not a known synthetic reviewer.",
                       [{"field": field, "message": "Choose one of: " + ", ".join(sorted(REVIEWER_IDS))}])


def proposed_action_from(snapshot: dict, filing_limit: int | None, needs_auth: bool, xgb_risk: str) -> str:
    """Deterministic, explainable rule (not an LLM). Shared by review creation and the agent workflow."""
    if needs_auth and snapshot["authorization_status"] == "NOT_OBTAINED":
        return "Obtain prior authorization before submission"
    if filing_limit and snapshot["submission_lag_days"] > filing_limit:
        return "Escalate: submission already exceeds the payer filing limit"
    if filing_limit and snapshot["submission_lag_days"] / filing_limit >= 0.8:
        return "Submit promptly: approaching the payer filing limit"
    if xgb_risk == "HIGH":
        return "Review coding and documentation before submission"
    return "Routine submission; no preventive action proposed"


def proposed_action(db: Session, run: MlPredictionRun, xgb_risk: str) -> str:
    s = json.loads(run.input_snapshot)
    lim = db.execute(text("SELECT timely_filing_days, requires_authorization FROM claim_features WHERE claim_id=:c"),
                     {"c": run.claim_id}).first()
    limit, needs_auth = (lim[0], bool(lim[1])) if lim else (None, False)
    return proposed_action_from(s, limit, needs_auth, xgb_risk)


def _audit(db: Session, review: ClaimReview, actor: str, action: str, *, prev_status=None, new_status=None,
           prev_assignee=None, new_assignee=None, comment=None):
    db.add(ClaimReviewAudit(review_id=review.review_id, actor_id=actor, action_type=action, previous_status=prev_status,
                            new_status=new_status, previous_assignee=prev_assignee, new_assignee=new_assignee,
                            comment=comment, review_version=review.record_version, created_at=utcnow()))


def _create(db: Session, run: MlPredictionRun, xgb_risk: str, actor: str, action: str, comment: str | None,
            action_text: str | None = None) -> ClaimReview:
    r = ClaimReview(claim_id=run.claim_id, prediction_run_id=run.run_id, review_status=ReviewStatus.PENDING.value,
                    reviewer_id=actor, proposed_action=action_text or proposed_action(db, run, xgb_risk), latest_comment=comment,
                    created_at=utcnow(), updated_at=utcnow(), record_version=1)
    db.add(r)
    db.flush()
    _audit(db, r, actor, action, new_status=r.review_status, comment=comment or "Review created")
    return r


def _open_review_for_claim(db: Session, claim_id: str) -> ClaimReview | None:
    return db.scalar(select(ClaimReview).where(ClaimReview.claim_id == claim_id, ClaimReview.review_status.in_(OPEN_STATUSES)))


def _xgb_risk(db: Session, run_id: str) -> str:
    return db.scalar(select(MlPredictionResult.risk_level).where(MlPredictionResult.run_id == run_id, MlPredictionResult.model_name == XG))


def create_review(db: Session, run_id: str, actor_id: str, comment: str | None, action_text: str | None = None) -> tuple[dict, bool]:
    """`action_text`: a validated proposed action from the agent workflow. It is stored on the review and in the CREATED audit
    event, so the human reviews exactly that text. Without it, the pre-submission rule is used (queue behaviour unchanged)."""
    _actor(actor_id)
    if action_text is not None:
        action_text = action_text.strip()
        if not 3 <= len(action_text) <= 500:
            raise ApiError(422, "invalid_action", "proposed action must be 3 to 500 characters.")
        comment = f"{comment or ''} [Proposed action under review: {action_text}]".strip()
    run = db.get(MlPredictionRun, run_id)
    if run is None:
        raise ApiError(404, "prediction_not_found", f"Prediction run {run_id} does not exist.")
    if run.prediction_type != PredictionType.ORIGINAL_CLAIM.value:
        raise ApiError(422, "not_reviewable", "Only predictions made on an unmodified stored claim can be submitted for review. "
                                              "What-if predictions are exploratory.")
    existing = db.scalar(select(ClaimReview).where(ClaimReview.prediction_run_id == run_id))
    if existing:
        if action_text is not None and existing.proposed_action != action_text:
            raise ApiError(409, "action_mismatch", "The existing review for this prediction holds a different proposed action; it is not overwritten.")
        return get_review(db, existing.review_id), False                      # idempotent per saved prediction
    open_r = _open_review_for_claim(db, run.claim_id)
    if open_r:
        raise ApiError(409, "duplicate_open_review", f"Claim {run.claim_id} already has an open review (#{open_r.review_id}).",
                       {"review_id": open_r.review_id})
    try:
        r = _create(db, run, _xgb_risk(db, run_id), actor_id, "CREATED", comment, action_text)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(ClaimReview).where(ClaimReview.prediction_run_id == run_id))
        if existing:
            return get_review(db, existing.review_id), False
        raise
    return get_review(db, r.review_id), True


def enqueue_high_risk(db: Session, actor_id: str, limit: int = 100) -> dict:
    """Explicit user action. Applies AUTO_RULE; never approves anything; skips duplicates."""
    _actor(actor_id)
    xg = aliased(MlPredictionResult)
    runs = db.scalars(
        select(MlPredictionRun).join(xg, and_(xg.run_id == MlPredictionRun.run_id, xg.model_name == XG))
        .where(MlPredictionRun.prediction_type == PredictionType.ORIGINAL_CLAIM.value, xg.risk_level == "HIGH",
               ~select(ClaimReview.review_id).where(ClaimReview.prediction_run_id == MlPredictionRun.run_id).exists())
        .order_by(MlPredictionRun.created_at.desc())).all()
    created, skipped, seen = [], 0, set()
    for run in runs:
        if len(created) >= limit:
            break
        if run.claim_id in seen or _open_review_for_claim(db, run.claim_id):
            skipped += 1
            continue
        seen.add(run.claim_id)
        created.append(_create(db, run, "HIGH", actor_id, "AUTO_ENQUEUED", AUTO_RULE).review_id)
    db.commit()
    return {"created": len(created), "skipped_duplicates": skipped, "review_ids": created, "rule": AUTO_RULE}


# ---------------------------------------------------------------- reads
def _queue_query():
    xg, lr = aliased(MlPredictionResult), aliased(MlPredictionResult)
    q = (select(ClaimReview, MlPredictionRun, lr, xg, Hospital.name, Payer.name, Claim.procedure_code, Claim.billed_amount_cents)
         .join(MlPredictionRun, MlPredictionRun.run_id == ClaimReview.prediction_run_id)
         .join(xg, and_(xg.run_id == MlPredictionRun.run_id, xg.model_name == XG))
         .join(lr, and_(lr.run_id == MlPredictionRun.run_id, lr.model_name == LR))
         .join(Claim, Claim.claim_id == ClaimReview.claim_id)
         .join(Hospital, Hospital.hospital_id == Claim.hospital_id)
         .join(Payer, Payer.payer_id == Claim.payer_id))
    return q, xg


def _item(row) -> dict:
    rv, run, lr, xg, hosp, payer, proc, cents = row
    return {"review_id": rv.review_id, "claim_id": rv.claim_id, "prediction_run_id": rv.prediction_run_id,
            "hospital_id": run.hospital_id, "hospital_name": hosp, "payer_id": run.payer_id, "payer_name": payer,
            "procedure_code": proc, "billed_amount_usd": cents / 100,
            "lr_probability": lr.probability, "xgb_probability": xg.probability, "risk_level": xg.risk_level,
            "lr_risk_level": lr.risk_level, "proposed_action": rv.proposed_action, "review_status": rv.review_status,
            "assigned_analyst_id": rv.assigned_analyst_id, "reviewer_id": rv.reviewer_id, "decision_reason": rv.decision_reason,
            "latest_comment": rv.latest_comment, "created_at": _iso(rv.created_at), "updated_at": _iso(rv.updated_at),
            "record_version": rv.record_version}


def list_reviews(db: Session, f: dict, page: int, page_size: int) -> dict:
    q, xg = _queue_query()
    if f.get("hospital_id"):
        q = q.where(MlPredictionRun.hospital_id == f["hospital_id"])
    if f.get("payer_id"):
        q = q.where(MlPredictionRun.payer_id == f["payer_id"])
    if f.get("risk_level"):
        q = q.where(xg.risk_level == f["risk_level"])
    if f.get("status"):
        q = q.where(ClaimReview.review_status == f["status"])
    if f.get("assignee"):
        q = q.where(ClaimReview.assigned_analyst_id.is_(None) if f["assignee"] == "unassigned"
                    else ClaimReview.assigned_analyst_id == f["assignee"])
    if f.get("claim_id"):
        q = q.where(ClaimReview.claim_id.like(f"%{f['claim_id'].strip()}%"))
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.execute(q.order_by(ClaimReview.updated_at.desc(), ClaimReview.review_id.desc()).limit(page_size)
                      .offset((page - 1) * page_size)).all()
    return {"items": [_item(r) for r in rows], "total": total, "page": page, "page_size": page_size,
            "total_pages": max(1, math.ceil(total / page_size))}


def get_review(db: Session, review_id: int) -> dict:
    q, _ = _queue_query()
    row = db.execute(q.where(ClaimReview.review_id == review_id)).first()
    if row is None:
        raise ApiError(404, "review_not_found", f"Review {review_id} does not exist.")
    out = _item(row)
    out["prediction"] = None
    from app.services import predictions_service
    out["prediction"] = predictions_service.detail(db, row[0].prediction_run_id)
    out["decisions"] = [a for a in audit_history(db, review_id) if a["action_type"] == "STATUS_CHANGED"]
    return out


def audit_history(db: Session, review_id: int) -> list[dict]:
    if db.get(ClaimReview, review_id) is None:
        raise ApiError(404, "review_not_found", f"Review {review_id} does not exist.")
    rows = db.scalars(select(ClaimReviewAudit).where(ClaimReviewAudit.review_id == review_id)
                      .order_by(ClaimReviewAudit.audit_id)).all()
    return [{"audit_id": a.audit_id, "review_id": a.review_id, "actor_id": a.actor_id, "action_type": a.action_type,
             "previous_status": a.previous_status, "new_status": a.new_status, "previous_assignee": a.previous_assignee,
             "new_assignee": a.new_assignee, "comment": a.comment, "review_version": a.review_version,
             "created_at": _iso(a.created_at)} for a in rows]


# ---------------------------------------------------------------- writes (optimistic concurrency)
def _guarded_update(db: Session, review_id: int, expected_version: int, values: dict) -> ClaimReview:
    """UPDATE ... WHERE record_version = :expected. Zero rows means someone else changed it first."""
    res = db.execute(update(ClaimReview).where(ClaimReview.review_id == review_id, ClaimReview.record_version == expected_version)
                     .values(**values, record_version=expected_version + 1, updated_at=utcnow()))
    if res.rowcount == 0:
        db.rollback()
        cur = db.get(ClaimReview, review_id)
        if cur is None:
            raise ApiError(404, "review_not_found", f"Review {review_id} does not exist.")
        raise ApiError(409, "version_conflict", "This review was changed by someone else. Reload it and try again.",
                       {"current_version": cur.record_version, "your_version": expected_version})
    db.expire_all()
    return db.get(ClaimReview, review_id)


def _current(db: Session, review_id: int) -> ClaimReview:
    r = db.get(ClaimReview, review_id)
    if r is None:
        raise ApiError(404, "review_not_found", f"Review {review_id} does not exist.")
    return r


def change_status(db: Session, review_id: int, expected_version: int, actor_id: str, new_status: str, reason: str) -> dict:
    _actor(actor_id)
    cur = _current(db, review_id)
    if new_status not in REVIEW_TRANSITIONS.get(cur.review_status, set()):
        db.rollback()
        raise ApiError(409, "invalid_transition", f"Cannot change status from {cur.review_status} to {new_status}.",
                       {"allowed": sorted(REVIEW_TRANSITIONS.get(cur.review_status, set()))})
    prev = cur.review_status
    rv = _guarded_update(db, review_id, expected_version, {"review_status": new_status, "reviewer_id": actor_id,
                                                           "decision_reason": reason, "latest_comment": reason})
    _audit(db, rv, actor_id, "STATUS_CHANGED", prev_status=prev, new_status=new_status, comment=reason)
    db.commit()
    return get_review(db, review_id)


def assign(db: Session, review_id: int, expected_version: int, actor_id: str, assignee_id: str | None, comment: str | None) -> dict:
    _actor(actor_id)
    if assignee_id is not None:
        _actor(assignee_id, "assignee_id")
    cur = _current(db, review_id)
    if cur.assigned_analyst_id == assignee_id:
        db.rollback()
        raise ApiError(409, "no_change", "The review is already assigned to this analyst.")
    prev = cur.assigned_analyst_id
    values = {"assigned_analyst_id": assignee_id, "reviewer_id": actor_id}
    if comment:
        values["latest_comment"] = comment
    rv = _guarded_update(db, review_id, expected_version, values)
    _audit(db, rv, actor_id, "ASSIGNED", prev_assignee=prev, new_assignee=assignee_id, comment=comment)
    db.commit()
    return get_review(db, review_id)


def add_comment(db: Session, review_id: int, expected_version: int, actor_id: str, comment: str) -> dict:
    _actor(actor_id)
    _current(db, review_id)
    rv = _guarded_update(db, review_id, expected_version, {"latest_comment": comment, "reviewer_id": actor_id})
    _audit(db, rv, actor_id, "COMMENTED", comment=comment)
    db.commit()
    return get_review(db, review_id)


def kpis(db: Session) -> dict:
    by_status = dict(db.execute(select(ClaimReview.review_status, func.count()).group_by(ClaimReview.review_status)).all())
    st = {s.value: by_status.get(s.value, 0) for s in ReviewStatus}
    total = sum(st.values())
    q, xg = _queue_query()
    hosp = db.execute(select(MlPredictionRun.hospital_id, func.count()).select_from(ClaimReview)
                      .join(MlPredictionRun, MlPredictionRun.run_id == ClaimReview.prediction_run_id)
                      .group_by(MlPredictionRun.hospital_id).order_by(MlPredictionRun.hospital_id)).all()
    risk = db.execute(select(xg.risk_level, func.count()).select_from(ClaimReview)
                      .join(xg, and_(xg.run_id == ClaimReview.prediction_run_id, xg.model_name == XG))
                      .where(ClaimReview.review_status != ReviewStatus.PENDING.value).group_by(xg.risk_level)).all()
    act = db.execute(select(func.date(ClaimReviewAudit.created_at).label("d"), ClaimReviewAudit.action_type, func.count())
                     .group_by("d", ClaimReviewAudit.action_type).order_by("d")).all()
    days: dict[str, dict] = {}
    for d, a, n in act:
        days.setdefault(d, {"date": d, "created": 0, "decisions": 0, "other": 0})
        days[d]["created" if a in ("CREATED", "AUTO_ENQUEUED") else "decisions" if a == "STATUS_CHANGED" else "other"] += n
    return {"total_reviews": total, "reviewed": total - st["PENDING"], "pending": st["PENDING"], "approved": st["APPROVED"],
            "rejected": st["REJECTED"], "needs_review": st["NEEDS_REVIEW"], "status_distribution": st,
            "by_hospital": [{"hospital_id": h, "reviews": n} for h, n in hosp],
            "reviewed_risk_distribution": {k: dict(risk).get(k, 0) for k in ("LOW", "MEDIUM", "HIGH")},
            "activity_by_day": list(days.values()),
            "definition": "reviewed = reviews whose status is not PENDING"}
