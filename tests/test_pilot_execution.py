import csv
import gzip
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom.data.loading import sha256_file
from capsprom.data.pilot_panels import native_records, write_condition
from capsprom.pilot_classical import open_gate, prepare_classical_plan, run_classical_stage
from capsprom.pilot_inference import (
    mcc_at_balanced_prevalence,
    run_panel_inference,
    specificity_gap_samples,
    summarize_panels,
)

METRICS = ["matthews_corrcoef", "roc_auc", "specificity", "recall"]
DATASET = "fixture.native"


def _sequence(index: int, label: int) -> str:
    bases = "GC" if label else "AT"
    return "".join(("ACGT"[(index * 7 + i * i) % 4] if i % 3 else bases[(index + i) % 2]) for i in range(81))


def _rows() -> list[dict[str, str]]:
    partitions = [f"train:{fold}" for fold in range(5) for _ in range(4)] + ["test"] * 4
    return [
        {
            "record_id": f"r{index}-{label}",
            "sequence": _sequence(index, label),
            "label": str(label),
            "group": f"g{index}",
            "partition": partition,
        }
        for index, partition in enumerate(partitions)
        for label in (1, 0)
    ]


def _contract(tmp_path: Path) -> Path:
    write_condition(native_records(_rows()), tmp_path / "data" / "native", DATASET)
    gc_only = {
        "combination_mode": "concatenate",
        "blocks": [{"name": "gc", "encoding": "gc_content_skew", "include_global": True, "include_skew": False}],
    }
    config = tmp_path / "configs" / "classical.yaml"
    config.parent.mkdir()
    config.write_text(
        yaml.safe_dump(
            {
                "protocol": {
                    "name": "fixture",
                    "folds": 5,
                    "conditions": {"native": {"dataset_id": DATASET, "dataset_root": "data/native"}},
                },
                "models": {
                    "gc_only_reference": {
                        "estimator": "logistic_regression",
                        "features": gc_only,
                        "hyperparameters": {"solver": "lbfgs", "C": 1.0e12, "class_weight": "balanced"},
                        "seeds": [42],
                    }
                },
                "metrics": METRICS,
                "tracking": {
                    "tracking_uri": f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}",
                    "experiment_name": "fixture-classical",
                },
                "execution_gates": {"inner_folds_enabled": False, "final_fits_enabled": False},
            }
        ),
        encoding="utf-8",
    )
    return config


def _release(path: Path, contract: Path, **gates: bool) -> Path:
    path.write_text(
        yaml.safe_dump(
            {
                "scope": {"execution_contract_sha256": sha256_file(contract)},
                "execution_gates": gates,
            }
        ),
        encoding="utf-8",
    )
    return path


@pytest.mark.slow
def test_classical_folds_stay_gated_and_resume(tmp_path: Path) -> None:
    config = _contract(tmp_path)
    output = tmp_path / "out"
    plan = prepare_classical_plan(config, output)
    assert len(plan["jobs"]) == 2
    with pytest.raises(ValueError, match="closed by the versioned contract"):
        run_classical_stage(config, output, "inner_fold")

    release = _release(tmp_path / "release.yaml", config, inner_folds_enabled=True, final_fits_enabled=False)
    assert run_classical_stage(config, output, "inner_fold", release_path=release)["completed"] == 1
    state_before = (output / "plan_state.json").read_bytes()
    run_classical_stage(config, output, "inner_fold", release_path=release)
    assert (output / "plan_state.json").read_bytes() == state_before

    with (output / "jobs/native/gc_only_reference/seed-42/out_of_fold_predictions.csv").open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 40
    job = json.loads(state_before)["jobs"][0]
    assert job["inner_metrics"]["matthews_corrcoef"] >= 0.5
    with pytest.raises(ValueError, match="does not open final_fits_enabled"):
        run_classical_stage(config, output, "final_fit", release_path=release)


