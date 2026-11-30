import csv
import hashlib
import json
import random
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study
from scripts.run_global_recon_study import main

ROOT = Path(__file__).resolve().parents[1]
PARTITIONS = ["test", "train:0", "train:1", "train:2", "train:3", "train:4"]
SMALL = {"layers": [[16, 5, 2, 1]], "dense_units": 16, "learning_rate": 0.001, "batch_size": 16}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dump(path, payload):
    path.write_text(yaml.safe_dump(payload, sort_keys=False))
    return _sha(path)


def _write_identity(root, identity, rng):
    folder = root / "builds" / identity
    folder.mkdir(parents=True)
    rows = []
    for index in range(60):
        motif = "TATAAT" if index % 2 == 0 else "GCGCGC"
        sequence = "".join(rng.choice("ACGT") for _ in range(40)) + motif + "".join(rng.choice("ACGT") for _ in range(35))
        rows.append({"record_id": f"{identity}:{index}", "sequence": sequence, "label": 1 - index % 2,
                     "group": f"g{index // 2}", "partition": PARTITIONS[(index // 2) % 6],
                     "pair_id": f"p{index // 2}", "e9_status": "x"})  # fmt: skip
    with (folder / "records.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (folder / "build_manifest.json").write_text(json.dumps({"outputs": {"records.csv": _sha(folder / "records.csv")}}))
    return _sha(folder / "build_manifest.json")


def _studies(root, *, e16_gates=None):
    rng = random.Random(5)
    scopes = {"d1": "primary", "d2": "primary", "d3": "sensitivity"}
    datasets = [{"dataset_id": d, "identity": f"{d}.recon", "analysis_scope": scope,
                 "build_manifest_sha256": _write_identity(root, f"{d}.recon", rng)} for d, scope in scopes.items()]  # fmt: skip
    training_sha = _dump(root / "training.yaml", {
        "data": {"established": {"records_path_pattern": "builds/<identity>/records.csv", "datasets": datasets},
                 "proposed": {"materialized_root": "interim/recon"}},
        "training": {"established": {"maximum_epochs": 2, "patience": 1}},
        "execution_gates": {"materialization_enabled": True},
    })  # fmt: skip
    dependency_sha = _dump(root / "dependency.yaml", {"datasets": [
        {"dataset_id": "d1", "dependency_cluster_id": "x"}, {"dataset_id": "d2", "dependency_cluster_id": "y"},
        {"dataset_id": "d3", "dependency_cluster_id": "x"}]})  # fmt: skip
    _dump(root / "sample.yaml", {"configurations": []})
    e15_sha = _dump(root / "e15.yaml", {
        "study": {"name": "e15", "experiment": "E15"},
        "inherits": {"training_contract": "training.yaml", "training_contract_sha256": training_sha,
                     "dependency_manifest": "dependency.yaml", "dependency_manifest_sha256": dependency_sha,
                     "screening_sample": "sample.yaml"},
        "stage_1_screening": {"seed": 42},
        "stage_2_search": {"selection_seed": 42, "trials_k": 2, "startup_trials_s": 1, "pruning": {"rungs": [2, 4, 5]}},
        "execution": {"output_root": "outputs/e15"},
        "execution_gates": {"owner_study_approval": True, "screening_enabled": False, "search_enabled": False},
    })  # fmt: skip
    _dump(root / "e16.yaml", {
        "study": {"name": "e16", "experiment": "E16"},
        "inherits": {"e15_study": "e15.yaml", "e15_study_sha256": e15_sha, "training_contract": "training.yaml",
                     "training_contract_sha256": training_sha},
        "starting_trials": {"trials": [{"id": "small", **SMALL}]},
        "stage_1_screening": {"configurations": [{"id": "c00", **SMALL}]},
        "stage_2_search": {"trials_k": 1, "startup_trials_s": 1, "frozen_space": {"filters": [16, 32], "dense_units": [16, 32]}},
        "execution_gates": {"owner_study_approval": True, **(e16_gates or {"screening_enabled": False, "search_enabled": False})},
    })  # fmt: skip


def _release(root, study, gates):
    path = root / "release.yaml"
    _dump(path, {"scope": {"study_contract_sha256": _sha(root / study)}, "execution_gates": gates})
    return str(path)


def test_the_approved_contracts_load_with_their_hashes():
    e15 = load_study(ROOT / "configs/capsprom_global_recon_study_v1.yaml", ROOT)
    e16 = load_study(ROOT / "configs/cnn_global_recon_study_v1.yaml", ROOT)
    for study in (e15, e16):
        assert len(study.identities) == 30 and abs(sum(study.weights.values()) - 1) < 1e-12
        # 24 clusters: 21 single datasets, bacillus 2, enteric 3, campylobacter 4
        assert {round(1 / w) for w in study.weights.values()} == {24, 48, 72, 96}
        with pytest.raises(ValueError, match="frozen space is not in this study contract yet"):
            study.search_space()
    assert (e15.model, e16.model) == ("capsprom", "cnn")
    assert len(e15.screening_configurations(ROOT)) == 64
    with pytest.raises(ValueError, match="screening sample is not in this study contract yet"):
        e16.screening_configurations(ROOT)
    starting = e16.search_settings().starting_configs
    assert [len(config["layers"]) for config in starting] == [1, 2, 2, 2]
    assert e15.search_settings().starting_configs == ()


def test_screening_needs_its_gate_or_an_exact_release_and_resumes(tmp_path):
    _studies(tmp_path)
    main(["materialize", "--contract", "training.yaml"], root=tmp_path)
    with pytest.raises(ValueError, match="closed"):
        main(["screen", "--study", "e16.yaml", "--device", "cpu"], root=tmp_path)
    wrong = _release(tmp_path, "e16.yaml", {"screening_enabled": True, "search_enabled": True})
    with pytest.raises(ValueError, match="another gate"):
        main(["screen", "--study", "e16.yaml", "--device", "cpu", "--release", wrong], root=tmp_path)
    release = _release(tmp_path, "e16.yaml", {"screening_enabled": True})
    first = main(["screen", "--study", "e16.yaml", "--device", "cpu", "--release", release, "--max-fits", "1"], root=tmp_path)
    assert first["screening"]["completed"] == 1 and first["screening"]["scores"]["c00"] is None
    done = main(["screen", "--study", "e16.yaml", "--device", "cpu", "--release", release], root=tmp_path)
    assert done["screening"]["completed"] == 2 and -1 <= done["screening"]["scores"]["c00"] <= 1
    results = list((tmp_path / "outputs/e16/screening/jobs").rglob("result.json"))
    assert len(results) == 2 and all(json.loads(path.read_text())["mlflow_run_id"] for path in results)


def test_search_runs_to_a_lock_on_the_primary_datasets(tmp_path):
    _studies(tmp_path, e16_gates={"screening_enabled": False, "search_enabled": True})
    main(["materialize", "--contract", "training.yaml"], root=tmp_path)
    with pytest.raises(ValueError, match="frozen space"):
        main(["search", "--study", "e15.yaml", "--device", "cpu", "--release",
              _release(tmp_path, "e15.yaml", {"search_enabled": True})], root=tmp_path)  # fmt: skip
    result = main(["search", "--study", "e16.yaml", "--device", "cpu"], root=tmp_path)["search"]
    assert result["fits_completed"] == 10  # one trial, two primary datasets, five folds
    assert result["lock"]["config"] == SMALL and set(result["regret"]) == {"d1.recon", "d2.recon"}


def test_a_changed_inherited_contract_is_refused(tmp_path):
    _studies(tmp_path)
    with (tmp_path / "training.yaml").open("a", encoding="utf-8") as handle:
        handle.write("# edited\n")
    with pytest.raises(ValueError, match="inherited file hash"):
        load_study(tmp_path / "e16.yaml", tmp_path)


def test_a_study_without_owner_approval_is_refused(tmp_path):
    _studies(tmp_path, e16_gates={"owner_study_approval": False, "screening_enabled": True})
    with pytest.raises(ValueError, match="not approved"):
        load_study(tmp_path / "e16.yaml", tmp_path).gate("screening_enabled", None)
