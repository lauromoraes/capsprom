import hashlib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_local_study_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "key", ["frozen_space", "training_contract", "materialization_record", "evaluation_protocol", "reference_configuration"]
)
def test_pins_match(key):
    inherits = _load(CONFIG)["inherits"]
    assert hashlib.sha256((ROOT / inherits[key]).read_bytes()).hexdigest() == inherits[f"{key}_sha256"]


def test_search_settings_follow_the_protocol_and_d9():
    search = _load(CONFIG)["search"]
    assert search["sampler"] == "optuna_tpe" and search["multivariate"] is True
    assert (search["sampler_seed"], search["trials_k"], search["startup_trials_s"], search["workers"]) == (20261110, 50, 10, 1)
    assert search["starting_trials"] == []
    assert search["pruning"]["rungs"] == [2, 4, 5]


def test_training_and_final_fits_match_the_training_contract():
    config = _load(CONFIG)
    contract = _load(ROOT / config["inherits"]["training_contract"])
    neural = contract["training"]["established"]
    seeds = contract["seeds"]["established"]
    assert config["final_fits"]["seeds"] == seeds["run_seeds"]
    assert config["training"]["selection_seed"] == 42 and 42 in seeds["run_seeds"]
    for key in ("maximum_epochs", "patience", "epoch_rule"):
        assert config["training"][key] == neural[key]


def test_space_builds_and_reference_is_outside():
    from capsprom.search_spaces import CapsPromSearchSpace

    frozen = _load(ROOT / _load(CONFIG)["inherits"]["frozen_space"])["frozen_space"]
    space = CapsPromSearchSpace(**{k: tuple(v) for k, v in frozen.items()})
    assert space.dimensions == 10
    reference = _load(ROOT / "configs/capsprom_basic_canonical_gpu_execution_v4.yaml")
    assert not frozen["learning_rate"][0] <= reference["training"]["learning_rate"] <= frozen["learning_rate"][1]


def test_every_gate_is_closed_and_test_is_not_read():
    config = _load(CONFIG)
    assert config["study"]["status"] == "design_approved_execution_blocked"
    gates = dict(config["execution_gates"])
    assert gates.pop("owner_study_approval") is True
    assert gates and not any(gates.values())
    assert config["data"]["test_partitions_read_by_the_search"] is False
    assert config["lock"]["test_used_for_selection"] is False


def test_search_release_targets_this_contract(tmp_path):
    from capsprom.recon_global import check_release

    path = ROOT / "configs" / "capsprom_g3_local_study_v1_search_release_v1.yaml"
    release = _load(path)
    scope = release["scope"]
    config = _load(CONFIG)
    digest = hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    assert scope["study_contract_sha256"] == digest
    for key in ("frozen_space", "training_contract", "materialization_record"):
        assert scope[f"{key}_sha256"] == config["inherits"][f"{key}_sha256"]
    assert list(release["execution_gates"]) == ["search_enabled"]
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert release["execution_gates"]["search_enabled"] is False
        with pytest.raises(ValueError, match="does not open"):
            check_release(path, "study_contract_sha256", digest, "search_enabled")
        release["execution_gates"]["search_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        check_release(opened, "study_contract_sha256", digest, "search_enabled")
    else:
        check_release(path, "study_contract_sha256", digest, "search_enabled")
