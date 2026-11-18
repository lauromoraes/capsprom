import hashlib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_screening_v2.yaml"
V1 = ROOT / "configs" / "capsprom_g3_screening_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_configurations_and_training_equal_screening_v1():
    config, v1 = _load(CONFIG), _load(V1)
    assert config["configurations"] == v1["configurations"]
    assert config["sample"]["seed"] == v1["sample"]["seed"]
    assert config["sample"]["points"] == len(config["configurations"]) == 64
    for key in ("runner_contract_version", "seed", "optimizer", "learning_rate_schedule",
                "maximum_epochs", "patience", "selection_metric"):
        assert config["training"][key] == v1["training"][key]
    assert config["data"]["training_folds"] == v1["data"]["training_folds"]
    assert config["data"]["validation_fold"] == v1["data"]["validation_fold"]


def test_tracking_and_outputs_are_separate_from_v1():
    config, v1 = _load(CONFIG), _load(V1)
    for key in ("output_root", "tracking_uri", "experiment_name"):
        assert config["execution"][key] != v1["execution"][key]


def test_gates_are_closed_and_test_is_never_read():
    config = _load(CONFIG)
    gates = dict(config["execution_gates"])
    assert gates.pop("owner_config_approval") is True
    assert config["screening"]["status"] == "design_approved_execution_blocked"
    assert gates and not any(gates.values())
    assert config["screening"]["confirmatory_use_enabled"] is False
    assert config["data"]["test_partitions_read"] is False



def test_pinned_datasets_are_in_the_training_contract():
    from capsprom.g3_screening import screened_entries

    config = _load(CONFIG)
    contract = _load(ROOT / config["inherits"]["training_contract"])
    entries = screened_entries(config, contract)
    assert [entry["dataset_id"] for entry in entries] == [
        item["dataset_id"] for item in config["data"]["datasets_pinned"]
    ]
    assert all(entry["build"] == "v6" for entry in entries)


@pytest.mark.parametrize(
    "path_key, sha_key",
    [
        ("screening_v1", "screening_v1_sha256"),
        ("evaluation_protocol", "evaluation_protocol_sha256"),
        ("eligibility_manifest", "eligibility_manifest_sha256"),
        ("dataset_build", "dataset_build_sha256"),
        ("training_contract", "training_contract_sha256"),
    ],
)
def test_config_pins_match(path_key, sha_key):
    inherits = _load(CONFIG)["inherits"]
    assert _sha256(ROOT / inherits[path_key]) == inherits[sha_key]


def test_datasets_are_the_23_ipro_mp_entries_of_manifest_v5():
    config = _load(CONFIG)
    manifest = _load(ROOT / config["inherits"]["eligibility_manifest"])
    entries = {
        entry["dataset_id"]: entry
        for entry in manifest["datasets"]
        if entry["dataset_id"].startswith("ipro-mp-")
    }
    pinned = config["data"]["datasets_pinned"]
    assert [item["dataset_id"] for item in pinned] == sorted(entries)
    assert len(pinned) == 23
    for item in pinned:
        entry = entries[item["dataset_id"]]
        assert item["build_manifest_sha256"] == entry["build_manifest_sha256"]
        assert item["analysis_scope"] == entry["analysis_scope"]
    rows = sum(item["training_rows"] for item in pinned)
    assert rows == config["data"]["training_rows_total"]
    assert rows - sum(item["fold_0_rows"] for item in pinned) == config["data"][
        "training_rows_in_folds_1_to_4"
    ]
    assert config["training"]["planned_fits"].startswith(str(64 * 23))


def test_local_records_match_their_pins():
    config = _load(CONFIG)
    pattern = config["data"]["records_path_pattern"]
    pinned = config["data"]["datasets_pinned"]
    paths = [ROOT / pattern.replace("<dataset_id>", item["dataset_id"]) for item in pinned]
    if not all(path.exists() for path in paths):
        pytest.skip("grouped build v6 records are not on this machine")
    for item, path in zip(pinned, paths):
        assert _sha256(path) == item["records_sha256"]


def test_screening_release_targets_this_config_and_is_closed(tmp_path):
    from capsprom.g3_screening import check_screening_release

    path = ROOT / "configs" / "capsprom_g3_screening_v2_release_v1.yaml"
    release = _load(path)
    scope = release["scope"]
    assert scope["screening_config_sha256"] == _sha256(CONFIG)
    assert scope["training_contract_sha256"] == _load(CONFIG)["inherits"]["training_contract_sha256"]
    assert _sha256(ROOT / scope["materialization_record"]) == scope["materialization_record_sha256"]
    assert list(release["execution_gates"]) == ["screening_enabled"]
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert release["execution_gates"]["screening_enabled"] is False
        with pytest.raises(ValueError, match="does not open"):
            check_screening_release(path, _sha256(CONFIG))
        release["execution_gates"]["screening_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        check_screening_release(opened, _sha256(CONFIG))
    else:
        check_screening_release(path, _sha256(CONFIG))


def test_materialization_record_covers_the_screened_datasets():
    config = _load(CONFIG)
    record = _load(ROOT / "manifests/provenance/prokaryotic_orig_common_training_v2_materialization/materialization.json")
    for item in config["data"]["datasets_pinned"]:
        files = record["datasets"][f"{item['dataset_id']}.orig-common-v1"]
        assert files["train"]["rows"] == item["training_rows"]
        assert files["fold_manifest"]["rows"] == item["training_rows"]


def test_runner_resolves_the_v1_sample_and_builds_every_point():
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.g3_screening import point_contract, resolved_config

    config = resolved_config(CONFIG, ROOT)
    v1 = _load(V1)
    assert config["sample"]["fixed_axes"] == v1["sample"]["fixed_axes"]
    for point in config["configurations"]:
        contract = point_contract(config, point)
        assert contract == point_contract(v1, point)
        _canonical_training_config(contract, 42, ROOT / "unused")
