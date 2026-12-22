"""Model loading and inference for BOTH trained models.

Loads lazily; a missing/corrupt artifact yields a clear 503, not a crash. Designed so that future agent tools
(predict_denial_risk, compare_model_predictions, get_prediction_explanation) can call these methods directly.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.config import get_settings
from app.errors import ApiError
from app.ml import explain
from app.ml.extras import CURVES_FILE, SHAP_FILE
from app.ml.features import BASE_INPUTS, FEATURE_COLUMNS, FEATURE_LABELS, engineer
from app.ml.model import RiskModel, logit  # noqa: F401  (RiskModel import lets joblib unpickle)

TRAIN_HINT = "Train a model with: python -m scripts.train_model (from the backend folder)."
EXTRAS_HINT = "Build them with: python -m scripts.build_eval_extras (from the backend folder)."
MODEL_LABELS = {"xgboost": "XGBoost", "logistic_regression": "Logistic Regression"}
MODEL_ORDER = ("logistic_regression", "xgboost")
_CACHE: dict[str, "ModelService"] = {}

EXPLANATION_NOTE = (
    "Contributions are SHAP values in log-odds, measured BEFORE probability calibration. They are not percentage-point "
    "changes in the predicted probability. They describe how this model, trained on synthetic data, moved this one "
    "prediction away from its average. They are associations, not causal effects, and related features (for example "
    "procedure and service category) share credit."
)


class ModelService:
    def __init__(self, version_dir: Path):
        self.dir = version_dir
        try:
            self.metadata = json.loads((version_dir / "metadata.json").read_text(encoding="utf-8"))
            self.metrics = json.loads((version_dir / "metrics.json").read_text(encoding="utf-8"))
            blob = (version_dir / self.metadata["artifact"]["file"]).read_bytes()
            if hashlib.sha256(blob).hexdigest() != self.metadata["artifact"]["sha256"]:
                raise ValueError("model.joblib checksum does not match metadata.json")
            loaded = joblib.load(version_dir / self.metadata["artifact"]["file"])
            self.models: dict[str, RiskModel] = {n: loaded[n] for n in MODEL_ORDER}
        except ApiError:
            raise
        except Exception as e:  # corrupt / incompatible artifact
            raise ApiError(503, "model_artifact_invalid", f"The model artifact could not be loaded ({e}). {TRAIN_HINT}")
        self.model: RiskModel = self.models["xgboost"]       # primary / serving model
        self.version = self.metadata["model_version"]
        base_rate = self.metadata["training_denial_rate"]
        self.thresholds = {n: float(self.metrics["models"][n]["decision_threshold"]) for n in MODEL_ORDER}
        self.bands = {n: {"low_below": round(min(base_rate, t), 4), "high_at_or_above": round(t, 4),
                          "definition": self.metadata["risk_bands"]["definition"]} for n, t in self.thresholds.items()}
        self.thr, self.bands_primary = self.thresholds["xgboost"], self.bands["xgboost"]
        lk = self.metadata["lookups"]
        self.payers, self.procs, self.hosp = lk["payers"], lk["procedures"], lk["hospitals"]
        self.opts = self.metadata["input_options"]

    # ------------------------------ input handling ------------------------------
    def validate(self, r: dict) -> None:
        problems = []

        def check(field, allowed, label):
            if r[field] not in allowed:
                problems.append({"field": field, "message": f"Unknown {label} '{r[field]}'. Allowed: {', '.join(sorted(allowed))}"})
        check("hospital_id", self.hosp, "hospital_id")
        check("payer_id", self.payers, "payer_id")
        check("procedure_code", self.procs, "procedure_code")
        check("patient_age_band", self.opts["patient_age_bands"], "patient_age_band")
        check("place_of_service", self.opts["places_of_service"], "place_of_service")
        if problems:
            raise ApiError(422, "validation_error", "Request validation failed.", problems)

    def frame(self, r: dict) -> pd.DataFrame:
        payer, proc = self.payers[r["payer_id"]], self.procs[r["procedure_code"]]
        row = {k: r[k] for k in BASE_INPUTS} | {
            "service_category": proc["service_category"], "requires_authorization": int(proc["requires_authorization"]),
            "payer_type": payer["payer_type"], "timely_filing_days": payer["timely_filing_days"]}
        row["authorization_status"] = str(getattr(row["authorization_status"], "value", row["authorization_status"]))
        return engineer(pd.DataFrame([row]))[FEATURE_COLUMNS]

    _frame = frame  # backwards-compatible name used by tests

    def risk_level(self, p: float, model: str = "xgboost") -> str:
        b = self.bands[model]
        if p >= b["high_at_or_above"]:
            return "HIGH"
        return "MEDIUM" if p >= b["low_below"] else "LOW"

    # ------------------------------ inference ------------------------------
    def _explain(self, X: pd.DataFrame) -> tuple[dict, float]:
        t0 = time.perf_counter()
        ex = explain.explain_rows(self.model.pipeline, X)
        ms = (time.perf_counter() - t0) * 1000
        contribs = ex["contributions"][0]
        items = [{"feature": f, "label": FEATURE_LABELS[f], "value": _py(X.iloc[0][f]), "contribution": float(contribs[i]),
                  "direction": "increases_risk" if contribs[i] > 0 else "decreases_risk"}
                 for i, f in enumerate(FEATURE_COLUMNS)]
        items.sort(key=lambda d: -abs(d["contribution"]))
        return {
            "method": "TreeSHAP (exact, from the XGBoost model)", "units": "log-odds, before calibration",
            "base_value_log_odds": float(ex["base"][0]), "sum_of_contributions": float(contribs.sum()),
            "model_log_odds": float(ex["margin"][0]),                      # independent raw model output
            "additivity_error": float(ex["additivity_error"][0]),
            "contributions": items, "note": EXPLANATION_NOTE,
        }, ms

    def score_model(self, name: str, X: pd.DataFrame, with_explanation: bool = False) -> dict:
        model = self.models[name]
        t0 = time.perf_counter()
        raw, cal = model.score(X)
        latency = (time.perf_counter() - t0) * 1000
        p = float(cal[0])
        out = {
            "model_name": name, "model_label": MODEL_LABELS[name], "model_version": self.version,
            "probability": p, "risk_level": self.risk_level(p, name), "decision_threshold": self.thresholds[name],
            "risk_bands": self.bands[name], "latency_ms": round(latency, 3),
            "raw_log_odds": float(logit(raw)[0]) if name == "logistic_regression" else float(explain.raw_margin(model.pipeline, X)[0]),
            "explanation": None, "explanation_ms": None,
        }
        if with_explanation and name == "xgboost":
            out["explanation"], ms = self._explain(X)
            out["explanation_ms"] = round(ms, 3)
        return out

    def compare(self, r: dict) -> dict:
        """Run BOTH models on the same validated input. Pure: stores nothing."""
        self.validate(r)
        X = self.frame(r)
        results = [self.score_model(n, X, with_explanation=True) for n in MODEL_ORDER]
        lr, xg = results
        return {
            "input": {k: _plain(r[k]) for k in BASE_INPUTS}, "results": results,
            "difference": {
                "xgboost_minus_logistic_probability": xg["probability"] - lr["probability"],
                "absolute_points": abs(xg["probability"] - lr["probability"]) * 100,
                "risk_levels_agree": xg["risk_level"] == lr["risk_level"],
            },
            "disclaimer": self.metadata["disclaimer"],
        }

    def predict(self, r: dict) -> dict:
        """XGBoost-only prediction (the serving model). Kept for the original /predict endpoint."""
        self.validate(r)
        X = self.frame(r)
        res = self.score_model("xgboost", X, with_explanation=True)
        return {
            "denial_probability": res["probability"], "risk_level": res["risk_level"],
            "decision_threshold": res["decision_threshold"], "risk_bands": res["risk_bands"],
            "model_version": self.version, "model_name": "xgboost", "explanation": res["explanation"],
            "disclaimer": self.metadata["disclaimer"],
        }

    # ------------------------------ artifacts ------------------------------
    def _extra(self, filename: str) -> dict:
        path = self.dir / filename
        if not path.is_file():
            raise ApiError(503, "evaluation_artifact_missing", f"{filename} has not been built for model {self.version}. {EXTRAS_HINT}")
        return json.loads(path.read_text(encoding="utf-8"))

    def curves(self) -> dict:
        return self._extra(CURVES_FILE) | {"model_version": self.version}

    def shap_global(self) -> dict:
        return self._extra(SHAP_FILE) | {"model_version": self.version}


def _plain(v):
    return getattr(v, "value", v)


def _py(v):
    if hasattr(v, "item"):
        v = v.item()
    return round(v, 4) if isinstance(v, float) and math.isfinite(v) else v


def get_model_service() -> ModelService:
    """FastAPI dependency. Caches a loaded model; re-reads CURRENT so retraining needs no restart."""
    root = Path(get_settings().model_dir)
    pointer = root / "CURRENT"
    if not pointer.is_file():
        raise ApiError(503, "model_not_available", f"No trained model found in {root}. {TRAIN_HINT}")
    version = pointer.read_text(encoding="utf-8").strip()
    vdir = root / version
    if not (vdir / "metadata.json").is_file():
        raise ApiError(503, "model_not_available", f"Model '{version}' is missing its files. {TRAIN_HINT}")
    key = f"{root}|{version}"
    if key not in _CACHE:
        _CACHE.clear()
        _CACHE[key] = ModelService(vdir)
    return _CACHE[key]
