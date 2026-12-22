import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score
from sqlalchemy import create_engine

from app.ml import features as F
from app.ml.model import RiskModel
from app.ml.service import ModelService
from app.ml.training import TrainConfig, train
from app.synthetic.generator import generate

URL = "/api/v1/ml/denial-risk"
BASE = {"hospital_id": "H04", "payer_id": "P03", "procedure_code": "PRC-1302", "billed_amount_usd": 2850.0,
        "authorization_status": "OBTAINED", "submission_lag_days": 12, "patient_age_band": "50-64",
        "place_of_service": "Outpatient Hospital"}


# ------------------------------- data leakage prevention -------------------------------
def test_no_forbidden_column_is_a_model_input():
    assert not (set(F.FEATURE_COLUMNS) & F.FORBIDDEN_FEATURES)
    for banned in ("claim_id", "patient_id", "claim_status", "denial_reason_code", "paid_amount_cents",
                   "adjudication_date", "submission_date"):
        assert banned not in F.FEATURE_COLUMNS


def test_training_query_reads_features_from_the_view_and_excludes_pending(engine):
    df = F.load_labeled_claims(engine)
    assert set(df["claim_status"]) == {"PAID", "DENIED"}           # PENDING excluded
    assert len(df) == 50_000 - 1_004
    assert set(df["label"]) == {0, 1} and (df["label"] == (df["claim_status"] == "DENIED")).all()


def test_fitted_models_only_see_the_declared_feature_columns(trained):
    result, _ = trained
    for m in (result.xgb_model, result.lr_model):
        assert list(m.pipeline.feature_names_in_) == F.FEATURE_COLUMNS
        names = " ".join(m.pipeline.named_steps["prep"].get_feature_names_out())
        for banned in ("claim_id", "patient_id", "denial_reason", "paid_amount", "adjudication", "claim_status"):
            assert banned not in names


def test_model_refuses_to_use_outcome_columns_even_if_present(trained, engine):
    """Adding outcome columns to the input frame must not change predictions (they are ignored)."""
    result, _ = trained
    df = F.load_labeled_claims(engine).head(50)
    p1 = result.xgb_model.predict_proba(df[F.FEATURE_COLUMNS])
    p2 = result.xgb_model.predict_proba(df)  # frame also holds label, status, adjudication_date, ...
    assert np.allclose(p1, p2)


def test_splits_are_chronological_and_respect_outcome_availability(trained):
    sp = trained[0].splits
    assert sp.train.submission_date.max() < sp.t1 <= sp.val.submission_date.min()
    assert sp.val.submission_date.max() < sp.t2 <= sp.test.submission_date.min()
    assert sp.train.adjudication_date.max() < sp.t1       # every training label was known before validation began
    assert sp.val.adjudication_date.max() < sp.t2         # every validation label was known before testing began
    ids = [set(s.claim_id) for s in (sp.train, sp.val, sp.test)]
    assert not (ids[0] & ids[1]) and not (ids[0] & ids[2]) and not (ids[1] & ids[2])
    assert sp.dropped_train > 0 and sp.dropped_val > 0     # the purge actually removed claims


def test_preprocessing_is_fitted_on_training_data_only(trained):
    result, _ = trained
    scaler = result.lr_model.pipeline.named_steps["prep"].named_transformers_["num"]
    i = F.NUMERIC.index("billed_amount_usd")
    assert scaler.mean_[i] == pytest.approx(result.splits.train["billed_amount_usd"].mean())
    all_rows = pd.concat([result.splits.train, result.splits.val, result.splits.test])
    assert scaler.mean_[i] != pytest.approx(all_rows["billed_amount_usd"].mean(), rel=1e-6)


def test_threshold_and_calibrator_come_from_validation_not_test(trained):
    result, _ = trained
    m = result.metrics["models"]["xgboost"]
    assert m["validation"]["threshold"] == m["test"]["threshold"] == m["decision_threshold"]
    assert m["validation"]["n"] == len(result.splits.val) and m["test"]["n"] == len(result.splits.test)


