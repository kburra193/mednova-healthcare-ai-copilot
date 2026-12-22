"""Train the pre-submission denial-risk models and write a versioned local artifact.

Usage (from backend/):  python -m scripts.train_model [--seed 42] [--out models] [--fast]
Requires an initialised database (python -m scripts.init_db).
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import inspect

from app.config import get_settings
from app.database import make_engine
from app.ml.training import TrainConfig, train


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None, help="artifact root (default: backend/models)")
    ap.add_argument("--fast", action="store_true", help="smaller hyper-parameter search")
    a = ap.parse_args()

    s = get_settings()
    engine = make_engine(s.database_url)
    if not inspect(engine).has_table("claim_features") and "claim_features" not in inspect(engine).get_view_names():
        print("Database not initialised. Run: python -m scripts.init_db --reset")
        return 1
    out = Path(a.out) if a.out else Path(s.model_dir)
    r = train(engine, out, TrainConfig(seed=a.seed, fast=a.fast))

    sp = r.metrics["split"]
    print(f"Model version : {r.version}\nArtifact dir  : {r.model_dir}")
    print(f"Rows  train/val/test : {sp['train']['rows']:,} / {sp['validation']['rows']:,} / {sp['test']['rows']:,}"
          f"  (validation from {sp['validation_starts']}, test from {sp['test_starts']})")
    print(f"{'model':22}{'split':6}{'thr':>6}{'prec':>7}{'recall':>8}{'F1':>7}{'ROC-AUC':>9}{'PR-AUC':>8}")
    for name, m in r.metrics["models"].items():
        for split in ("validation", "test"):
            x = m[split]
            print(f"{name:22}{split[:4]:6}{x['threshold']:6.2f}{x['precision']:7.3f}{x['recall']:8.3f}{x['f1']:7.3f}{x['roc_auc']:9.3f}{x['pr_auc']:8.3f}")
    print("No-skill PR-AUC (test prevalence): %.3f" % r.metrics["models"]["xgboost"]["test"]["prevalence"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
