import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rule_a", ROOT / "scripts" / "analyze_g3_screening_rule_a.py")
rule_a_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rule_a_module)


def _point(pid, filters, lr, stride=1):
    return {
        "id": pid, "convolution_filters": filters, "primary_channels": 16, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": stride, "convolution_kernel": 9,
        "routing_iterations": 3, "routing_gradient_mode": "full", "learning_rate": lr,
        "batch_size": 64,
    }  # fmt: skip


def _plan(rows):
    return {"jobs": [{"point_id": p, "dataset_id": d, "status": s, "best_validation_mcc": m} for p, d, s, m in rows]}


def test_scores_are_medians_and_failures_have_no_score():
    plan = _plan([("a", "d1", "completed", 0.8), ("a", "d2", "completed", 0.6), ("a", "d3", "completed", 0.7),
                  ("b", "d1", "completed", 0.9), ("b", "d2", "failed", None), ("b", "d3", "completed", 0.9)])
    assert rule_a_module.scores([plan]) == {"a": 0.7}


def test_equivalent_and_lean_sets_follow_rule_a():
    points = {f"p{i}": _point(f"p{i}", 64 * (i + 1), 1e-4 * (i + 1), stride=1 + i % 3) for i in range(12)}
    score = {f"p{i}": 0.80 + (0.001 if i < 10 else -0.05) for i in range(12)}
    parameters = {f"p{i}": 1000 * (i + 1) for i in range(12)}
    result = rule_a_module.rule_a(points, score, parameters)
    assert result["equivalent_set"] == [f"p{i}" for i in range(10)]
    assert result["lean_set"] == [f"p{i}" for i in range(8)]  # median 5,500 keeps 5; minimum is 8
    assert result["frozen_space"]["convolution_filters"] == [64, 512]
    assert result["frozen_space"]["learning_rate"] == pytest.approx([1e-4, 1e-3])
    assert result["frozen_space"]["primary_stride"] == [1, 2, 3]
    assert result["fixed_axes"] == ["batch_size", "convolution_kernel", "primary_channels", "primary_dim",
                                    "primary_kernel", "routing_gradient_mode", "routing_iterations"]


def test_small_equivalent_set_is_kept_whole():
    points = {p: _point(p, 64, 1e-4) for p in ("a", "b", "c")}
    result = rule_a_module.rule_a(points, {"a": 0.85, "b": 0.845, "c": 0.80}, {"a": 3, "b": 1, "c": 2})
    assert result["equivalent_set"] == ["b", "a"]
    assert result["lean_set"] == ["b", "a"]
