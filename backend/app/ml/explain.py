"""Explainability for the XGBoost model.

* Global importance: how much each ORIGINAL feature matters to the model overall
  (XGBoost total gain, and permutation importance on validation data).
* Local explanation: exact TreeSHAP contributions for ONE prediction, computed with XGBoost's
  built-in `pred_contribs` (identical to shap.TreeExplainer values; verified once at development time).
  One-hot columns are summed back to their original feature.

These describe what the MODEL does. They are associations learned from synthetic data, not causes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline

from app.ml.features import CATEGORICAL, FEATURE_COLUMNS, NUMERIC


def column_to_feature(prep) -> list[str]:
    """Map each transformed column index to its original feature name (OneHot order = CATEGORICAL then NUMERIC)."""
    enc = prep.named_transformers_["cat"]
    mapping: list[str] = []
    for feat, cats in zip(CATEGORICAL, enc.categories_):
        mapping += [feat] * len(cats)
    mapping += NUMERIC
    return mapping


def _booster_and_iters(pipeline: Pipeline):
    clf = pipeline.named_steps["clf"]
    best = getattr(clf, "best_iteration", None)
    rng = (0, int(best) + 1) if best is not None else (0, 0)
    return clf.get_booster(), rng


def local_contributions(pipeline: Pipeline, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Return (per-original-feature contributions [n, n_features] in log-odds, base value [n])."""
    prep = pipeline.named_steps["prep"]
    Xt = prep.transform(X[FEATURE_COLUMNS])
    booster, rng = _booster_and_iters(pipeline)
    contribs = booster.predict(xgb.DMatrix(Xt), pred_contribs=True, iteration_range=rng)
    mapping = column_to_feature(prep)
    grouped = np.zeros((len(X), len(FEATURE_COLUMNS)))
    for j, feat in enumerate(mapping):
        grouped[:, FEATURE_COLUMNS.index(feat)] += contribs[:, j]
    return grouped, contribs[:, -1]


def gain_importance(pipeline: Pipeline) -> list[dict]:
    prep = pipeline.named_steps["prep"]
    booster, _ = _booster_and_iters(pipeline)
    mapping = column_to_feature(prep)
    scores = booster.get_score(importance_type="total_gain")
    agg = {f: 0.0 for f in FEATURE_COLUMNS}
    for key, val in scores.items():            # keys look like "f12"
        agg[mapping[int(key[1:])]] += val
    total = sum(agg.values()) or 1.0
    rows = [{"feature": f, "importance": v / total} for f, v in agg.items()]
    return sorted(rows, key=lambda r: -r["importance"])


def permutation_importance(predict_proba, X: pd.DataFrame, y: np.ndarray, seed: int, repeats: int = 3) -> list[dict]:
    """Drop in PR-AUC when one feature's values are shuffled (model-agnostic, on held-out validation data)."""
    rng = np.random.default_rng(seed)
    base = average_precision_score(y, predict_proba(X))
    rows = []
    for feat in FEATURE_COLUMNS:
        drops = []
        for _ in range(repeats):
            Xp = X.copy()
            Xp[feat] = rng.permutation(Xp[feat].to_numpy())
            drops.append(base - average_precision_score(y, predict_proba(Xp)))
        rows.append({"feature": feat, "importance": float(np.mean(drops)), "std": float(np.std(drops))})
    return sorted(rows, key=lambda r: -r["importance"])


def raw_margin(pipeline: Pipeline, X: pd.DataFrame) -> np.ndarray:
    """The XGBoost model's raw output (log-odds, before calibration), computed INDEPENDENTLY of the SHAP values.

    Used to verify SHAP additivity: base value + sum(contributions) must equal this number.
    """
    prep = pipeline.named_steps["prep"]
    booster, rng = _booster_and_iters(pipeline)
    return booster.predict(xgb.DMatrix(prep.transform(X[FEATURE_COLUMNS])), output_margin=True, iteration_range=rng)


def explain_rows(pipeline: Pipeline, X: pd.DataFrame) -> dict:
    """SHAP contributions grouped per original feature, with an independent additivity check."""
    contribs, base = local_contributions(pipeline, X)
    margin = raw_margin(pipeline, X)
    err = np.abs(base + contribs.sum(axis=1) - margin)
    return {"contributions": contribs, "base": base, "margin": margin, "additivity_error": err}
