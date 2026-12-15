import csv
import hashlib
import json
import random
from types import SimpleNamespace

import pytest
import yaml
from mlflow import MlflowClient

from capsprom import g3_final
from capsprom.recon_global import (
    ReconFit,
    check_release,
    config_key,
    materialize_recon_training,
    materialized_files,
    run_recon_screening,
    screening_scores,
)
from capsprom.search import SearchSettings, run_search
from capsprom.search_spaces import CnnSearchSpace

PARTITIONS = ["test", "train:0", "train:1", "train:2", "train:3", "train:4"]


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_identity(root, identity, rng):
    folder = root / "builds" / identity
    folder.mkdir(parents=True)
    rows = []
    for index in range(60):
        partition = PARTITIONS[index % 6]
        motif = "TATAAT" if index % 2 == 0 else "GCGCGC"
        sequence = "".join(rng.choice("ACGT") for _ in range(40)) + motif + "".join(rng.choice("ACGT") for _ in range(35))
        rows.append({"record_id": f"{identity}:{index}", "sequence": sequence, "label": 1 - index % 2,
                     "group": f"g{index // 2}", "partition": partition, "pair_id": f"p{index // 2}", "e9_status": "x"})  # fmt: skip
    # each pair shares a group, so both members take the partition of the first one
    for i in range(0, 60, 2):
        rows[i + 1]["partition"] = rows[i]["partition"] = PARTITIONS[(i // 2) % 6]
    with (folder / "records.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (folder / "build_manifest.json").write_text(json.dumps({"outputs": {"records.csv": _sha(folder / "records.csv")}}))
    return _sha(folder / "build_manifest.json")


def _contract(tmp_path, gate=False):
    rng = random.Random(3)
    entries = [{"identity": name, "build_manifest_sha256": _write_identity(tmp_path, name, rng)} for name in ("d1.recon", "d2.recon")]
    contract = {
        "data": {
            "established": {"records_path_pattern": "builds/<identity>/records.csv", "datasets": entries},
            "proposed": {"materialized_root": "interim/recon"},
        },
        "execution_gates": {"owner_contract_approval": True, "materialization_enabled": gate},
    }
    path = tmp_path / "contract.yaml"
    path.write_text(yaml.safe_dump(contract))
    return path


def _release(tmp_path, contract_path, gates):
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump({"scope": {"training_contract_sha256": _sha(contract_path)}, "execution_gates": gates}))
    return path


def test_materialization_needs_a_gate_or_an_exact_release(tmp_path):
    contract = _contract(tmp_path)
    with pytest.raises(ValueError, match="closed"):
        materialize_recon_training(contract, tmp_path)
    with pytest.raises(ValueError, match="another gate"):
        materialize_recon_training(contract, tmp_path, release_path=_release(tmp_path, contract, {"materialization_enabled": True, "training_enabled": True}))
    result = materialize_recon_training(contract, tmp_path, release_path=_release(tmp_path, contract, {"materialization_enabled": True}))
    assert set(result["datasets"]) == {"d1.recon", "d2.recon"} and result["release_sha256"]
    with pytest.raises(FileExistsError):
        materialize_recon_training(contract, tmp_path, release_path=_release(tmp_path, contract, {"materialization_enabled": True}))


def test_changed_records_are_refused(tmp_path):
    contract = _contract(tmp_path, gate=True)
    with (tmp_path / "builds" / "d1.recon" / "records.csv").open("a", encoding="utf-8") as handle:
        handle.write("extra,ACGT,1,g99,test,p99,x\n")
    with pytest.raises(ValueError, match="records hash"):
        materialize_recon_training(contract, tmp_path)


def test_release_check_compares_the_contract_hash(tmp_path):
    contract = _contract(tmp_path)
    release = _release(tmp_path, contract, {"materialization_enabled": True})
    with pytest.raises(ValueError, match="different contract"):
        check_release(release, "training_contract_sha256", "0" * 64, "materialization_enabled")


def test_real_fits_drive_the_screening_and_the_search(tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {name: materialized_files(contract, tmp_path, name) for name in ("d1.recon", "d2.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 2, "patience": 1}
    fit = ReconFit("cnn", tmp_path, tmp_path / "out", files, training)
    small = {"layers": [[16, 5, 2, 1]], "dense_units": 16, "learning_rate": 0.001, "batch_size": 16}
    plan = run_recon_screening([{"id": "c00", **small}], list(files), fit, tmp_path / "screen.json")
    assert [job["status"] for job in plan["jobs"]] == ["completed", "completed"]
    scores = screening_scores(plan, {"d1.recon": 0.5, "d2.recon": 0.5})
    assert -1 <= scores["c00"] <= 1
    space = CnnSearchSpace(filters=(16, 32), dense_units=(16, 32))
    settings = SearchSettings(datasets=tuple(files), weights={"d1.recon": 0.5, "d2.recon": 0.5}, trials=1, startup_trials=1, starting_configs=(small,))
    ledger = run_search(settings, space, tmp_path / "search.json", fit, max_fits=3)
    assert ledger["fits_completed"] == 3 and ledger["trials"][0]["config"] == small


def test_inner_and_final_fits_log_their_learning_curves(tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 2, "patience": 2}
    lock = {"convolution_filters": 8, "convolution_kernel": 5, "primary_channels": 2, "primary_dim": 4,
            "primary_kernel": 5, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
            "learning_rate": 0.001, "batch_size": 16}  # fmt: skip
    uri = f"sqlite:///{(tmp_path / 'out' / 'mlflow.db').as_posix()}"
    (tmp_path / "out").mkdir()
    base = ReconFit("capsprom", tmp_path, tmp_path / "out", files, training, tracking_uri=uri)
    base(lock, "d1.recon", 0)
    stage = SimpleNamespace(
        study=SimpleNamespace(fit=lambda root, **kw: base, training_contract=contract),
        contract={"contract": {"name": "demo"}}, sha256="0" * 64, output_root=tmp_path / "out",
    )  # fmt: skip
    final = g3_final.recon_final_fit(stage, tmp_path, device="cpu", release_sha256=None)
    final_run = final(lock, "d1.recon", 43, 2, {"rule": g3_final.RULE})["run_id"]

    inner_dir = tmp_path / "out" / "jobs" / config_key(lock) / "d1.recon" / "fold-0"
    inner_run = json.loads((inner_dir / "result.json").read_text())["mlflow_run_id"]
    client = MlflowClient(uri)
    for run_id, state, keys in (
        (inner_run, inner_dir / "state.json", ("training_loss", "validation_loss", "validation_mcc")),
        (final_run, tmp_path / "out/final/d1.recon/seed-43/state.json", ("training_loss",)),
    ):
        history = json.loads(state.read_text())["history"]
        assert len(history) >= 2
        for key in keys:
            points = {m.step: m.value for m in client.get_metric_history(run_id, key)}
            assert points == {row["epoch"]: row[key] for row in history}, key


def _local_only(tmp_path):
    contract_path = _contract(tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    contract["data"]["established"]["host_class"] = {"local_only_regulondb": ["d1.recon"]}
    contract_path.write_text(yaml.safe_dump(contract))
    records = tmp_path / "builds" / "d1.recon" / "records.csv"
    pinned = _sha(records)
    (records.parent / "build_manifest.json").unlink()  # the manifest stays on the other host
    return contract_path, pinned


def _pinning_release(tmp_path, contract_path, pinned):
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump({
        "scope": {"training_contract_sha256": _sha(contract_path), "records_sha256_manifest_kept_local": pinned},
        "execution_gates": {"materialization_enabled": True},
    }))  # fmt: skip
    return path


def test_a_local_only_build_is_read_through_the_release_hash(tmp_path):
    contract_path, pinned = _local_only(tmp_path)
    with pytest.raises(FileNotFoundError):
        materialize_recon_training(contract_path, tmp_path, release_path=_pinning_release(tmp_path, contract_path, {}))
    with pytest.raises(ValueError, match="records hash"):
        materialize_recon_training(contract_path, tmp_path, release_path=_pinning_release(tmp_path, contract_path, {"d1.recon": "0" * 64}))
    with pytest.raises(ValueError, match="only local-only builds"):
        materialize_recon_training(contract_path, tmp_path, release_path=_pinning_release(tmp_path, contract_path, {"d2.recon": pinned}))
    result = materialize_recon_training(contract_path, tmp_path, release_path=_pinning_release(tmp_path, contract_path, {"d1.recon": pinned}))
    assert set(result["datasets"]) == {"d1.recon", "d2.recon"}
