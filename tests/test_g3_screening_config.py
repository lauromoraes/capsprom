import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.models.capsprom import CapsPromConfig
from scripts.generate_g3_screening_sample import AXES, SEED, map_point, sample

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_screening_v1.yaml"


def _load() -> dict:
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def test_configurations_are_the_generated_sample():
    config = _load()
    assert config["configurations"] == sample()
    assert config["sample"]["seed"] == SEED
    assert config["sample"]["points"] == len(config["configurations"]) == 64


def test_execution_gates_are_closed_and_test_is_never_read():
    config = _load()
    gates = dict(config["execution_gates"])
    assert gates.pop("owner_config_approval") is True
    assert gates and not any(gates.values())
    assert config["screening"]["confirmatory_use_enabled"] is False
    assert config["data"]["test_partitions_read"] is False
    assert config["data"]["validation_fold"] not in config["data"]["training_folds"]


def test_training_contract_pin_matches():
    inherits = _load()["inherits"]
    digest = hashlib.sha256((ROOT / inherits["training_contract"]).read_bytes()).hexdigest()
    assert digest == inherits["training_contract_sha256"]


def test_seeds_follow_the_policy():
    config = _load()
    assert config["training"]["seed"] == 42
    assert config["sample"]["seed"] not in {20261110, 42}


def test_every_point_is_a_valid_model_inside_the_ranges():
    for point in _load()["configurations"]:
        architecture = {key: point[key] for key in AXES[:8]}
        CapsPromConfig(decoder_mode="disabled", **architecture)
        assert 64 <= point["convolution_filters"] <= 512 and point["convolution_filters"] % 32 == 0
        assert 1e-5 <= point["learning_rate"] <= 1e-3
        assert point["batch_size"] in {16, 32, 64, 128}


def test_mapping_reaches_both_ends():
    low = map_point([0.0] * len(AXES))
    high = map_point([0.999999] * len(AXES))
    assert (low["convolution_filters"], high["convolution_filters"]) == (64, 512)
    assert (low["convolution_kernel"], high["convolution_kernel"]) == (5, 21)
    assert (low["primary_channels"], high["primary_channels"]) == (8, 64)
    assert (low["routing_iterations"], high["routing_iterations"]) == (1, 5)
    assert (low["batch_size"], high["batch_size"]) == (16, 128)


def test_v1_releases_pin_the_config_and_contract_and_are_closed(tmp_path):
    from capsprom.data.common_training import check_materialization_release
    from capsprom.g3_screening import check_screening_release

    config_sha = hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    contract_path = ROOT / _load()["inherits"]["training_contract"]
    contract_sha = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    cases = [
        ("capsprom_g3_screening_v1_release_v1.yaml", "screening_enabled", check_screening_release, config_sha),
        ("prokaryotic_orig_common_training_v1_materialization_release_v1.yaml", "materialization_enabled",
         check_materialization_release, contract_sha),
    ]
    for name, gate, check, digest in cases:
        path = ROOT / "configs" / name
        release = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert release["scope"]["training_contract_sha256"] == contract_sha
        if release["release"]["status"] == "draft_pending_owner_authorization":
            assert not any(release["execution_gates"].values())
            with pytest.raises(ValueError, match="does not open"):
                check(path, digest)
            release["execution_gates"][gate] = True
            opened = tmp_path / name
            opened.write_text(yaml.safe_dump(release), encoding="utf-8")
            check(opened, digest)
        else:
            check(path, digest)
