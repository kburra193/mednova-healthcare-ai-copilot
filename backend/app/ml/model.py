"""Model wrapper: fitted preprocessing + classifier + probability calibrator.

Kept in its own module so joblib can unpickle it (class path `app.ml.model.RiskModel`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.ml.features import CATEGORICAL, FEATURE_COLUMNS, NUMERIC


def make_preprocessor(scale_numeric: bool) -> ColumnTransformer:
    """One-hot encode categoricals (unknown categories -> all zeros); optionally standardise numerics."""
    return ColumnTransformer(
        [("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
         ("num", StandardScaler() if scale_numeric else "passthrough", NUMERIC)],
        verbose_feature_names_out=True,
    )


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class RiskModel:
    """`pipeline` = fitted (preprocessor -> classifier). `calibrator` maps raw scores to probabilities.

    Training uses class weighting for imbalance, which inflates raw probabilities; the Platt
    calibrator (fit on the VALIDATION set only) restores meaningful probabilities.
    """

    def __init__(self, name: str, pipeline: Pipeline):
        self.name = name
        self.pipeline = pipeline
        self.calibrator: LogisticRegression | None = None

    def raw_proba(self, X: pd.DataFrame) -> np.ndarray:
        return self.pipeline.predict_proba(X[FEATURE_COLUMNS])[:, 1]

    def fit_calibrator(self, X_val: pd.DataFrame, y_val: np.ndarray) -> "RiskModel":
        self.calibrator = LogisticRegression(alpha=1e-6, max_iter=1000)  # effectively unregularised Platt scaling
        self.calibrator.fit(logit(self.raw_proba(X_val)).reshape(-1, 1), y_val)
        return self

    def score(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """One pass: (raw scores, calibrated probabilities)."""
        raw = self.raw_proba(X)
        cal = raw if self.calibrator is None else self.calibrator.predict_proba(logit(raw).reshape(-1, 1))[:, 1]
        return raw, cal

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        raw = self.raw_proba(X)
        if self.calibrator is None:
            return raw
        return self.calibrator.predict_proba(logit(raw).reshape(-1, 1))[:, 1]
