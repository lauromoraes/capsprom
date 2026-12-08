"""Test stage of the local G3 study on synthetic panels and checkpoints only; no real test file is read."""

import csv
import hashlib
import json
import random
from pathlib import Path

import numpy as np
import pytest
import yaml
from sklearn.metrics import matthews_corrcoef

from capsprom import g3_test
from capsprom.g3_final import load_final_stage
from capsprom.recon_global import config_key
from capsprom.statistical_comparison import group_bootstrap_mcc_intervals, paired_stratified_bootstrap_mcc

ROOT = Path(__file__).resolve().parents[1]
CONFIG = {"convolution_filters": 224, "learning_rate": 0.0007}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_group_bootstrap_matches_the_paired_resamples_and_sklearn():
    rng = np.random.default_rng(3)
    labels = [i % 2 for i in range(60)]
    groups = [i // 3 for i in range(60)]
    a = [y if rng.random() < 0.8 else 1 - y for y in labels]
    b = [y if rng.random() < 0.7 else 1 - y for y in labels]
    result = group_bootstrap_mcc_intervals(labels, groups, {"a": a, "b": b}, resamples=200, random_seed=7,
                                           summaries={"median": ["a", "b"]})  # fmt: skip
    assert result["a"]["mcc"] == pytest.approx(matthews_corrcoef(labels, a))
    assert result["median"]["mcc"] == pytest.approx(np.median([matthews_corrcoef(labels, a), matthews_corrcoef(labels, b)]))
    paired = paired_stratified_bootstrap_mcc(labels, {1: a}, {1: [0] * 60}, resamples=200, random_seed=7, groups=groups)
    assert result["a"]["interval"] == pytest.approx(paired["bootstrap_interval"])


def _panel(path: Path, rows: int, seed: int) -> None:
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(g3_test.COLUMNS)
        for i in range(rows):
            label = i % 2
            motif = "TATAAT" if label else "GCGCGC"
            sequence = "".join(rng.choice("ACGT") for _ in range(40)) + motif + "".join(rng.choice("ACGT") for _ in range(35))
            writer.writerow([f"{path.stem}-r{i}", sequence, label, f"g{i // 4}", "positive" if label else "source"])


def _stage(tmp_path: Path) -> g3_test.TestStage:
    datasets, seeds = ("d1", "d2"), (13, 42)
    final_root = tmp_path / "final_root"
    jobs = []
    for dataset in datasets:
        for seed in seeds:
            for fold in range(5):
                path = final_root / "epochs" / f"seed-{seed}" / "jobs" / config_key(CONFIG) / dataset / f"fold-{fold}" / "best.pt"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"{dataset}-{seed}-{fold}")
                jobs.append({"stage": "inner_fold", "dataset": dataset, "seed": seed, "fold": fold,
                             "status": "completed", "checkpoint_sha256": _sha(path)})  # fmt: skip
            path = final_root / "final" / dataset / f"seed-{seed}" / "best.pt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{dataset}-{seed}-final")
            jobs.append({"stage": "final_fit", "dataset": dataset, "seed": seed,
                         "status": "completed_final_fit_training", "checkpoint_sha256": _sha(path)})  # fmt: skip
    panels = {}
    for index, dataset in enumerate(datasets):
        path = tmp_path / "panels" / f"{dataset}-test.csv"
        _panel(path, 40, index)
        panels[dataset] = (path, _sha(path))
    return g3_test.TestStage(
        contract_sha256="c" * 64, release_sha256="r" * 64, datasets=datasets,
        scopes={"d1": "primary", "d2": "sensitivity"}, seeds=seeds,
        locks={d: {"config": CONFIG} for d in datasets}, final_plan={"jobs": jobs}, final_root=final_root,
        panels=panels, uncertainty={"confidence_level": 0.95, "bootstrap_resamples": 100, "resampling_seed": 1},
    )  # fmt: skip


