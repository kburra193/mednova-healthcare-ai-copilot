"""Both-model comparison, SHAP integrity, prediction persistence and the human review workflow."""
import hashlib
import json
import threading
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import sessionmaker

ML = "/api/v1/ml/denial-risk"
PRED = "/api/v1/predictions"
REV = "/api/v1/reviews"
ANA = "analyst_01"


def _stored(sql, claim_id=None, where="1=1"):
    q = ("SELECT claim_id, hospital_id, payer_id, procedure_code, billed_amount_cents, authorization_status, submission_lag_days, "
         f"patient_age_band, place_of_service FROM claim_features WHERE {where} ORDER BY claim_id LIMIT 1")
    r = sql(q)[0]
    return r[0], {"hospital_id": r[1], "payer_id": r[2], "procedure_code": r[3], "billed_amount_usd": r[4] / 100,
                  "authorization_status": r[5], "submission_lag_days": r[6], "patient_age_band": r[7], "place_of_service": r[8]}


def _save(client, inp, claim_id=None, key=None):
    return client.post(PRED, json={"input": inp, "claim_id": claim_id, "idempotency_key": key or uuid.uuid4().hex})


def _fresh_high(client, sql, n=1):
    """Saved ORIGINAL_CLAIM predictions with HIGH xgboost risk and no review."""
    out = []
    rows = sql("SELECT claim_id FROM claim_features WHERE authorization_status='NOT_OBTAINED' ORDER BY claim_id LIMIT 400")
    for (cid,) in rows:
        if sql("SELECT 1 FROM claim_reviews WHERE claim_id=:c", c=cid):
            continue
        _, inp = _stored(sql, where=f"claim_id='{cid}'")
        r = _save(client, inp, cid).json()
        if r["prediction_type"] == "ORIGINAL_CLAIM" and r["results"][1]["risk_level"] == "HIGH":
            out.append(r)
        if len(out) == n:
            return out
    pytest.skip("not enough HIGH-risk claims")


# ----------------------------------- comparison -----------------------------------
def test_compare_runs_both_models_with_consistent_fields(ml_client, sql):
    _, inp = _stored(sql)
    d = ml_client.post(f"{ML}/compare", json=inp).json()
    lr, xg = d["results"]
    assert (lr["model_name"], xg["model_name"]) == ("logistic_regression", "xgboost")
    for r in (lr, xg):
        assert 0 <= r["probability"] <= 1 and r["latency_ms"] > 0 and r["model_version"]
        assert r["risk_level"] in {"LOW", "MEDIUM", "HIGH"} and r["raw_log_odds"] is not None
    assert lr["decision_threshold"] != xg["decision_threshold"]
    assert d["difference"]["xgboost_minus_logistic_probability"] == pytest.approx(xg["probability"] - lr["probability"])
    assert lr["explanation"] is None and xg["explanation"] is not None


def test_compare_rejects_invalid_input_and_stores_nothing(ml_client, sql):
    before = sql("SELECT COUNT(*) FROM ml_prediction_runs")[0][0]
    _, inp = _stored(sql)
    assert ml_client.post(f"{ML}/compare", json=inp | {"payer_id": "P99"}).status_code == 422
    assert ml_client.post(f"{ML}/compare", json=inp | {"billed_amount_usd": -5}).status_code == 422
    assert ml_client.post(f"{ML}/compare", json=inp | {"extra": 1}).status_code == 422
    ml_client.post(f"{ML}/compare", json=inp)
    assert sql("SELECT COUNT(*) FROM ml_prediction_runs")[0][0] == before


def test_shap_additivity_against_independent_raw_output(trained, engine):
    import numpy as np
    from app.ml import explain
    from app.ml.features import FEATURE_COLUMNS, chronological_split, load_labeled_claims
    result, _ = trained
    X = chronological_split(load_labeled_claims(engine)).test[FEATURE_COLUMNS].head(300)
    ex = explain.explain_rows(result.xgb_model.pipeline, X)
    assert ex["additivity_error"].max() < 1e-4
    # the raw margin and the calibrated probability are different quantities (calibration changes the value)
    assert not np.allclose(result.xgb_model.predict_proba(X), 1 / (1 + np.exp(-ex["margin"])))


