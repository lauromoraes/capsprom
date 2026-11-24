"""The three G1 local execution contracts follow training contract v2 (R-284, R-285)."""

from pathlib import Path

import pytest
import yaml

pytest.importorskip("torch")

from capsprom.canonical_neural import _canonical_training_config  # noqa: E402
from capsprom.data.loading import sha256_file  # noqa: E402
from capsprom.neural_training import build_neural_model  # noqa: E402

TRAINING = Path("configs/prokaryotic_orig_common_training_v2.yaml")
CONTRACTS = {
    "ecoli": Path("configs/g1_local_cnnprom_table2_ecoli_v1.yaml"),
    "bacillus": Path("configs/g1_local_cnnprom_table2_bacillus_v1.yaml"),
    "usual": Path("configs/g1_local_cnnprom_usual_v1.yaml"),
}
TABLE2_COLLECTION = {"ecoli": "cnnprom-ecoli-sigma70", "bacillus": "cnnprom-bacillus-subtilis"}
TABLE2_DATASET = {"ecoli": "cnnprom-prokaryotic-Ecoli", "bacillus": "cnnprom-prokaryotic-Bacillus"}
RUNNER_KEYS = {"protocol", "selection", "replication", "model", "training", "prediction", "tracking", "execution_gates"}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _training() -> dict:
    return _load(TRAINING)


def _identities() -> list[str]:
    return [f"{item['collection_id']}.orig-common-v1" for item in _training()["data"]["established"]["datasets"]]


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_contract_pins_its_inputs_by_hash(name: str) -> None:
    protocol = _load(CONTRACTS[name])["protocol"]
    for key in ("training_contract", "evaluation_protocol", "eligibility_manifest", "materialization_record"):
        assert protocol[f"{key}_sha256"] == sha256_file(Path(protocol[key])), key
    inherits = _training()["inherits"]
    assert protocol["evaluation_protocol_sha256"] == inherits["evaluation_protocol_sha256"]
    assert protocol["eligibility_manifest_sha256"] == inherits["eligibility_manifest_sha256"]
    assert protocol["mlflow_parent_tags"]["contract_sha256"] == protocol["training_contract_sha256"]
    assert protocol["dataset_layout"] == "folder_per_dataset"
    assert protocol["dataset_root"] == protocol["fold_manifest_root"] == "data/interim/prokaryotic_orig_common_training_v2"


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_contract_carries_the_g1_training_choices_of_contract_v2(name: str) -> None:
    contract = _load(CONTRACTS[name])
    established = _training()["training"]["established"]
    g1 = established["g1_cnnprom"]
    assert set(contract) == RUNNER_KEYS
    for key in ("runner_contract_version", "device", "batch_size", "optimizer", "learning_rate",
                "learning_rate_schedule", "reconstruction_weight"):
        assert contract["training"][key] == g1[key], key
    assert contract["training"]["maximum_epochs"] == established["maximum_epochs"]
    assert contract["training"]["patience"] == established["patience"]
    assert contract["selection"]["epoch_rule"] == established["epoch_rule"]
    assert contract["selection"]["epoch_rule_scope"] == established["epoch_rule_scope"]
    assert contract["replication"]["seeds"] == _training()["seeds"]["established"]["run_seeds"]
    models = _training()["models"]["established"]["g1_cnnprom"]
    assert contract["model"]["name"] == models["model_name"]
    assert contract["model"]["input"] == models["input"]
    assert contract["model"]["architecture"]["dense_units"] == models["dense_units"]
    assert contract["prediction"]["decision"] == models["decision"]
    assert contract["prediction"]["exact_tie_class"] == models["exact_tie_class"]
    label = contract["protocol"]["configuration_label"]
    assert contract["tracking"]["experiment_name"] == f"capsprom-prokaryotic-orig-common-v2-{label}"


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_architecture_and_parameter_count_match_contract_v2(name: str) -> None:
    contract = _load(CONTRACTS[name])
    configurations = _training()["models"]["established"]["g1_cnnprom"]["configurations"]
    layers = contract["model"]["architecture"]["layers"]
    if name == "usual":
        expected = [c["layers"] for c in configurations if c["label"] == "cnnprom_usual"]
        assert all(item == layers for item in expected)
    else:
        table2 = next(c for c in configurations if c["label"] == "cnnprom_table2")
        assert layers == table2["dataset_layers"][TABLE2_DATASET[name]]
    model = build_neural_model(_canonical_training_config(contract, 13, Path("job")))
    assert sum(p.numel() for p in model.parameters()) == contract["protocol"]["parameters"]


