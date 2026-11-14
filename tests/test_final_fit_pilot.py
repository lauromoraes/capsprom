import csv
import hashlib
import json
import random
from pathlib import Path

import pytest
import yaml

from capsprom.final_fit_pilot import (
    PilotRow,
    check_pilot_release,
    decide,
    grouped_holdout,
    prepare_pilot_plan,
    read_training_rows,
    run_pilot_queue,
    score_metrics,
)

DATASET = "fixture-prokaryotic"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _records(path: Path) -> None:
    rng = random.Random(7)
    path.parent.mkdir(parents=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["record_id", "record_index", "source_class", "label", "sequence", "group", "partition"])
        index = 0
        for partition in ["test", "train:0", "train:1", "train:2", "train:3", "train:4"]:
            for label in (0, 1):
                for _ in range(6):
                    motif = "TATAAT" if label else "GCGCGC"
                    sequence = "".join(rng.choice("ACGT") for _ in range(75)) + motif
                    writer.writerow([f"r{index}", index, "x", label, sequence, f"g{index // 2}", partition])
                    index += 1


def _setup(tmp_path: Path, gate: bool = False) -> tuple[Path, Path]:
    root = tmp_path
    (root / "configs").mkdir()
    _records(root / "builds" / DATASET / "records.csv")
    (root / "configs/build.yaml").write_text(yaml.safe_dump({"output_root": "builds"}), encoding="utf-8")
    (root / "configs/training.yaml").write_text(yaml.safe_dump({"training": {"established": {
        "maximum_epochs": 2, "patience": 1,
        "g1_cnnprom": {"batch_size": 16, "learning_rate": 0.001, "learning_rate_schedule": "fixed"}}}}),
        encoding="utf-8")
    reference = root / "configs/capsprom.yaml"
    reference.write_text(yaml.safe_dump({
        "model": {"architecture": {"convolution_filters": 8, "convolution_kernel": 9, "primary_channels": 4,
                                   "primary_dim": 4, "primary_kernel": 9, "primary_stride": 2,
                                   "output_capsules": 2, "output_dim": 4, "routing_iterations": 1,
                                   "routing_mode": "dynamic", "routing_gradient_mode": "final_iteration",
                                   "decoder_mode": "disabled"}},
        "training": {"batch_size": 16, "learning_rate": 0.001, "learning_rate_schedule": "fixed",
                     "reconstruction_weight": 0.0}}), encoding="utf-8")
    config = root / "configs/pilot.yaml"
    config.write_text(yaml.safe_dump({
        "inputs": {"training_contract": "configs/training.yaml"},
        "design": {
            "datasets": [{"dataset_id": DATASET, "build": "configs/build.yaml"}],
            "models": {"capsprom": {"configuration": "configs/capsprom.yaml", "sha256": _sha(reference)},
                       "cnnprom": {}},
            "host": {"device": "cpu"},
            "proposed": {"seeds": [42], "holdout_fractions": [0.2]},
        },
        "decision": {"proposed": {"delta_mcc": 0.01}},
        "execution_gates": {"owner_design_approval": True, "training_enabled": gate},
    }), encoding="utf-8")
    return root, config


def test_read_training_rows_drops_test_rows(tmp_path: Path) -> None:
    root, _ = _setup(tmp_path)
    rows = read_training_rows(root / "builds" / DATASET / "records.csv")
    assert len(rows) == 60 and {row.fold for row in rows} == {0, 1, 2, 3, 4}
    assert all(int(row.record_id[1:]) >= 12 for row in rows)


def test_grouped_holdout_keeps_groups_whole_and_is_seeded() -> None:
    rows = [PilotRow(f"r{i}", "A" * 81, i % 2, f"g{i // 4}", 0) for i in range(40)]
    held = grouped_holdout(rows, 0.2, 3)
    assert held == grouped_holdout(rows, 0.2, 3)
    groups = {row.group for row in rows if row.record_id in held}
    assert held == {row.record_id for row in rows if row.group in groups}
    assert 0 < len(held) < 40
    with pytest.raises(ValueError):
        grouped_holdout(rows, 1.0, 3)


def test_score_metrics_breaks_exact_ties_to_class_zero() -> None:
    metrics = score_metrics([0, 1, 0, 1], [0.5, 0.9, 0.1, 0.5])
    assert metrics["mcc"] == pytest.approx(0.5773502691896258)
    assert set(metrics) == {"mcc", "auprc", "brier", "calibration_slope"}


def test_run_is_blocked_without_gate_or_release(tmp_path: Path) -> None:
    root, config = _setup(tmp_path)
    output = root / "out"
    prepare_pilot_plan(config, root, output)
    with pytest.raises(ValueError, match="blocked"):
        run_pilot_queue(config, root, output, limit=1)
    release = root / "release.yaml"
    release.write_text(yaml.safe_dump({"scope": {"pilot_config_sha256": "other"},
                                       "execution_gates": {"training_enabled": True}}), encoding="utf-8")
    with pytest.raises(ValueError, match="different"):
        check_pilot_release(release, _sha(config))


def test_unit_runs_all_strategies_resumes_and_decides(tmp_path: Path) -> None:
    root, config = _setup(tmp_path, gate=True)
    output = root / "out"
    plan = prepare_pilot_plan(config, root, output)
    assert len(plan["units"]) == 10
    with pytest.raises(FileExistsError):
        prepare_pilot_plan(config, root, output)
    ran = run_pilot_queue(config, root, output, limit=2)
    state = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    done = [u for u in state["units"] if u["key"] in ran]
    for unit in done:
        assert all(job["status"] == "completed" for job in unit["jobs"].values())
        assert set(unit["jobs"]["score"]["metrics"]) == {"A", "B0.20", "C"}
        assert 1 <= unit["jobs"]["A"]["selected_epoch"] <= 2
        scored = (output / "units" / unit["key"] / "block_scores.csv").read_text(encoding="utf-8")
        assert all(f"r{i}," not in scored for i in range(12))
    assert run_pilot_queue(config, root, output, limit=0) == []
    summary = decide(state, yaml.safe_load(config.read_text(encoding="utf-8")))
    assert summary["decision"] in {"A", "B0.20", "C"}