def test_global_shap_and_curves_artifacts(ml_client):
    g = ml_client.get(f"{ML}/shap/global").json()
    assert g["sample_size"] == 600 and g["additivity_max_abs_error"] < 1e-4 and "log-odds" in g["units"]
    means = [f["mean_abs_shap"] for f in g["features"]]
    assert means == sorted(means, reverse=True) and len(means) == 15
    assert set(g["beeswarm"]) == {f["feature"] for f in g["features"]}
    c = ml_client.get(f"{ML}/curves").json()
    for m in c["models"].values():
        assert m["roc"]["fpr"][0] == 0 and m["roc"]["fpr"][-1] == 1 and len(m["roc"]["fpr"]) <= 200
        assert 0 < m["pr"]["precision"][-1] <= 1
    assert c["no_skill"]["pr_precision"] == pytest.approx(c["positives"] / c["n"])


# ----------------------------------- persistence -----------------------------------
def test_save_original_claim_stores_both_models_and_is_idempotent(ml_client, sql):
    cid, inp = _stored(sql, where="authorization_status='NOT_OBTAINED'")
    key = uuid.uuid4().hex
    r1 = _save(ml_client, inp, cid, key)
    assert r1.status_code == 201
    d = r1.json()
    assert d["prediction_type"] == "ORIGINAL_CLAIM" and [x["model_name"] for x in d["results"]] == ["logistic_regression", "xgboost"]
    assert d["results"][1]["explanation"]["additivity_error"] < 1e-4 and d["results"][0]["explanation"] is None
    r2 = _save(ml_client, inp, cid, key)                         # replay
    assert r2.status_code == 200 and r2.json()["run_id"] == d["run_id"]
    assert sql("SELECT COUNT(*) FROM ml_prediction_runs WHERE idempotency_key=:k", k=key)[0][0] == 1
    assert sql("SELECT COUNT(*) FROM ml_prediction_results WHERE run_id=:r", r=d["run_id"])[0][0] == 2
    assert _save(ml_client, inp | {"submission_lag_days": 3}, cid, key).status_code == 409   # same key, different payload


def test_what_if_is_labelled_and_claim_record_unchanged(ml_client, sql):
    cid, inp = _stored(sql, where="authorization_status='OBTAINED'")
    snap = lambda: sql("SELECT * FROM claims WHERE claim_id=:c", c=cid)  # noqa: E731
    before = snap()
    r = _save(ml_client, inp | {"authorization_status": "NOT_OBTAINED"}, cid).json()
    assert r["prediction_type"] == "WHAT_IF" and r["claim_id"] == cid
    assert snap() == before
    assert r["input_snapshot"]["authorization_status"] == "NOT_OBTAINED"


def test_server_ignores_client_supplied_probabilities(ml_client, sql):
    _, inp = _stored(sql)
    body = {"input": inp, "idempotency_key": uuid.uuid4().hex, "results": [{"probability": 0.99}]}
    assert ml_client.post(PRED, json=body).status_code == 422          # unknown field rejected
    honest = _save(ml_client, inp).json()
    independent = ml_client.post(f"{ML}/compare", json=inp).json()
    assert honest["results"][1]["probability"] == pytest.approx(independent["results"][1]["probability"])


def test_save_unknown_claim_and_bad_key(ml_client, sql):
    _, inp = _stored(sql)
    assert _save(ml_client, inp, "CLM-9999999").status_code == 404
    assert ml_client.post(PRED, json={"input": inp, "idempotency_key": "x"}).status_code == 422