@pytest.mark.slow
def test_panel_inference_is_gated_and_scores_each_panel_apart(tmp_path: Path) -> None:
    config = _contract(tmp_path)
    output = tmp_path / "out"
    prepare_classical_plan(config, output)
    release = _release(tmp_path / "final.yaml", config, final_fits_enabled=True)
    run_classical_stage(config, output, "final_fit", release_path=release)

    genomic = tmp_path / "data" / "genomic"
    genomic.mkdir()
    native_test = next((tmp_path / "data" / "native").glob("*-test.csv"))
    lines = native_test.read_text(encoding="utf-8").splitlines()
    rows = list(csv.DictReader(lines))
    panel = genomic / "test.csv"
    ledger = tmp_path / "ledger.csv"
    with panel.open("w", encoding="utf-8", newline="") as handle, ledger.open("w", encoding="utf-8", newline="") as side:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        notes = csv.writer(side)
        notes.writerow(["native_record_id", "negative_start", "negative_end", "negative_strand"])
        for index, row in enumerate(rows):
            if row["label"] == "1":
                writer.writerow(row)
                control = {**row, "label": "0", "record_id": f"{row['record_id']}|genomic-control"}
                writer.writerow({**control, "sequence": _sequence(index + 90, 0), "negative_family": "genomic_gc_matched"})
                notes.writerow([row["record_id"], index * 100, index * 100 + 81, "+"])
    annotation = tmp_path / "annotation.gff.gz"
    with gzip.open(annotation, "wt", encoding="utf-8") as handle:
        handle.write("\t".join(["c", ".", "CDS", "1", "81", ".", "+", "0", "."]) + "\n")
    evaluation = tmp_path / "configs" / "evaluation.yaml"
    evaluation.write_text(
        yaml.safe_dump(
            {
                "protocol": {"name": "fixture-evaluation"},
                "inputs": {
                    "capsprom": {},
                    "classical": {"contract": "configs/classical.yaml", "output_dir": "out"},
                    "panels": {
                        "native": {"path": str(native_test.relative_to(tmp_path)), "sha256": sha256_file(native_test)},
                        "genomic_gc_matched": {"path": "data/genomic/test.csv", "sha256": sha256_file(panel)},
                    },
                    "pair_ledger": "ledger.csv",
                    "pair_ledger_sha256": sha256_file(ledger),
                    "annotation_gff": "annotation.gff.gz",
                    "annotation_gff_sha256": sha256_file(annotation),
                    "contig": "c",
                    "contig_length": 1000,
                    "coding_call_minimum_overlap": 0.5,
                },
                "reference_model": "gc_only_reference",
                "metrics": METRICS,
                "bootstrap": {"resamples": 20, "seed": 1, "confidence_level": 0.95},
                "required_artifacts": ["configs/classical.yaml"],
                "tracking": {
                    "tracking_uri": f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}",
                    "experiment_name": "fixture-evaluation",
                },
                "execution_gates": {"test_evaluation_enabled": False},
            }
        ),
        encoding="utf-8",
    )
    target = tmp_path / "evaluation"
    with pytest.raises(ValueError, match="test_evaluation_enabled is closed"):
        run_panel_inference(evaluation, target)
    assert not target.exists()

    test_release = _release(tmp_path / "test.yaml", evaluation, test_evaluation_enabled=True)
    assert run_panel_inference(evaluation, target, release_path=test_release)["models"] == 1
    report = json.loads((target / "comparison_report.json").read_text(encoding="utf-8"))
    assert report["per_seed"][0]["recall_difference_between_panels"] == 0
    assert (target / "predictions/native/gc_only_reference/seed-42/genomic_gc_matched.csv").is_file()
    assert {row["control_context"] for row in report["coding_stratum"]} <= {"noncoding", "same_strand_cds"}


def test_release_cannot_open_a_second_gate_or_target_another_contract(tmp_path: Path) -> None:
    config = _contract(tmp_path)
    raw = yaml.safe_load(config.read_text(encoding="utf-8"))
    sha = sha256_file(config)
    wide = _release(tmp_path / "wide.yaml", config, inner_folds_enabled=True, final_fits_enabled=True)
    with pytest.raises(ValueError, match="outside inner_folds_enabled"):
        open_gate(raw, sha, "inner_folds_enabled", wide)
    with pytest.raises(ValueError, match="different execution contract"):
        open_gate(raw, "0" * 64, "inner_folds_enabled", wide)