# ------------------------- training / inference schema consistency -------------------------
def test_metadata_feature_lists_match_code_and_model(trained):
    result, _ = trained
    md = result.metadata
    assert md["features"]["all"] == F.FEATURE_COLUMNS
    assert md["features"]["categorical"] == F.CATEGORICAL and md["features"]["numeric"] == F.NUMERIC
    assert list(result.xgb_model.pipeline.feature_names_in_) == md["features"]["all"]


def test_serving_features_equal_training_features_for_the_same_claim(trained, engine):
    """The request -> feature-frame path must reproduce the training feature row exactly."""
    result, root = trained
    svc = ModelService(result.model_dir)
    df = F.load_labeled_claims(engine).sample(40, random_state=3)
    for _, r in df.iterrows():
        req = {k: (r[k].item() if hasattr(r[k], "item") else r[k]) for k in F.BASE_INPUTS}
        served = svc._frame(req)
        trained_row = r[F.FEATURE_COLUMNS].to_frame().T.reset_index(drop=True)
        for c in F.FEATURE_COLUMNS:
            assert served.iloc[0][c] == pytest.approx(trained_row.iloc[0][c]) if c in F.NUMERIC else served.iloc[0][c] == trained_row.iloc[0][c], c


def test_api_probability_matches_offline_batch_prediction(trained, ml_client, engine):
    result, _ = trained
    df = F.load_labeled_claims(engine).sample(15, random_state=11)
    offline = result.xgb_model.predict_proba(df[F.FEATURE_COLUMNS])
    for (_, r), p in zip(df.iterrows(), offline):
        req = {k: (r[k].item() if hasattr(r[k], "item") else r[k]) for k in F.BASE_INPUTS}
        got = ml_client.post(f"{URL}/predict", json=req).json()["denial_probability"]
        assert got == pytest.approx(p, abs=1e-9)


# ---------------------------------- artifact + versioning ----------------------------------
def test_artifact_files_metadata_and_version(trained):
    result, root = trained
    d = result.model_dir
    assert {p.name for p in d.iterdir()} == {"model.joblib", "metadata.json", "metrics.json", "evaluation_curves.json", "shap_global.json"}
    assert (root / "CURRENT").read_text() == result.version == d.name
    md = json.loads((d / "metadata.json").read_text())
    assert md["model_version"] == result.version and md["config"]["seed"] == 42
    assert {"python", "scikit-learn", "xgboost"} <= set(md["libraries"]) and md["artifact"]["sha256"]
    assert "SYNTHETIC" in md["disclaimer"]


def test_artifact_loads_and_predicts(trained):
    result, _ = trained
    svc = ModelService(result.model_dir)
    assert isinstance(svc.model, RiskModel) and svc.model.calibrator is not None
    out = svc.predict(BASE | {"authorization_status": "OBTAINED"})
    assert 0 <= out["denial_probability"] <= 1 and out["model_version"] == result.version


def test_corrupt_artifact_is_detected(trained, tmp_path):
    result, _ = trained
    bad = tmp_path / "bad"
    bad.mkdir()
    for f in ("metadata.json", "metrics.json"):
        (bad / f).write_text((result.model_dir / f).read_text())
    (bad / "model.joblib").write_bytes(b"not a model")
    from app.errors import ApiError
    with pytest.raises(ApiError) as e:
        ModelService(bad)
    assert e.value.status_code == 503 and e.value.code == "model_artifact_invalid"


def test_training_is_reproducible_for_a_fixed_seed(tmp_path):
    eng = create_engine("sqlite://")
    generate(eng, n_claims=6000, seed=5)
    a = train(eng, tmp_path / "a", TrainConfig(seed=42, fast=True))
    b = train(eng, tmp_path / "b", TrainConfig(seed=42, fast=True))
    assert a.version == b.version
    X = a.splits.test[F.FEATURE_COLUMNS]
    assert np.allclose(a.xgb_model.predict_proba(X), b.xgb_model.predict_proba(X))
    assert a.metrics["models"]["xgboost"]["test"]["pr_auc"] == b.metrics["models"]["xgboost"]["test"]["pr_auc"]