def test_datasets_cover_c1_s1_and_the_table2_rows() -> None:
    identities = _identities()
    assert len(identities) == 36
    usual = _load(CONTRACTS["usual"])["protocol"]["dataset_ids"]
    assert usual == identities
    for name, collection in TABLE2_COLLECTION.items():
        assert _load(CONTRACTS[name])["protocol"]["dataset_ids"] == [f"{collection}.orig-common-v1"]


def test_planned_fits_sum_to_the_contract_v2_total() -> None:
    total = 0
    for path in CONTRACTS.values():
        contract = _load(path)
        datasets = len(contract["protocol"]["dataset_ids"])
        seeds = len(contract["replication"]["seeds"])
        fits = datasets * seeds * (contract["selection"]["folds"] + 1)
        assert contract["protocol"]["planned_fits"].startswith(f"{fits} ")
        total += fits
    assert total == 2280
    assert _training()["training"]["proposed"]["g1_planned_fits"].startswith("2280 ")


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_approval_opens_no_execution_gate(name: str) -> None:
    contract = _load(CONTRACTS[name])
    protocol = contract["protocol"]
    assert protocol["status"] == "design_approved_execution_blocked"
    assert (protocol["approved_by"], protocol["approval_log"], protocol["research_log"]) == (
        "project_owner", "R-285", "R-284",
    )
    gates = contract["execution_gates"]
    assert gates["owner_contract_approval"] is True
    for gate in ("external_test_enabled", "canonical_jobs_enabled", "final_fits_enabled", "embedding_jobs_enabled"):
        assert gates[gate] is False, gate


RELEASES = {name: Path(str(path).replace("_v1.yaml", "_v1_inner_release_v1.yaml")) for name, path in CONTRACTS.items()}


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_inner_fold_release_targets_its_contract_and_opens_at_most_its_inner_folds(name: str) -> None:
    contract = _load(CONTRACTS[name])
    release = _load(RELEASES[name])
    scope = release["scope"]
    gates = release["execution_gates"]
    # releases 1 and 2 authorized in R-287, release 3 in R-290
    assert release["release"]["status"] == "authorized"
    assert ("R-290" if name == "usual" else "R-287") in release["release"]["authorization_source"]
    assert [gate for gate, open_ in gates.items() if open_] == ["authorized_inner_folds_enabled"]
    assert scope["execution_contract"] == CONTRACTS[name].as_posix()
    assert scope["execution_contract_sha256"] == sha256_file(CONTRACTS[name])
    for key in ("training_contract", "materialization_record"):
        assert scope[f"{key}_sha256"] == sha256_file(Path(scope[key])), key
    assert scope["dataset_ids"] == contract["protocol"]["dataset_ids"]
    assert scope["seeds"] == contract["replication"]["seeds"]
    assert scope["folds"] == list(range(contract["selection"]["folds"]))
    assert scope["maximum_new_inner_fits"] == len(scope["dataset_ids"]) * 10 * 5
    assert scope["host"] == "bioserver03"
    assert release["scientific_boundaries"]["training_data_only"] is True


def test_inner_fold_releases_sum_to_the_planned_inner_fits() -> None:
    assert sum(_load(path)["scope"]["maximum_new_inner_fits"] for path in RELEASES.values()) == 1900


def test_release_check_accepts_a_dataset_list_and_refuses_outside_it(tmp_path: Path) -> None:
    from capsprom.canonical_neural import _check_inner_fold_release

    release = _load(RELEASES["usual"])
    contract_sha256 = release["scope"]["execution_contract_sha256"]
    release["execution_gates"]["authorized_inner_folds_enabled"] = False
    draft = tmp_path / "draft.yaml"
    draft.write_text(yaml.safe_dump(release), encoding="utf-8")
    first = release["scope"]["dataset_ids"][0]
    with pytest.raises(ValueError, match="does not open the inner-fold gate"):
        _check_inner_fold_release(draft, contract_sha256, first, 13, 0)

    release["execution_gates"]["authorized_inner_folds_enabled"] = True
    opened = tmp_path / "opened.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert _check_inner_fold_release(opened, contract_sha256, first, 13, 0) == sha256_file(opened)
    with pytest.raises(ValueError, match="outside the release scope"):
        _check_inner_fold_release(opened, contract_sha256, "other.orig-common-v1", 13, 0)

    release["scope"]["dataset_id"] = first
    both = tmp_path / "both.yaml"
    both.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="consistently"):
        _check_inner_fold_release(both, contract_sha256, first, 13, 0)


