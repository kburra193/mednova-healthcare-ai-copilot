"""Build ROC/PR curves and global SHAP for the CURRENT saved model (no retraining).

Usage (from backend/):  python -m scripts.build_eval_extras
"""
import sys
from pathlib import Path

from app.config import get_settings
from app.database import make_engine
from app.ml.extras import build_extras


def main() -> int:
    s = get_settings()
    root = Path(s.model_dir)
    if not (root / "CURRENT").is_file():
        print("No trained model. Run: python -m scripts.train_model")
        return 1
    version = (root / "CURRENT").read_text(encoding="utf-8").strip()
    out = build_extras(make_engine(s.database_url), root / version)
    g = out["shap_global"]
    print(f"Model {version}: wrote evaluation_curves.json and shap_global.json")
    print(f"SHAP sample {g['sample_size']:,} of {g['population_size']:,} test claims; additivity error {g['additivity_max_abs_error']:.2e}")
    print("Top features by mean |SHAP|:", ", ".join(f"{f['label']} ({f['mean_abs_shap']:.3f})" for f in g["features"][:4]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