# --------------------------------- measured results (sanity only) ---------------------------------
def test_metrics_are_computed_from_predictions_not_constants(trained):
    result, _ = trained
    X, y = F.xy(result.splits.test)
    for name, m in (("xgboost", result.xgb_model), ("logistic_regression", result.lr_model)):
        stored = result.metrics["models"][name]["test"]
        assert stored["roc_auc"] == pytest.approx(roc_auc_score(y, m.predict_proba(X)))
        cm = stored["confusion_matrix"]
        assert cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"] == len(y)
        assert cm["tp"] + cm["fn"] == int(y.sum())
        assert stored["roc_auc"] > 0.5            # learned something; deliberately NOT a performance target


def test_probabilities_are_calibrated_on_test_data(trained):
    for name in ("xgboost", "logistic_regression"):
        cal = trained[0].metrics["models"][name]["test"]["calibration"]
        assert cal["brier_calibrated"] < cal["brier_raw"]      # class-weighted raw scores are over-confident
        assert cal["ece_calibrated"] < 0.05


# ------------------------------------------- API -------------------------------------------
def test_predict_endpoint_contract(ml_client):
    r = ml_client.post(f"{URL}/predict", json=BASE)
    assert r.status_code == 200
    d = r.json()
    assert 0 <= d["denial_probability"] <= 1 and d["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert d["model_version"].startswith("denial-risk-v1-") and d["model_name"] == "xgboost"
    bands = d["risk_bands"]
    p = d["denial_probability"]
    expected = "HIGH" if p >= bands["high_at_or_above"] else "MEDIUM" if p >= bands["low_below"] else "LOW"
    assert d["risk_level"] == expected
    assert "SYNTHETIC" in d["disclaimer"]


def test_explanation_is_additive_and_sorted(ml_client):
    e = ml_client.post(f"{URL}/predict", json=BASE).json()["explanation"]
    total = e["base_value_log_odds"] + sum(c["contribution"] for c in e["contributions"])
    # model_log_odds is XGBoost's own raw output (output_margin), computed independently of SHAP
    assert total == pytest.approx(e["model_log_odds"], abs=1e-4)
    assert e["additivity_error"] < 1e-4
    mags = [abs(c["contribution"]) for c in e["contributions"]]
    assert mags == sorted(mags, reverse=True)
    assert {c["feature"] for c in e["contributions"]} == set(F.FEATURE_COLUMNS)
    assert all(c["direction"] == ("increases_risk" if c["contribution"] > 0 else "decreases_risk") for c in e["contributions"])
    assert "not causal" in e["note"]


def test_model_responds_in_the_expected_direction_to_key_inputs(ml_client):
    """Sanity check of learned signal (not a performance target)."""
    p = lambda **kw: ml_client.post(f"{URL}/predict", json=BASE | kw).json()["denial_probability"]
    assert p(authorization_status="NOT_OBTAINED") > p(authorization_status="OBTAINED")
    assert p(submission_lag_days=150) > p(submission_lag_days=3)


@pytest.mark.parametrize("patch", [
    {"billed_amount_usd": -1}, {"billed_amount_usd": 0}, {"billed_amount_usd": 5_000_000},
    {"submission_lag_days": -1}, {"submission_lag_days": 9999}, {"authorization_status": "MAYBE"},
    {"hospital_id": "H99"}, {"payer_id": "P99"}, {"procedure_code": "PRC-0000"},
    {"patient_age_band": "200+"}, {"place_of_service": "Moon"}, {"billed_amount_usd": "abc"},
])
def test_invalid_inputs_return_422_with_error_envelope(ml_client, patch):
    r = ml_client.post(f"{URL}/predict", json=BASE | patch)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error" and r.json()["error"]["details"]


@pytest.mark.parametrize("leaky", ["claim_status", "denial_reason_code", "paid_amount_usd", "adjudication_date", "claim_id", "patient_id"])
def test_api_rejects_post_submission_or_identifier_fields(ml_client, leaky):
    r = ml_client.post(f"{URL}/predict", json=BASE | {leaky: "x"})
    assert r.status_code == 422 and any(d["field"] == leaky for d in r.json()["error"]["details"])


def test_missing_required_field_and_empty_body(ml_client):
    bad = {k: v for k, v in BASE.items() if k != "payer_id"}
    assert ml_client.post(f"{URL}/predict", json=bad).status_code == 422
    assert ml_client.post(f"{URL}/predict", json={}).status_code == 422
    assert ml_client.post(f"{URL}/predict", content=b"not json", headers={"Content-Type": "application/json"}).status_code == 422


def test_get_on_predict_is_405(ml_client):
    assert ml_client.get(f"{URL}/predict").status_code == 405


def test_model_and_metrics_endpoints(ml_client, trained):
    result, _ = trained
    info = ml_client.get(f"{URL}/model").json()
    assert info["model_version"] == result.version and info["primary_model"] == "xgboost"
    assert info["input_options"]["hospitals"] and info["splits"]["method"]
    assert "claim_id" in json.dumps(info["excluded_from_inputs"])
    m = ml_client.get(f"{URL}/metrics").json()
    assert set(m["models"]) == {"logistic_regression", "xgboost"}
    x = m["models"]["xgboost"]["test"]
    assert {"accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "confusion_matrix", "calibration"} <= set(x)
    assert m["importance"]["xgboost_gain"] and m["importance"]["permutation_pr_auc_drop_validation"]
    assert sum(r["importance"] for r in m["importance"]["xgboost_gain"]) == pytest.approx(1.0)


# --------------------------------------- missing model ---------------------------------------
def test_missing_model_returns_503_with_instructions(engine, tmp_path, monkeypatch):
    import app.ml.service as service
    from fastapi.testclient import TestClient
    from app.main import create_app
    monkeypatch.setattr(service, "get_settings", lambda: type("S", (), {"model_dir": str(tmp_path / "nothing")})())
    client = TestClient(create_app())
    for method, path in (("get", "/model"), ("get", "/metrics"), ("post", "/predict")):
        r = getattr(client, method)(URL + path, **({"json": BASE} if method == "post" else {}))
        assert r.status_code == 503, path
        err = r.json()["error"]
        assert err["code"] == "model_not_available" and "scripts.train_model" in err["message"]


def test_pointer_to_missing_version_returns_503(tmp_path, monkeypatch):
    import app.ml.service as service
    from fastapi.testclient import TestClient
    from app.main import create_app
    (tmp_path / "CURRENT").write_text("denial-risk-v1-deadbeef")
    monkeypatch.setattr(service, "get_settings", lambda: type("S", (), {"model_dir": str(tmp_path)})())
    r = TestClient(create_app()).get(f"{URL}/model")
    assert r.status_code == 503 and r.json()["error"]["code"] == "model_not_available"


# ------------------------------------ Phase 1 regression ------------------------------------
def test_phase1_endpoints_still_work_with_ml_routes_present(ml_client):
    assert ml_client.get("/health").json()["claims_in_database"] == 50_000
    assert ml_client.get("/api/v1/dashboard/summary").json()["denied_claims"] > 0
    assert ml_client.get("/api/v1/claims", params={"page_size": 5}).json()["total_items"] == 50_000
    assert ml_client.get("/api/v1/claims/CLM-0000001").status_code == 200
    assert ml_client.get("/api/v1/claims/CLM-9999999").status_code == 404


def test_cors_allows_post_from_frontend_origin_only(ml_client):
    h = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    assert ml_client.options(f"{URL}/predict", headers=h).status_code == 200
    assert ml_client.options(f"{URL}/predict", headers=h | {"Origin": "https://evil.example"}).status_code == 400
    assert ml_client.options(f"{URL}/predict", headers=h | {"Access-Control-Request-Method": "DELETE"}).status_code == 400