def test_tranche_runner_walks_datasets_then_seeds_then_folds(tmp_path: Path, monkeypatch) -> None:
    import scripts.run_bounded_canonical_tranche as runner

    release = _load(RELEASES["usual"])
    release["execution_gates"]["authorized_inner_folds_enabled"] = True
    release["scope"]["dataset_ids"] = release["scope"]["dataset_ids"][:2]
    release["scope"]["seeds"] = [13, 29]
    release["scope"]["maximum_new_inner_fits"] = 2 * 2 * 5
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump(release), encoding="utf-8")
    calls = []
    monkeypatch.setattr(runner.subprocess, "run", lambda command, check: calls.append(command[-3:]))
    monkeypatch.setattr(runner.sys, "argv", [
        "runner", "--contract", "contract.yaml", "--release", str(path),
        "--output-dir", str(tmp_path), "--exit-code-path", str(tmp_path / "job.exit"),
    ])

    assert runner.main() == 0
    datasets = release["scope"]["dataset_ids"]
    assert calls == [[d, str(s), str(f)] for d in datasets for s in (13, 29) for f in range(5)]


FINAL_RELEASES = {name: Path(str(path).replace("_v1.yaml", "_v1_final_release_v1.yaml")) for name, path in CONTRACTS.items()}


@pytest.mark.parametrize("name", sorted(CONTRACTS))
def test_final_fit_release_targets_its_contract_and_opens_at_most_final_fits(name: str) -> None:
    contract = _load(CONTRACTS[name])
    release = _load(FINAL_RELEASES[name])
    scope = release["scope"]
    gates = release["execution_gates"]
    if name == "usual":
        assert release["release"]["status"] == "draft_pending_owner_authorization"
        assert not any(gates.values())
    else:  # final releases 1 and 2, authorized in R-295
        assert release["release"]["status"] == "authorized"
        assert "R-295" in release["release"]["authorization_source"]
        assert [gate for gate, open_ in gates.items() if open_] == ["final_fits_enabled"]
    assert scope["execution_contract"] == CONTRACTS[name].as_posix()
    assert scope["execution_contract_sha256"] == sha256_file(CONTRACTS[name])
    assert scope["inner_fold_release"] == RELEASES[name].as_posix()
    assert scope["dataset_ids"] == contract["protocol"]["dataset_ids"]
    assert scope["seeds"] == contract["replication"]["seeds"]
    assert scope["maximum_new_final_fits"] == len(scope["dataset_ids"]) * len(scope["seeds"])
    assert scope["output_dir"] == _load(RELEASES[name])["scope"]["output_dir"]
    assert set(gates) == {"final_fits_enabled", "external_test_enabled", "embedding_jobs_enabled"}


def test_final_fit_releases_sum_to_the_planned_final_fits() -> None:
    assert sum(_load(path)["scope"]["maximum_new_final_fits"] for path in FINAL_RELEASES.values()) == 380


def test_final_fit_release_check_opens_only_listed_fits_once_authorized(tmp_path: Path) -> None:
    from capsprom.canonical_neural import _check_final_fit_release

    release = _load(FINAL_RELEASES["ecoli"])
    contract_sha256 = release["scope"]["execution_contract_sha256"]
    dataset = release["scope"]["dataset_ids"][0]
    release["execution_gates"]["final_fits_enabled"] = False
    draft = tmp_path / "draft.yaml"
    draft.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open the final-fit gate"):
        _check_final_fit_release(draft, contract_sha256, dataset, 13)
    release["execution_gates"]["final_fits_enabled"] = True
    opened = tmp_path / "opened.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert _check_final_fit_release(opened, contract_sha256, dataset, 13) == sha256_file(opened)
    with pytest.raises(ValueError, match="outside the release scope"):
        _check_final_fit_release(opened, contract_sha256, dataset, 7)
    release["execution_gates"]["external_test_enabled"] = True
    both = tmp_path / "both.yaml"
    both.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="outside final fits"):
        _check_final_fit_release(both, contract_sha256, dataset, 13)
