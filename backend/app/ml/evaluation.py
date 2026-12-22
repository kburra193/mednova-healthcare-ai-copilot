"""Metric computation. Everything here is measured from predictions; nothing is hard-coded."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import (
    accuracy_score, average_precision_score, brier_score_loss, confusion_matrix, f1_score,
    precision_recall_curve, precision_score, recall_score, roc_auc_score,
)


def select_threshold_max_f1(y: np.ndarray, p: np.ndarray) -> float:
    """Decision threshold chosen on VALIDATION data only: the one maximising F1 for the DENIED class."""
    precision, recall, thresholds = precision_recall_curve(y, p)
    f1 = 2 * precision[:-1] * recall[:-1] / np.clip(precision[:-1] + recall[:-1], 1e-12, None)
    return float(thresholds[int(np.argmax(f1))])


def at_threshold(y: np.ndarray, p: np.ndarray, thr: float) -> dict:
    pred = (p >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "threshold": round(float(thr), 4),
        "accuracy": float(accuracy_score(y, pred)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "flagged_share": float(pred.mean()),
    }


def calibration_bins(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> tuple[list[dict], float]:
    """Equal-width reliability bins and expected calibration error (ECE)."""
    edges = np.linspace(0, 1, n_bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, n_bins - 1)
    bins, ece = [], 0.0
    for b in range(n_bins):
        m = idx == b
        if not m.any():
            continue
        mean_p, obs = float(p[m].mean()), float(y[m].mean())
        ece += m.mean() * abs(mean_p - obs)
        bins.append({"mean_predicted": mean_p, "observed_rate": obs, "count": int(m.sum())})
    return bins, float(ece)


def evaluate(y: np.ndarray, p_cal: np.ndarray, p_raw: np.ndarray, thr: float) -> dict:
    bins, ece = calibration_bins(y, p_cal)
    return {
        "n": int(len(y)), "positives": int(y.sum()), "prevalence": float(y.mean()),
        **at_threshold(y, p_cal, thr),
        "roc_auc": float(roc_auc_score(y, p_cal)),
        "pr_auc": float(average_precision_score(y, p_cal)),
        "no_skill_pr_auc": float(y.mean()),
        "calibration": {
            "brier_calibrated": float(brier_score_loss(y, p_cal)),
            "brier_raw": float(brier_score_loss(y, p_raw)),
            "ece_calibrated": ece,
            "bins": bins,
        },
    }


def threshold_sweep(y: np.ndarray, p: np.ndarray, thresholds=(0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6)) -> list[dict]:
    out = []
    for t in thresholds:
        r = at_threshold(y, p, t)
        out.append({k: r[k] for k in ("threshold", "precision", "recall", "f1", "flagged_share")}
                   | {"false_positives": r["confusion_matrix"]["fp"], "false_negatives": r["confusion_matrix"]["fn"]})
    return out