def test_history_filter_paginate_detail_summary_csv(ml_client, sql):
    cid, inp = _stored(sql)
    _save(ml_client, inp, cid)
    _save(ml_client, inp | {"authorization_status": "NOT_OBTAINED"}, cid)
    h = ml_client.get(PRED, params={"claim_id": cid, "page_size": 1}).json()
    assert h["total"] >= 2 and len(h["items"]) == 1 and h["total_pages"] == h["total"]
    assert ml_client.get(PRED, params={"prediction_type": "WHAT_IF"}).json()["total"] >= 1
    assert all(i["prediction_type"] == "WHAT_IF" for i in ml_client.get(PRED, params={"prediction_type": "WHAT_IF"}).json()["items"])
    assert ml_client.get(PRED, params={"risk_level": "HIGH"}).status_code == 200
    run_id = h["items"][0]["run_id"]
    assert ml_client.get(f"{PRED}/{run_id}").json()["results"][1]["explanation"] is not None
    assert ml_client.get(f"{PRED}/{uuid.uuid4()}").status_code == 404
    s = ml_client.get(f"{PRED}/summary").json()
    assert s["total_runs"] == sum(s["by_type"].values()) == sum(s["risk_distribution"]["xgboost"].values())
    csv = ml_client.get(f"{PRED}/export.csv", params={"claim_id": cid})
    assert csv.headers["content-type"].startswith("text/csv") and csv.text.splitlines()[0].startswith("run_id,claim_id")
    assert len(csv.text.strip().splitlines()) - 1 == ml_client.get(PRED, params={"claim_id": cid}).json()["total"]


def test_history_persists_across_a_new_connection(ml_client, engine, sql):
    cid, inp = _stored(sql)
    run_id = _save(ml_client, inp, cid).json()["run_id"]
    from app.database import make_engine
    fresh = make_engine(str(engine.url))                 # "restart": brand-new engine/connection on the same file
    with fresh.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM ml_prediction_results WHERE run_id=:r"), {"r": run_id}).scalar() == 2
    fresh.dispose()


def test_schema_init_is_idempotent_and_preserves_claims(engine):
    from app.db_init import ensure_operational_schema
    def digest():
        with engine.connect() as c:
            rows = c.execute(text("SELECT * FROM claims ORDER BY claim_id")).all()
            out = c.execute(text("SELECT * FROM claim_outcomes ORDER BY claim_id")).all()
        return hashlib.sha256(repr((rows, out)).encode()).hexdigest()
    before = digest()
    assert ensure_operational_schema(engine) and ensure_operational_schema(engine)
    assert digest() == before


# ----------------------------------- reviews -----------------------------------
def _new_review(client, sql, actor=ANA):
    run = _fresh_high(client, sql)[0]
    r = client.post(REV, json={"prediction_run_id": run["run_id"], "actor_id": actor})
    assert r.status_code == 201, r.text
    return run, r.json()


def test_review_lifecycle_audit_and_claim_untouched(ml_client, sql):
    run, rv = _new_review(ml_client, sql)
    cid = rv["claim_id"]
    outcome = sql("SELECT claim_status, denial_reason_code, paid_amount_cents FROM claim_outcomes WHERE claim_id=:c", c=cid)
    assert rv["review_status"] == "PENDING" and rv["record_version"] == 1 and rv["proposed_action"]
    assert rv["prediction"]["run_id"] == run["run_id"]
    rid = rv["review_id"]
    a = ml_client.post(f"{REV}/{rid}/assignment", json={"expected_version": 1, "actor_id": ANA, "assignee_id": "analyst_03"})
    assert a.status_code == 200 and a.json()["assigned_analyst_id"] == "analyst_03" and a.json()["record_version"] == 2
    c = ml_client.post(f"{REV}/{rid}/comments", json={"expected_version": 2, "actor_id": "analyst_03", "comment": "Calling payer portal check"})
    assert c.json()["record_version"] == 3
    s = ml_client.post(f"{REV}/{rid}/status", json={"expected_version": 3, "actor_id": "analyst_03", "new_status": "APPROVED",
                                                    "reason": "Agree: obtain authorization first"})
    assert s.status_code == 200 and s.json()["review_status"] == "APPROVED" and s.json()["decision_reason"].startswith("Agree")
    assert len(s.json()["decisions"]) == 1
    ev = ml_client.get(f"{REV}/{rid}/audit").json()["events"]
    assert [e["action_type"] for e in ev] == ["CREATED", "ASSIGNED", "COMMENTED", "STATUS_CHANGED"]
    assert [e["review_version"] for e in ev] == [1, 2, 3, 4]
    assert (ev[3]["previous_status"], ev[3]["new_status"]) == ("PENDING", "APPROVED")
    assert sql("SELECT claim_status, denial_reason_code, paid_amount_cents FROM claim_outcomes WHERE claim_id=:c", c=cid) == outcome