def test_contract_change_after_plan_is_refused(tmp_path: Path) -> None:
    config = _contract(tmp_path)
    prepare_classical_plan(config, tmp_path / "out")
    config.write_text(config.read_text(encoding="utf-8") + "# changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="use a new output path"):
        prepare_classical_plan(config, tmp_path / "out")


def test_gc_only_block_is_the_window_gc_fraction(tmp_path: Path) -> None:
    from capsprom.pilot_classical import encode_features

    raw = yaml.safe_load(_contract(tmp_path).read_text(encoding="utf-8"))
    features = encode_features(raw, "gc_only_reference", ["GC" * 40 + "A", "AT" * 40 + "G"])
    assert features.shape == (2, 1)
    assert features[:, 0] == pytest.approx([80 / 81, 1 / 81])


def test_mcc_at_balanced_prevalence_matches_an_explicit_panel() -> None:
    from sklearn.metrics import matthews_corrcoef

    labels = [1] * 10 + [0] * 10
    decided = [1] * 8 + [0] * 2 + [1] * 3 + [0] * 7
    assert mcc_at_balanced_prevalence(0.8, 0.7) == pytest.approx(matthews_corrcoef(labels, decided))
    assert mcc_at_balanced_prevalence(1.0, 0.0) == 0.0


def test_gap_samples_with_unit_weights_return_the_observed_gap() -> None:
    panels = {"native": {"groups": np.array([0, 1])}, "genomic_gc_matched": {"groups": np.array([1, 2])}}
    correct = {1: {"native": np.array([1.0, 1.0]), "genomic_gc_matched": np.array([0.0, 1.0])}}
    assert specificity_gap_samples(panels, ["a", "b", "c"], correct, np.ones((1, 3)))[0] == pytest.approx(0.5)


def _panel(prefix: str, negatives: list[int]) -> list[dict[str, object]]:
    positives = [
        {"record_id": f"p{i}", "group": f"p{i}", "negative_family": "positive", "label": 1, "y_score": 0.9, "y_pred": 1}
        for i in range(6)
    ]
    return positives + [
        {"record_id": f"{prefix}{i}", "group": f"{prefix}{i}", "negative_family": prefix, "label": 0, "y_score": 0.9 if d else 0.1, "y_pred": d}
        for i, d in enumerate(negatives)
    ]


def test_summary_reports_gaps_reference_difference_and_coding_stratum() -> None:
    capsprom = {"native": _panel("n", [0] * 6), "genomic_gc_matched": _panel("g", [1, 1, 1, 0, 0, 0])}
    reference = {"native": _panel("n", [1, 0] * 3), "genomic_gc_matched": _panel("g", [1, 0] * 3)}
    predictions = {
        ("native", "capsprom_basic", 13): capsprom,
        ("native", "gc_only_reference", 42): reference,
    }
    coding = {f"g{i}": ("noncoding" if i < 3 else "same_strand_cds") for i in range(6)}
    summary = summarize_panels(
        predictions, coding, {"resamples": 50, "seed": 1, "confidence_level": 0.95}, METRICS, "gc_only_reference"
    )
    row = summary["per_seed"][0]
    assert row["specificity_gap"] == pytest.approx(0.5)
    assert row["recall_difference_between_panels"] == 0
    assert row["native.mcc_at_prevalence_0.5"] == pytest.approx(1.0)
    assert {c["panel"] for c in summary["reference_comparisons"]} == {"native", "genomic_gc_matched"}
    gap = summary["specificity_gaps"][0]
    assert gap["hypothesis"] == "H1" and gap["seed_median"] == pytest.approx(0.5)
    stratum = {r["control_context"]: r["seed_median_specificity"] for r in summary["coding_stratum"] if r["model"] == "capsprom_basic"}
    assert stratum == {"noncoding": 0.0, "same_strand_cds": 1.0}
    assert not row["native.single_class_prediction"]


def test_pilot_contracts_keep_final_and_test_gates_closed() -> None:
    for name in ("capsprom_native_v1", "capsprom_genomic_v1"):
        raw = yaml.safe_load(Path(f"configs/cnnprom_ecoli_pilot_{name}.yaml").read_text(encoding="utf-8"))
        assert raw["execution_gates"]["final_fits_enabled"] is False
        assert raw["execution_gates"]["external_test_enabled"] is False
    for name in ("classical_v1", "evaluation_v1"):
        raw = yaml.safe_load(Path(f"configs/cnnprom_ecoli_pilot_{name}.yaml").read_text(encoding="utf-8"))
        assert not any(raw["execution_gates"].values())
