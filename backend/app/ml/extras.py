"""Evaluation extras computed from a SAVED model artifact (no retraining, no tuning):

* ROC and precision-recall curves on the held-out TEST period, for both models
* Global SHAP importance and beeswarm data for the XGBoost model on a seeded sample of the test period

The test split is rebuilt deterministically from the database with the training configuration stored in
metadata.json. Nothing here changes a model, a threshold or a calibration; it only reads predictions.
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import precision_recall_curve, roc_auc_score, roc_curve
from sqlalchemy.engine import Engine

from app.ml import explain
from app.ml.features import FEATURE_COLUMNS, FEATURE_LABELS, NUMERIC, chronological_split, load_labeled_claims, xy

CURVES_FILE = "evaluation_curves.json"
SHAP_FILE = "shap_global.json"
SHAP_SAMPLE_SIZE = 600
SHAP_SEED = 42
MAX_CURVE_POINTS = 200


def _thin(*arrays: np.ndarray, limit: int = MAX_CURVE_POINTS) -> list[list[float]]:
    """Keep at most `limit` evenly spaced points, always including the first and last."""
    n = len(arrays[0])
    idx = np.unique(np.linspace(0, n - 1, min(n, limit)).astype(int))
    return [[round(float(a[i]), 5) for i in idx] for a in arrays]


def build_extras(engine: Engine, model_dir: Path, sample_size: int = SHAP_SAMPLE_SIZE, seed: int = SHAP_SEED) -> dict:
    model_dir = Path(model_dir)
    meta = json.loads((model_dir / "metadata.json").read_text(encoding="utf-8"))
    metrics = json.loads((model_dir / "metrics.json").read_text(encoding="utf-8"))
    models = joblib.load(model_dir / meta["artifact"]["file"])
    cfg = meta["config"]

    sp = chronological_split(load_labeled_claims(engine), cfg["train_frac"], cfg["val_frac"])
    X, y = xy(sp.test)
    prevalence = float(y.mean())

    curves: dict = {"split": "test (held-out later period)", "n": int(len(y)), "positives": int(y.sum()),
                    "no_skill": {"roc_auc": 0.5, "pr_precision": prevalence}, "models": {}}
    for name in ("logistic_regression", "xgboost"):
        p = models[name].predict_proba(X)
        fpr, tpr, _ = roc_curve(y, p)
        prec, rec, _ = precision_recall_curve(y, p)
        stored = metrics["models"][name]["test"]["roc_auc"]
        # consistency: curves must be built from the same predictions that produced the reported metric
        assert abs(roc_auc_score(y, p) - stored) < 1e-9, f"{name}: curve inputs differ from stored metrics"
        fpr_t, tpr_t = _thin(fpr, tpr)
        rec_t, prec_t = _thin(rec[::-1], prec[::-1])
        curves["models"][name] = {"roc": {"fpr": fpr_t, "tpr": tpr_t}, "pr": {"recall": rec_t, "precision": prec_t},
                                  "roc_auc": stored, "pr_auc": metrics["models"][name]["test"]["pr_auc"]}
    curves["consistency_check"] = "ROC-AUC recomputed from these predictions equals metrics.json for both models"

    # ---- global SHAP on a reproducible random sample of the held-out test period ----
    sample = sp.test.sample(n=min(sample_size, len(sp.test)), random_state=seed).sort_values("claim_id")
    Xs = sample[FEATURE_COLUMNS]
    ex = explain.explain_rows(models["xgboost"].pipeline, Xs)
    contribs = ex["contributions"]
    mean_abs = np.abs(contribs).mean(axis=0)
    order = np.argsort(-mean_abs)
    feats = []
    beeswarm = {}
    for j in order:
        f = FEATURE_COLUMNS[j]
        col = Xs[f]
        if f in NUMERIC:
            ranks = col.rank(pct=True).to_numpy()
            pts = [[round(float(contribs[i, j]), 4), round(float(ranks[i]), 3), round(float(col.iloc[i]), 3)] for i in range(len(Xs))]
        else:
            pts = [[round(float(contribs[i, j]), 4), None, str(col.iloc[i])] for i in range(len(Xs))]
        feats.append({"feature": f, "label": FEATURE_LABELS[f], "mean_abs_shap": float(mean_abs[j]),
                      "is_numeric": f in NUMERIC})
        beeswarm[f] = pts
    shap_global = {
        "method": "TreeSHAP (exact) for the XGBoost model, one-hot columns summed per original feature",
        "units": "log-odds, before probability calibration",
        "population": "held-out TEST period (never used for training, threshold or calibration)",
        "sample_size": int(len(Xs)), "population_size": int(len(sp.test)), "seed": seed,
        "additivity_max_abs_error": float(ex["additivity_error"].max()),
        "additivity_note": "max |base + sum(contributions) - independently computed raw model output| over the sample",
        "features": feats, "beeswarm": beeswarm,
        "note": "Mean absolute SHAP is a different measure from XGBoost gain or permutation importance. It averages how far "
                "each feature moves individual predictions. These are model associations, not causal effects.",
    }
    (model_dir / CURVES_FILE).write_text(json.dumps(curves), encoding="utf-8")
    (model_dir / SHAP_FILE).write_text(json.dumps(shap_global), encoding="utf-8")
    return {"curves": curves, "shap_global": shap_global}
