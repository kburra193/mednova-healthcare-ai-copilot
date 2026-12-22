"""Saved predictions. The server ALWAYS recomputes both models; client-supplied probabilities/SHAP are never accepted.

Plain functions taking a Session so a future agent tool (`get_prediction_history`, `get_prediction_explanation`)
can call them directly.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import uuid

from sqlalchemy import and_, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.constants import PredictionType
from app.errors import ApiError
from app.ml.features import BASE_INPUTS
from app.ml.service import ModelService
from app.models_ops import MlPredictionResult, MlPredictionRun, utcnow

XG, LR = "xgboost", "logistic_regression"


def _iso(dt):
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


def _stored_claim_inputs(db: Session, claim_id: str) -> dict | None:
    row = db.execute(text("SELECT hospital_id, payer_id, procedure_code, billed_amount_cents, authorization_status, "
                          "submission_lag_days, patient_age_band, place_of_service FROM claim_features WHERE claim_id = :c"),
                     {"c": claim_id}).mappings().first()
    if not row:
        return None
    d = dict(row)
    d["billed_cents"] = d.pop("billed_amount_cents")
    return d


def _same_as_claim(inp: dict, stored: dict) -> bool:
    cmp = {k: inp[k] for k in BASE_INPUTS if k != "billed_amount_usd"}
    if any(str(getattr(cmp[k], "value", cmp[k])) != str(stored[k]) for k in cmp):
        return False
    return round(float(inp["billed_amount_usd"]) * 100) == int(stored["billed_cents"])


def _canonical(inp: dict) -> dict:
    out = {k: getattr(inp[k], "value", inp[k]) for k in BASE_INPUTS}
    out["billed_amount_usd"] = round(float(out["billed_amount_usd"]), 2)
    return out


def _hash(inp: dict, claim_id: str | None) -> str:
    return hashlib.sha256(json.dumps({"i": inp, "c": claim_id}, sort_keys=True).encode()).hexdigest()


def save_prediction(db: Session, svc: ModelService, inp: dict, claim_id: str | None, idempotency_key: str) -> tuple[dict, bool]:
    """Returns (run detail, created). Re-sending the same key and payload returns the existing run."""
    inp = _canonical(inp)
    h = _hash(inp, claim_id)
    existing = db.scalar(select(MlPredictionRun).where(MlPredictionRun.idempotency_key == idempotency_key))
    if existing:
        return _replay(db, existing, h)

    ptype = PredictionType.WHAT_IF
    if claim_id is not None:
        stored = _stored_claim_inputs(db, claim_id)
        if stored is None:
            raise ApiError(404, "claim_not_found", f"Claim {claim_id} does not exist.")
        if _same_as_claim(inp, stored):
            ptype = PredictionType.ORIGINAL_CLAIM

    comparison = svc.compare(inp)                      # recomputed on the server; validates categories (422)
    run = MlPredictionRun(run_id=str(uuid.uuid4()), idempotency_key=idempotency_key, claim_id=claim_id,
                          prediction_type=ptype.value, hospital_id=inp["hospital_id"], payer_id=inp["payer_id"],
                          input_snapshot=json.dumps(inp, sort_keys=True), input_hash=h, created_at=utcnow())
    for r in comparison["results"]:
        run.results.append(MlPredictionResult(
            model_name=r["model_name"], model_version=r["model_version"], probability=r["probability"],
            risk_level=r["risk_level"], decision_threshold=r["decision_threshold"], latency_ms=r["latency_ms"],
            raw_log_odds=r["raw_log_odds"], shap_json=json.dumps(r["explanation"]) if r["explanation"] else None))
    db.add(run)
    try:
        db.commit()                                    # run + both results in ONE transaction
    except IntegrityError:
        db.rollback()                                  # lost an idempotency race: return the winner
        winner = db.scalar(select(MlPredictionRun).where(MlPredictionRun.idempotency_key == idempotency_key))
        if winner is None:
            raise
        return _replay(db, winner, h)
    return detail(db, run.run_id), True


def _replay(db: Session, existing: MlPredictionRun, h: str) -> tuple[dict, bool]:
    if existing.input_hash != h:
        raise ApiError(409, "idempotency_conflict", "This idempotency key was already used for a different prediction.")
    return detail(db, existing.run_id), False


def _result_dict(r: MlPredictionResult, with_shap: bool) -> dict:
    d = {"model_name": r.model_name, "model_version": r.model_version, "probability": r.probability,
         "risk_level": r.risk_level, "decision_threshold": r.decision_threshold, "latency_ms": r.latency_ms,
         "raw_log_odds": r.raw_log_odds}
    if with_shap:
        d["explanation"] = json.loads(r.shap_json) if r.shap_json else None
    return d


def detail(db: Session, run_id: str) -> dict:
    run = db.get(MlPredictionRun, run_id)
    if run is None:
        raise ApiError(404, "prediction_not_found", f"Prediction run {run_id} does not exist.")
    return {"run_id": run.run_id, "claim_id": run.claim_id, "prediction_type": run.prediction_type,
            "hospital_id": run.hospital_id, "payer_id": run.payer_id, "created_at": _iso(run.created_at),
            "input_snapshot": json.loads(run.input_snapshot),
            "results": [_result_dict(r, True) for r in sorted(run.results, key=lambda r: r.model_name != LR)]}


def _filtered(filters: dict):
    xg, lr = aliased(MlPredictionResult), aliased(MlPredictionResult)
    q = (select(MlPredictionRun, lr, xg)
         .join(xg, and_(xg.run_id == MlPredictionRun.run_id, xg.model_name == XG))
         .join(lr, and_(lr.run_id == MlPredictionRun.run_id, lr.model_name == LR)))
    f = filters
    if f.get("claim_id"):
        q = q.where(MlPredictionRun.claim_id.like(f"%{f['claim_id'].strip()}%"))
    if f.get("prediction_type"):
        q = q.where(MlPredictionRun.prediction_type == f["prediction_type"])
    if f.get("risk_level"):
        q = q.where(xg.risk_level == f["risk_level"])
    if f.get("hospital_id"):
        q = q.where(MlPredictionRun.hospital_id == f["hospital_id"])
    if f.get("payer_id"):
        q = q.where(MlPredictionRun.payer_id == f["payer_id"])
    if f.get("date_from"):
        q = q.where(MlPredictionRun.created_at >= f["date_from"])
    if f.get("date_to"):
        q = q.where(MlPredictionRun.created_at < f["date_to"].replace(hour=0) + __import__("datetime").timedelta(days=1))
    if f.get("reviewable"):
        from app.models_ops import ClaimReview
        q = q.where(MlPredictionRun.prediction_type == PredictionType.ORIGINAL_CLAIM.value,
                    ~select(ClaimReview.review_id).where(ClaimReview.prediction_run_id == MlPredictionRun.run_id).exists())
    return q, xg, lr


def _row(run, lr, xg) -> dict:
    return {"run_id": run.run_id, "claim_id": run.claim_id, "prediction_type": run.prediction_type,
            "hospital_id": run.hospital_id, "payer_id": run.payer_id, "created_at": _iso(run.created_at),
            "input_snapshot": json.loads(run.input_snapshot),
            "logistic_regression": _result_dict(lr, False), "xgboost": _result_dict(xg, False)}


def list_predictions(db: Session, filters: dict, page: int, page_size: int) -> dict:
    q, _, _ = _filtered(filters)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.execute(q.order_by(MlPredictionRun.created_at.desc(), MlPredictionRun.run_id).limit(page_size)
                      .offset((page - 1) * page_size)).all()
    return {"items": [_row(*r) for r in rows], "total": total, "page": page, "page_size": page_size,
            "total_pages": max(1, math.ceil(total / page_size))}


def export_csv(db: Session, filters: dict, limit: int = 10_000) -> str:
    q, _, _ = _filtered(filters)
    rows = db.execute(q.order_by(MlPredictionRun.created_at.desc()).limit(limit)).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["run_id", "claim_id", "prediction_type", "created_at_utc", "hospital_id", "payer_id", "procedure_code",
                "billed_amount_usd", "authorization_status", "submission_lag_days", "lr_probability", "lr_risk", "lr_version",
                "xgb_probability", "xgb_risk", "xgb_version"])
    for run, lr, xg in rows:
        s = json.loads(run.input_snapshot)
        w.writerow([run.run_id, run.claim_id or "", run.prediction_type, _iso(run.created_at), run.hospital_id, run.payer_id,
                    s["procedure_code"], s["billed_amount_usd"], s["authorization_status"], s["submission_lag_days"],
                    f"{lr.probability:.4f}", lr.risk_level, lr.model_version, f"{xg.probability:.4f}", xg.risk_level, xg.model_version])
    return buf.getvalue()


def summary(db: Session) -> dict:
    total = db.scalar(select(func.count()).select_from(MlPredictionRun)) or 0
    by_type = dict(db.execute(select(MlPredictionRun.prediction_type, func.count()).group_by(MlPredictionRun.prediction_type)).all())
    risk = {m: dict(db.execute(select(MlPredictionResult.risk_level, func.count()).where(MlPredictionResult.model_name == m)
                               .group_by(MlPredictionResult.risk_level)).all()) for m in (LR, XG)}
    vol = db.execute(select(func.date(MlPredictionRun.created_at).label("d"), func.count()).group_by("d").order_by("d")).all()
    avg = dict(db.execute(select(MlPredictionResult.model_name, func.avg(MlPredictionResult.probability))
                          .group_by(MlPredictionResult.model_name)).all())
    xg, lr = aliased(MlPredictionResult), aliased(MlPredictionResult)
    agree = db.scalar(select(func.count()).select_from(MlPredictionRun)
                      .join(xg, and_(xg.run_id == MlPredictionRun.run_id, xg.model_name == XG))
                      .join(lr, and_(lr.run_id == MlPredictionRun.run_id, lr.model_name == LR))
                      .where(xg.risk_level == lr.risk_level)) or 0
    lv = lambda m: {k: risk[m].get(k, 0) for k in ("LOW", "MEDIUM", "HIGH")}  # noqa: E731
    return {"total_runs": total, "by_type": {k: by_type.get(k, 0) for k in ("ORIGINAL_CLAIM", "WHAT_IF")},
            "risk_distribution": {"xgboost": lv(XG), "logistic_regression": lv(LR)},
            "volume_by_day": [{"date": d, "runs": n} for d, n in vol],
            "average_probability": {k: float(v) for k, v in avg.items()},
            "risk_level_agreement_rate": (agree / total) if total else None}
