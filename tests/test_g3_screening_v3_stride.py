import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stride", ROOT / "scripts" / "analyze_g3_screening_v3_stride.py")
stride = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stride)


def test_readout_applies_the_median_threshold():
    datasets = ["cdbprom-a", "ipro-b", "cnnprom-c"]
    v3, earlier = {}, {}
    for d in datasets:
        v3[("s1", d)] = earlier[("s1", d)] = 0.80
        v3[("s1-stride2", d)] = 0.795  # -0.005: joins
        v3[("s1-stride3", d)] = 0.78  # -0.02: does not join
    result = stride.readout(v3, earlier, ["s1"], [1, 2, 3])
    assert result["controls"] == {"pairs": 3, "identical": 3, "max_abs_difference": 0.0}
    assert result["strides"][2]["joins"] and not result["strides"][3]["joins"]
    assert result["frozen_stride_values"] == [1, 2]
    assert result["strides"][3]["reported_not_used_to_choose"]["positive"] == 0


def test_failed_jobs_are_refused():
    plan = {"jobs": [{"point_id": "a", "dataset_id": "d", "status": "failed", "best_validation_mcc": None}]}
    with pytest.raises(ValueError):
        stride.mcc_table(plan)


def test_sign_test():
    assert stride.sign_test([1, -1]) == 1.0
    assert stride.sign_test([-1] * 10) == pytest.approx(2 / 1024)
