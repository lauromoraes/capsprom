"""Test stage of the local G1 contracts on synthetic plans, panels, and checkpoints; no real test file is read."""

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom import g1_test, g3_test
from tests.test_g3_test import _panel, _sha

ROOT = Path(__file__).resolve().parents[1]
DATASETS, SEEDS = ("d1", "d2"), (13, 42)


def _g1_plan(output_dir: Path, contract_sha256: str = "c" * 64) -> dict:
    jobs = []
    for dataset in DATASETS:
        for seed in SEEDS:
            root = output_dir / "jobs" / dataset / f"seed-{seed}"
            for fold in range(5):
                path = root / f"fold-{fold}" / "best.pt"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"{dataset}-{seed}-{fold}")
                jobs.append({"stage": "inner_fold", "dataset_id": dataset, "seed": seed, "fold": fold, "status": "completed"})
            path = root / "final-fit" / "best.pt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{dataset}-{seed}-final")
            jobs.append({"stage": "final_fit", "dataset_id": dataset, "seed": seed,
                         "status": "completed_final_fit_training", "checkpoint_sha256": _sha(path)})  # fmt: skip
    plan = {"protocol_sha256": contract_sha256, "jobs": jobs}
    (output_dir / "plan_state.json").write_text(json.dumps(plan), encoding="utf-8")
    return plan


def _stage(tmp_path: Path) -> g1_test.G1TestStage:
    output_dir = tmp_path / "out"
    contract = tmp_path / "contract.yaml"
    contract.write_text(yaml.safe_dump({"protocol": {"name": "g1-x"}}), encoding="utf-8")
    plan = _g1_plan(output_dir, _sha(contract))
    manifest = g1_test.fold_checkpoint_hashes(contract, output_dir)
    panels = {}
    for index, dataset in enumerate(DATASETS):
        path = tmp_path / "panels" / f"{dataset}-test.csv"
        _panel(path, 40, index)
        panels[dataset] = (path, _sha(path))
    return g1_test.G1TestStage(
        contract_sha256=_sha(contract), release_sha256="r" * 64, datasets=DATASETS,
        scopes={"d1": "primary", "d2": "primary"}, seeds=SEEDS, locks={d: {"config": {}} for d in DATASETS},
        final_plan=plan, final_root=output_dir, panels=panels,
        uncertainty={"confidence_level": 0.95, "bootstrap_resamples": 100, "resampling_seed": 1},
        model="cnnprom_layered", fold_hashes=manifest["checkpoints"],
    )  # fmt: skip