def test_status_requires_reason_and_known_reviewer(ml_client, sql):
    _, rv = _new_review(ml_client, sql)
    url, base = f"{REV}/{rv['review_id']}/status", {"expected_version": 1, "actor_id": ANA, "new_status": "REJECTED"}
    assert ml_client.post(url, json=base).status_code == 422
    assert ml_client.post(url, json=base | {"reason": "  "}).status_code == 422
    assert ml_client.post(url, json=base | {"reason": "ok reason", "actor_id": "analyst_77"}).json()["error"]["code"] == "unknown_reviewer"
    assert ml_client.post(url, json=base | {"reason": "ok reason", "new_status": "PAID"}).status_code == 422
    assert ml_client.get(f"{REV}/{rv['review_id']}").json()["review_status"] == "PENDING"      # nothing persisted


def test_invalid_transitions(ml_client, sql):
    _, rv = _new_review(ml_client, sql)
    rid = rv["review_id"]
    st = lambda v, s: ml_client.post(f"{REV}/{rid}/status", json={"expected_version": v, "actor_id": ANA, "new_status": s, "reason": "because"})  # noqa: E731
    assert st(1, "PENDING").json()["error"]["code"] == "invalid_transition"      # same status
    assert st(1, "REJECTED").status_code == 200
    assert st(2, "APPROVED").json()["error"]["code"] == "invalid_transition"     # decision cannot flip directly
    assert st(2, "NEEDS_REVIEW").status_code == 200                              # but can be reopened
    assert st(3, "APPROVED").status_code == 200


def test_duplicate_review_protection(ml_client, sql):
    run, rv = _new_review(ml_client, sql)
    again = ml_client.post(REV, json={"prediction_run_id": run["run_id"], "actor_id": ANA})
    assert again.status_code == 200 and again.json()["review_id"] == rv["review_id"]          # idempotent per run
    _, inp = _stored(sql, where=f"claim_id='{rv['claim_id']}'")
    second_run = _save(ml_client, inp, rv["claim_id"]).json()
    dup = ml_client.post(REV, json={"prediction_run_id": second_run["run_id"], "actor_id": ANA})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "duplicate_open_review"
    assert sql("SELECT COUNT(*) FROM claim_reviews WHERE claim_id=:c", c=rv["claim_id"])[0][0] == 1


def test_what_if_predictions_cannot_be_reviewed(ml_client, sql):
    cid, inp = _stored(sql, where="authorization_status='OBTAINED'")
    run = _save(ml_client, inp | {"authorization_status": "NOT_OBTAINED"}, cid).json()
    r = ml_client.post(REV, json={"prediction_run_id": run["run_id"], "actor_id": ANA})
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_reviewable"
    assert ml_client.post(REV, json={"prediction_run_id": str(uuid.uuid4()), "actor_id": ANA}).status_code == 404