def _predict(path, config, seed, sequences):
    tag = path.read_text()
    shift = (sum(map(ord, tag)) % 7) / 100
    return np.array([0.7 - shift if "TATAAT" in s else 0.3 + shift for s in sequences])


def test_scoring_resumes_writes_predictions_and_reports(tmp_path):
    stage = _stage(tmp_path)
    calls = []

    def predict(path, config, seed, sequences):
        calls.append(path.name)
        return _predict(path, config, seed, sequences)

    plan = g3_test.run_test_scoring(stage, predict, max_jobs=3)
    assert [j["status"] for j in plan["jobs"]][:4] == ["completed"] * 3 + ["pending"]
    assert plan["test_partitions_read"] is True and not (stage.output_dir / "test_report.json").exists()
    assert calls.count("best.pt") == 1 + 5 + 1  # A, C (five folds), A
    plan = g3_test.run_test_scoring(stage, predict)
    assert all(j["status"] == "completed" and j["mcc"] == 1.0 for j in plan["jobs"])
    report = json.loads((stage.output_dir / "test_report.json").read_text())
    entry = report["datasets"]["d2"]
    assert entry["analysis_scope"] == "sensitivity" and entry["rows"] == 40 and entry["groups"] == 10
    assert entry["strategies"]["C"]["seed_median"]["mcc"] == 1.0
    assert set(entry["strategies"]["A"]["seeds"]) == {"13", "42"}
    rows = list(csv.DictReader((stage.output_dir / "predictions/d1/seed-13-C.csv").open()))
    assert rows[0]["record_id"] == "d1-test-r0" and rows[1]["y_pred"] == "1"


def test_a_changed_checkpoint_or_panel_stops_the_run(tmp_path):
    stage = _stage(tmp_path)
    (stage.final_root / "final" / "d1" / "seed-13" / "best.pt").write_text("tampered")
    with pytest.raises(ValueError, match="checkpoint differs"):
        g3_test.run_test_scoring(stage, _predict)
    plan = json.loads(stage.plan_path.read_text())
    assert plan["jobs"][0]["error"] and plan["test_partitions_read"] is False
    other = _stage(tmp_path / "other")
    path, _ = other.panels["d1"]
    path.write_text(path.read_text() + "r99,AAAA,1,g99,positive\n")
    with pytest.raises(ValueError, match="test panel differs"):
        g3_test.run_test_scoring(other, _predict)


def test_ties_go_to_class_zero():
    assert g3_test.decide(np.array([0.5, 0.5000001, 0.2])).tolist() == [0, 1, 0]