def test_fold_hashes_cover_every_inner_fold_and_refuse_another_contract(tmp_path):
    stage = _stage(tmp_path)
    assert len(stage.fold_hashes) == len(DATASETS) * len(SEEDS) * 5
    path = stage.final_root / "jobs" / "d2" / "seed-42" / "fold-3" / "best.pt"
    assert stage.fold_hashes["d2/seed-42/fold-3"] == _sha(path)
    other = tmp_path / "other.yaml"
    other.write_text("protocol: {name: other}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="another contract"):
        g1_test.fold_checkpoint_hashes(other, stage.final_root)


def test_checkpoints_follow_the_canonical_layout(tmp_path):
    stage = _stage(tmp_path)
    [(final, sha)] = stage.checkpoints("d1", 13, "A")
    assert final == stage.final_root / "jobs" / "d1" / "seed-13" / "final-fit" / "best.pt" and sha == _sha(final)
    folds = stage.checkpoints("d1", 13, "C")
    assert [p.parent.name for p, _ in folds] == [f"fold-{k}" for k in range(5)]
    assert all(sha == _sha(p) for p, sha in folds)


def test_strategy_a_keeps_the_predictor_decision_and_c_decides_on_the_mean(tmp_path):
    stage = _stage(tmp_path)

    def predict(path, config, seed, sequences):
        scores = np.array([0.7 if "TATAAT" in s else 0.3 for s in sequences])
        return scores, np.ones(len(sequences), dtype=int)  # a decision the score alone would not give

    plan = g3_test.run_test_scoring(stage, predict)
    assert all(j["status"] == "completed" for j in plan["jobs"])
    a = g3_test._read_predictions(stage.output_dir / "predictions" / "d1" / "seed-13-A.csv")
    c = g3_test._read_predictions(stage.output_dir / "predictions" / "d1" / "seed-13-C.csv")
    assert set(a["y_pred"]) == {1}
    assert set(c["y_pred"]) == {0, 1}  # decided on the mean score, not on the predictor decisions
    report = json.loads((stage.output_dir / "test_report.json").read_text(encoding="utf-8"))
    assert set(report["datasets"]) == set(DATASETS)


def test_a_tampered_fold_checkpoint_stops_the_job(tmp_path):
    stage = _stage(tmp_path)
    (stage.final_root / "jobs" / "d1" / "seed-13" / "fold-2" / "best.pt").write_text("changed")
    with pytest.raises(ValueError, match="checkpoint differs"):
        g3_test.run_test_scoring(stage, lambda *a: (np.full(40, 0.6), np.ones(40, dtype=int)))


def test_the_cnnprom_predictor_returns_the_promoter_score_and_the_argmax(tmp_path):
    import torch

    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.neural_training import build_neural_model

    contract = yaml.safe_load((ROOT / "configs/g1_local_cnnprom_usual_v1.yaml").read_text(encoding="utf-8"))
    path = tmp_path / "best.pt"
    torch.manual_seed(0)
    model = build_neural_model(_canonical_training_config(contract, 13, tmp_path))
    torch.save({"model_state": model.state_dict()}, path)
    rng = np.random.default_rng(0)
    sequences = ["".join(rng.choice(list("ACGT"), 81)) for _ in range(12)]
    scores, decisions = g1_test.cnnprom_predictor(contract, device="cpu")(path, {}, 13, sequences)
    assert scores.shape == decisions.shape == (12,) and np.all((scores > 0) & (scores < 1))
    with torch.no_grad():
        model.eval()
        from capsprom.neural_training import encode_one_hot

        outputs = model(encode_one_hot(sequences, 81))
    assert decisions.tolist() == outputs.argmax(dim=1).tolist()


@pytest.mark.parametrize("label", ["usual", "table2_ecoli", "table2_bacillus"])
def test_g1_test_releases_pin_the_contract_plan_and_fold_manifest(tmp_path, label):
    from capsprom.data.loading import sha256_file
    from capsprom.recon_global import check_release

    contract_path = ROOT / f"configs/g1_local_cnnprom_{label}_v1.yaml"
    release_path = ROOT / f"configs/g1_local_cnnprom_{label}_v1_test_release_v1.yaml"
    release, contract = yaml.safe_load(release_path.read_text(encoding="utf-8")), yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    scope = release["scope"]
    assert scope["execution_contract_sha256"] == sha256_file(contract_path)
    assert scope["dataset_ids"] == contract["protocol"]["dataset_ids"]
    assert scope["seeds"] == contract["replication"]["seeds"]
    for key in ("materialization_record", "evaluation_protocol_execution", "rule_ii_audit_state", "fold_checkpoint_manifest"):
        assert scope[f"{key}_sha256"] == sha256_file(ROOT / scope[key]), key
    assert scope["evaluation_protocol_execution"] == "configs/evaluation_protocol_v6_execution_v2.yaml"
    manifest = json.loads((ROOT / scope["fold_checkpoint_manifest"]).read_text(encoding="utf-8"))
    assert (manifest["contract_sha256"], manifest["plan_sha256"]) == (scope["execution_contract_sha256"], scope["final_fit_plan_sha256"])
    assert len(manifest["checkpoints"]) == 5 * len(scope["dataset_ids"]) * len(scope["seeds"])
    returned = ROOT / f"outputs/remote_snapshots/g1_local_v1/final/{label}/plan_state.json"
    if returned.exists():  # kept on the workstation only
        assert sha256_file(returned) == scope["final_fit_plan_sha256"]
    assert release["release"]["status"] == "authorized"
    assert [g for g, open_ in release["execution_gates"].items() if open_] == [g1_test.GATE]
    sha = sha256_file(contract_path)
    check_release(release_path, g1_test.CONTRACT_KEY, sha, g1_test.GATE)
    with pytest.raises(ValueError, match="does not open"):
        check_release(release_path, g1_test.CONTRACT_KEY, sha, "final_fits_enabled")
    release["execution_gates"][g1_test.GATE] = False
    closed = tmp_path / "release.yaml"
    closed.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open"):
        check_release(closed, g1_test.CONTRACT_KEY, sha, g1_test.GATE)