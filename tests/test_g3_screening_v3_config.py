import hashlib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_screening_v3.yaml"
V1 = ROOT / "configs" / "capsprom_g3_screening_v1.yaml"
V2 = ROOT / "configs" / "capsprom_g3_screening_v2.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_configurations_are_stride_variants_of_the_rule_a_set():
    config, v1 = _load(CONFIG), _load(V1)
    base = {point["id"]: point for point in v1["configurations"]}
    sample = config["sample"]
    assert sample["base_configurations"] == ["s20", "s35", "s47"]
    expected = []
    for point_id in sample["base_configurations"]:
        for stride in sample["values"]:
            point = dict(base[point_id], primary_stride=stride)
            point["id"] = point_id if stride == 1 else f"{point_id}-stride{stride}"
            expected.append(point)
    assert config["configurations"] == expected
    assert all(base[p]["primary_stride"] == 1 for p in sample["base_configurations"])


def test_training_and_fixed_axes_equal_screening_v1():
    config, v1 = _load(CONFIG), _load(V1)
    assert config["sample"]["fixed_axes"] == v1["sample"]["fixed_axes"]
    for key in ("runner_contract_version", "seed", "optimizer", "learning_rate_schedule",
                "maximum_epochs", "patience", "selection_metric"):
        assert config["training"][key] == v1["training"][key]
    assert config["data"]["training_folds"] == v1["data"]["training_folds"]
    assert config["data"]["validation_fold"] == v1["data"]["validation_fold"]
    assert config["training"]["planned_fits"].startswith(str(9 * 36))


def test_parameter_counts_are_declared_correctly():
    from capsprom.search_spaces import CapsPromSearchSpace

    config = _load(CONFIG)
    space = CapsPromSearchSpace()
    for point in config["configurations"]:
        base = point["id"].split("-")[0]
        declared = config["sample"]["trainable_parameters"][base][point["primary_stride"]]
        assert space.parameter_count(point) == declared


def test_gates_are_closed_and_test_is_never_read():
    config = _load(CONFIG)
    gates = dict(config["execution_gates"])
    assert gates.pop("owner_config_approval") is True
    assert config["screening"]["status"] == "design_approved_execution_blocked"
    assert gates and not any(gates.values())
    assert config["screening"]["confirmatory_use_enabled"] is False
    assert config["data"]["test_partitions_read"] is False
    assert "datasets_pinned" not in config["data"]


def test_tracking_and_outputs_are_separate():
    config = _load(CONFIG)
    for other in (_load(V1), _load(V2)):
        for key in ("output_root", "tracking_uri", "experiment_name"):
            assert config["execution"][key] != other["execution"][key]


@pytest.mark.parametrize(
    "path_key, sha_key",
    [
        ("screening_v1", "screening_v1_sha256"),
        ("screening_v2", "screening_v2_sha256"),
        ("evaluation_protocol", "evaluation_protocol_sha256"),
        ("eligibility_manifest", "eligibility_manifest_sha256"),
        ("training_contract", "training_contract_sha256"),
        ("materialization_record", "materialization_record_sha256"),
    ],
)
def test_config_pins_match(path_key, sha_key):
    inherits = _load(CONFIG)["inherits"]
    assert _sha256(ROOT / inherits[path_key]) == inherits[sha_key]


def test_all_36_contract_datasets_are_screened_and_v1_files_are_identical():
    import json

    from capsprom.g3_screening import screened_entries

    config = _load(CONFIG)
    contract = _load(ROOT / config["inherits"]["training_contract"])
    assert len(screened_entries(config, contract)) == 36
    records = ROOT / "manifests/provenance"
    v1 = json.loads((records / "prokaryotic_orig_common_training_v1_materialization/materialization.json").read_text())
    v2 = json.loads((records / "prokaryotic_orig_common_training_v2_materialization/materialization.json").read_text())
    assert len(v1["datasets"]) == 13
    for dataset_id, files in v1["datasets"].items():
        for kind in ("train", "fold_manifest"):
            assert files[kind]["sha256"] == v2["datasets"][dataset_id][kind]["sha256"]


def test_every_point_builds_a_training_config():
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.g3_screening import point_contract, resolved_config

    config = resolved_config(CONFIG, ROOT)
    for point in config["configurations"]:
        _canonical_training_config(point_contract(config, point), 42, ROOT / "unused")


def test_screening_release_targets_this_config(tmp_path):
    from capsprom.g3_screening import check_screening_release

    path = ROOT / "configs" / "capsprom_g3_screening_v3_release_v1.yaml"
    release = _load(path)
    scope = release["scope"]
    config = _load(CONFIG)
    assert scope["screening_config_sha256"] == _sha256(CONFIG)
    assert scope["training_contract_sha256"] == config["inherits"]["training_contract_sha256"]
    assert scope["materialization_record_sha256"] == config["inherits"]["materialization_record_sha256"]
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
