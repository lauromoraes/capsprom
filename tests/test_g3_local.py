import hashlib
import json
import shutil
from pathlib import Path

import pytest
import yaml

import capsprom.g3_local as g3_local
from capsprom.g3_local import boundary_axes, load_local_study
from scripts.run_g3_local_study import main

ROOT = Path(__file__).resolve().parents[1]
STUDY = "configs/capsprom_g3_local_study_v1.yaml"


def _copy_contracts(root: Path) -> None:
    contract = yaml.safe_load((ROOT / STUDY).read_text(encoding="utf-8"))
    for path in [STUDY, *(contract["inherits"][key] for key in g3_local.PINS)]:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, root / path)


def _fake_fit(config, dataset, fold):
    return 0.5 + 100 * (config["learning_rate"] - 5e-4) + 0.001 * fold


def test_the_approved_contract_loads_with_36_studies_and_no_starting_trial():
    study = load_local_study(ROOT / STUDY, ROOT)
    assert len(study.datasets) == 36 and len(set(study.datasets)) == 36
    settings = study.settings(study.datasets[0])
    assert settings.starting_configs == ()
    assert (settings.trials, settings.startup_trials, settings.sampler_seed) == (50, 10, 20261110)
    assert settings.weights == {study.datasets[0]: 1.0} and settings.rungs == (2, 4, 5)
    assert study.space().primary_strides == (1, 2)


def test_search_is_refused_while_the_gate_is_closed():
    with pytest.raises(ValueError, match="closed"):
        main(["search", "--device", "cpu"], root=ROOT)


def test_boundary_axes():
    frozen = yaml.safe_load((ROOT / "configs/capsprom_g3_frozen_space_v1.yaml").read_text())["frozen_space"]
    inner = {"convolution_filters": 320, "convolution_kernel": 11, "primary_channels": 20, "primary_dim": 9,
             "primary_kernel": 9, "primary_stride": 1, "routing_iterations": 3,
             "routing_gradient_mode": "full", "learning_rate": 6e-4, "batch_size": 32}  # fmt: skip
    assert boundary_axes(inner, frozen) == ["primary_stride", "batch_size"]
    edge = inner | {"convolution_filters": 480, "primary_dim": 11, "primary_stride": 2, "batch_size": 64,
                    "routing_iterations": 3}  # fmt: skip
    assert boundary_axes(edge, frozen) == ["convolution_filters", "primary_dim", "primary_stride", "batch_size"]


def test_a_released_search_resumes_and_locks(tmp_path, monkeypatch):
    _copy_contracts(tmp_path)
    monkeypatch.setattr(g3_local.LocalStudy, "fit", lambda self, root, **kwargs: _fake_fit)
    monkeypatch.setattr("scripts.run_g3_local_study.check_materialized", lambda study, root: None)
    digest = hashlib.sha256((tmp_path / STUDY).read_bytes()).hexdigest()
    wrong = tmp_path / "wrong.yaml"
    wrong.write_text(yaml.safe_dump({"scope": {"study_contract_sha256": digest},
                                     "execution_gates": {"search_enabled": True, "final_fits_enabled": True}}))  # fmt: skip
    with pytest.raises(ValueError, match="another gate"):
        main(["search", "--release", str(wrong), "--device", "cpu"], root=tmp_path)
    release = tmp_path / "release.yaml"
    release.write_text(yaml.safe_dump({"scope": {"study_contract_sha256": digest},
                                       "execution_gates": {"search_enabled": True}}))  # fmt: skip
    dataset = load_local_study(tmp_path / STUDY, tmp_path).datasets[3]
    args = ["search", "--release", str(release), "--dataset", dataset, "--device", "cpu"]
    first = main([*args, "--max-fits", "7"], root=tmp_path)["studies"][dataset]
    assert first["fits_completed"] == 7 and first["trials"] == 2 and "lock" not in first
    done = main(args, root=tmp_path)["studies"]
    assert sum(item["trials"] for item in done.values()) == 50  # only this dataset ran
    result = done[dataset]
    assert result["trials"] == 50 and result.get("running", 0) == 0
    assert result["completed"] >= 10 and result["fits_completed"] < 250  # pruning cut some trials
    lock = result["lock"]
    assert lock["value"] >= lock["best_value"] - 0.01 and lock["parameters"] <= lock["best_parameters"]
    ledger = json.loads((tmp_path / "outputs/capsprom_g3_local_study_v1/search" / dataset / "ledger.json").read_text())
    assert all(trial["source"] == "sampler" for trial in ledger["trials"])
    assert lock["ledger_sha256"] == hashlib.sha256(
        (tmp_path / "outputs/capsprom_g3_local_study_v1/search" / dataset / "ledger.json").read_bytes()
    ).hexdigest()


def test_materialized_files_are_checked_against_the_record():
    study = load_local_study(ROOT / STUDY, ROOT)
    folder = ROOT / study.training_contract["data"]["proposed"]["materialized_root"]
    if not folder.exists():
        pytest.skip("contract-v2 materialization is not on this workstation")
    g3_local.check_materialized(study, ROOT)
