"""Collapse flag of the G3 final training-row check (R-440)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "check", ROOT / "scripts/check_g3_final_training_predictions.py"
)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_a_one_class_model_is_flagged_constant():
    constant = check.summarize([0, 1, 1, 0], [0, 0, 0, 0])
    assert constant["constant"] and constant["training_mcc"] == 0.0
    fitted = check.summarize([0, 1, 1, 0], [0, 1, 1, 0])
    assert (
        not fitted["constant"]
        and fitted["training_mcc"] == 1.0
        and fitted["predicted_positive_fraction"] == 0.5
    )