def test_stale_version_is_rejected(ml_client, sql):
    _, rv = _new_review(ml_client, sql)
    url = f"{REV}/{rv['review_id']}/comments"
    assert ml_client.post(url, json={"expected_version": 1, "actor_id": ANA, "comment": "first"}).status_code == 200
    r = ml_client.post(url, json={"expected_version": 1, "actor_id": "analyst_02", "comment": "second, stale"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "version_conflict" and r.json()["error"]["details"]["current_version"] == 2
    assert ml_client.get(f"{REV}/{rv['review_id']}").json()["latest_comment"] == "first"
    assert len(ml_client.get(f"{REV}/{rv['review_id']}/audit").json()["events"]) == 2        # failed write left no audit row


def test_concurrent_updates_exactly_one_wins(ml_client, engine, sql):
    from app.services import reviews_service as svc
    _, rv = _new_review(ml_client, sql)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    results = []
    barrier = threading.Barrier(6)

    def worker(i):
        db = Session()
        try:
            barrier.wait()
            svc.add_comment(db, rv["review_id"], 1, f"analyst_0{i % 6 + 1}", f"concurrent comment {i}")
            results.append("ok")
        except Exception as e:  # noqa: BLE001
            results.append(getattr(e, "code", repr(e)))
        finally:
            db.close()
    ts = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count("ok") == 1 and results.count("version_conflict") == 5, results
    assert sql("SELECT record_version FROM claim_reviews WHERE review_id=:r", r=rv["review_id"])[0][0] == 2
    assert sql("SELECT COUNT(*) FROM claim_review_audit WHERE review_id=:r AND action_type='COMMENTED'", r=rv["review_id"])[0][0] == 1


def test_audit_table_is_append_only(engine, ml_client, sql):
    _, rv = _new_review(ml_client, sql)
    with engine.begin() as c:
        with pytest.raises(DatabaseError, match="append-only"):
            c.execute(text("UPDATE claim_review_audit SET comment='tampered' WHERE review_id=:r"), {"r": rv["review_id"]})
    with engine.begin() as c:
        with pytest.raises(DatabaseError, match="append-only"):
            c.execute(text("DELETE FROM claim_review_audit WHERE review_id=:r"), {"r": rv["review_id"]})


def test_queue_filters_pagination_and_kpis(ml_client, sql):
    _, rv = _new_review(ml_client, sql)
    ml_client.post(f"{REV}/{rv['review_id']}/assignment", json={"expected_version": 1, "actor_id": ANA, "assignee_id": "analyst_05"})
    q = ml_client.get(REV, params={"claim_id": rv["claim_id"]}).json()
    it = q["items"][0]
    for k in ("hospital_name", "payer_name", "procedure_code", "billed_amount_usd", "lr_probability", "xgb_probability", "risk_level",
              "proposed_action", "review_status", "assigned_analyst_id", "latest_comment", "updated_at"):
        assert k in it
    assert it["assigned_analyst_id"] == "analyst_05"
    assert ml_client.get(REV, params={"assignee": "analyst_05", "status": "PENDING", "hospital_id": it["hospital_id"],
                                      "payer_id": it["payer_id"], "risk_level": "HIGH"}).json()["total"] >= 1
    assert all(i["review_status"] == "APPROVED" for i in ml_client.get(REV, params={"status": "APPROVED"}).json()["items"])
    p1 = ml_client.get(REV, params={"page_size": 1, "page": 1}).json()
    assert len(p1["items"]) == 1 and p1["total_pages"] == p1["total"]
    k = ml_client.get(f"{REV}/summary").json()
    assert k["total_reviews"] == sum(k["status_distribution"].values()) == sum(h["reviews"] for h in k["by_hospital"])
    assert k["reviewed"] == k["total_reviews"] - k["pending"]
    assert ml_client.get(f"{REV}/999999").status_code == 404


def test_enqueue_high_risk_rule_is_deterministic_and_never_approves(ml_client, sql):
    _fresh_high(ml_client, sql, n=3)
    r = ml_client.post(f"{REV}/enqueue-high-risk", json={"actor_id": "supervisor_01"}).json()
    assert r["created"] >= 1 and "Nothing is ever auto-approved" in r["rule"]
    ids = r["review_ids"]
    for rid in ids:
        d = ml_client.get(f"{REV}/{rid}").json()
        assert d["review_status"] == "PENDING" and d["risk_level"] == "HIGH"
        assert ml_client.get(f"{REV}/{rid}/audit").json()["events"][0]["action_type"] == "AUTO_ENQUEUED"
    again = ml_client.post(f"{REV}/enqueue-high-risk", json={"actor_id": "supervisor_01"}).json()
    assert again["created"] == 0                                                # no duplicates on repeat
    assert sql("SELECT COUNT(*) FROM (SELECT claim_id FROM claim_reviews WHERE review_status IN ('PENDING','NEEDS_REVIEW') "
               "GROUP BY claim_id HAVING COUNT(*) > 1)")[0][0] == 0


def test_reviewers_are_labelled_synthetic(ml_client):
    d = ml_client.get(f"{REV}/reviewers").json()
    assert all("Synthetic" in r["name"] for r in d["reviewers"]) and "No authentication" in d["note"]


def test_phase1_endpoints_still_work(client, ml_client):
    assert client.get("/api/v1/claims?page_size=2").status_code == 200
    assert ml_client.get("/api/v1/health").json()["status"] == "ok"