def test_the_real_stage_refuses_without_an_open_release_and_protocol_gate(tmp_path):
    stage = load_final_stage(ROOT / "configs/capsprom_g3_local_final_v1.yaml", ROOT, check_ledgers=False)
    with pytest.raises(ValueError, match="needs its release"):
        g3_test.load_test_stage(stage, ROOT, None)
    path = ROOT / "configs/capsprom_g3_local_final_v1_test_release_v1.yaml"
    with pytest.raises(ValueError, match="does not open"):
        g3_test.load_test_stage(stage, ROOT, path)
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    release["execution_gates"]["test_evaluation_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="protocol execution successor is closed"):
        g3_test.load_test_stage(stage, ROOT, opened)


def test_batched_predictor_matches_the_reference_prediction(tmp_path):
    import torch

    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.neural_training import build_neural_model, predict_capsprom_checkpoint
    from capsprom.recon_global import model_contract

    locks = json.loads((ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json").read_text())
    config = next(iter(locks["datasets"].values()))["config"]
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
    settings = _canonical_training_config(model_contract("capsprom", config, training), 13, tmp_path)
    torch.manual_seed(0)
    torch.save({"model_state": build_neural_model(settings).state_dict()}, settings.checkpoint_path)
    rng = random.Random(1)
    sequences = ["".join(rng.choice("ACGT") for _ in range(81)) for _ in range(7)]
    predict = g3_test.checkpoint_predictor(training, device="cpu", batch_size=3)
    scores = predict(settings.checkpoint_path, config, 13, sequences)
    reference = predict_capsprom_checkpoint(sequences, settings)
    assert scores == pytest.approx(reference.positive_scores, abs=1e-6)
    assert g3_test.decide(scores).tolist() == reference.predictions.tolist()


def test_rule_ii_and_mlflow(tmp_path):
    import dataclasses

    from mlflow import MlflowClient

    base = _stage(tmp_path)
    removed = frozenset({"d1-test-r1", "d1-test-r2", "d1-test-r5"})  # d1: positives r1, r5; negative r2
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    stage = dataclasses.replace(base, rule_ii_removed=removed, rule_ii_expected={"d1": (2, 1)}, tracking_uri=uri)
    plan = g3_test.run_test_scoring(stage, _predict)
    report = json.loads((stage.output_dir / "test_report.json").read_text())
    d1, d2 = report["datasets"]["d1"]["rule_ii"], report["datasets"]["d2"]["rule_ii"]
    assert (d1["removed_positives"], d1["removed_negatives"]) == (2, 1) and d2 == {
        "removed_rows": 0, "removed_positives": 0, "removed_negatives": 0, "unchanged": True}
    assert d1["strategies"]["A"]["seed_median"]["mcc"] == 1.0
    assert all(job["run_id"] for job in plan["jobs"])
    client = MlflowClient(tracking_uri=uri)
    runs = client.search_runs([client.get_experiment_by_name("capsprom-g3-local-final-v1-test").experiment_id])
    assert len(runs) == 8 and {r.data.metrics["test_mcc"] for r in runs} == {1.0}


def test_rule_ii_counts_must_match_the_audit(tmp_path):
    import dataclasses

    stage = dataclasses.replace(_stage(tmp_path), rule_ii_removed=frozenset({"d1-test-r1"}), rule_ii_expected={"d1": (0, 1)})
    with pytest.raises(ValueError, match=r"rule \(ii\) removes"):
        g3_test.run_test_scoring(stage, _predict)


def test_rule_ii_list_lines_lose_their_dataset_prefix(tmp_path):
    """The audit's removal list prefixes each record with its audit dataset and identity (R-221)."""

    audit = tmp_path / "audit"
    audit.mkdir()
    removal = audit / "test_removal.csv"
    removal.write_text("dataset,identity,test_positives,removed_positives,test_negatives,removed_negatives\n"
                       "a_one,orig-common-v1,5,1,5,1\na_one,recon,5,0,5,0\n", encoding="utf-8")  # fmt: skip
    listed = tmp_path / "removed.txt"
    listed.write_text("a_one.orig-common-v1:src:rec-1\na_one.orig-common-v1:src:rec-2\n", encoding="utf-8")
    state = audit / "audit_state.json"
    state.write_text(json.dumps({"reports": {"test_removal.csv": {"sha256": _sha(removal)}},
                                 "removed": {"orig-common-v1": {"sha256": _sha(listed), "records": 2}}}),
                     encoding="utf-8")  # fmt: skip
    scope = {"rule_ii_audit_state": "audit/audit_state.json", "rule_ii_audit_state_sha256": _sha(state),
             "rule_ii_removed_list": "removed.txt"}  # fmt: skip
    removed, expected = g3_test.load_rule_ii(tmp_path, scope, {"a_one": "d1"})
    assert removed == {"src:rec-1", "src:rec-2"} and expected == {"d1": (1, 1)}
    listed.write_text("src:rec-1\nsrc:rec-2\n", encoding="utf-8")
    state.write_text(state.read_text(encoding="utf-8").replace(json.loads(state.read_text())["removed"]["orig-common-v1"]["sha256"], _sha(listed)), encoding="utf-8")
    scope["rule_ii_audit_state_sha256"] = _sha(state)
    with pytest.raises(ValueError, match="prefix"):
        g3_test.load_rule_ii(tmp_path, scope, {"a_one": "d1"})
