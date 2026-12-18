"""The second local G3 study: its pins, and that it repeats v1 with one change (R-1063).

The contract's claim is `what_changes_from_v1`: the search space, and nothing else. These
tests hold it to that, block by block, against the v1 contract itself.
"""

import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.search_spaces import CapsPromSearchSpace

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "capsprom_g3_local_study_v2.yaml"
V1 = ROOT / "configs" / "capsprom_g3_local_study_v1.yaml"
PINS = [
    "frozen_space", "previous_study", "dimension_screening", "training_contract",
    "materialization_record", "evaluation_protocol", "reference_configuration",
]  # fmt: skip


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("key", PINS)
def test_pins_match(key):
    inherits = _load(CONFIG)["inherits"]
    assert hashlib.sha256((ROOT / inherits[key]).read_bytes()).hexdigest() == inherits[f"{key}_sha256"]


def test_the_search_protocol_is_v1s_but_for_the_space():
    """D4, D5, D6 and D9 are not re-decided here; a drift in any of them is a different study."""

    v2, v1 = _load(CONFIG)["search"], _load(V1)["search"]
    assert {key for key in v1 if v1[key] != v2.get(key)} == {"space"}
    assert "capsprom_g3_frozen_space_v2.yaml" in v2["space"]
    assert (v2["sampler_seed"], v2["trials_k"], v2["startup_trials_s"], v2["workers"]) == (20261110, 50, 10, 1)
    assert v2["starting_trials"] == [] and v2["multivariate"] is True


def test_data_and_training_are_v1s_but_for_the_fixed_axes():
    config, v1 = _load(CONFIG), _load(V1)
    assert config["data"] == v1["data"]
    assert {key for key in v1["training"] if v1["training"][key] != config["training"][key]} == {"fixed_axes"}
    assert "output_dim is no longer fixed" in config["training"]["fixed_axes"]
    contract = _load(ROOT / config["inherits"]["training_contract"])["training"]["established"]
    for key in ("maximum_epochs", "patience", "epoch_rule"):
        assert config["training"][key] == contract[key]


def test_the_final_fits_of_v1_are_not_part_of_this_contract():
    """They belong to the refit stage (S3), which this contract only names."""

    config = _load(CONFIG)
    assert "final_fits" not in config and "final_fits" in _load(V1)
    assert "S3" in config["cascade"]["refit_and_test"]


def test_the_pinned_space_is_the_one_with_the_axis():
    config = _load(CONFIG)
    frozen = _load(ROOT / config["inherits"]["frozen_space"])["frozen_space"]
    space = CapsPromSearchSpace(**{k: tuple(v) for k, v in frozen.items()})
    assert space.dimensions == 11 and space.axes[-1] == "output_dim"
    v1_frozen = _load(ROOT / _load(V1)["inherits"]["frozen_space"])["frozen_space"]
    assert CapsPromSearchSpace(**{k: tuple(v) for k, v in v1_frozen.items()}).dimensions == 10


def test_only_the_owner_gate_is_open_and_no_test_partition_is_read():
    config = _load(CONFIG)
    assert config["study"]["status"] == "approved"
    gates = dict(config["execution_gates"])
    assert gates.pop("owner_study_approval") is True
    assert gates and not any(gates.values())
    assert config["data"]["test_partitions_read_by_the_search"] is False
    assert config["lock"]["test_used_for_selection"] is False
    assert config["study"]["confirmatory_use_enabled"] is False


def test_every_search_release_targets_this_contract_and_opens_only_the_search(tmp_path):
    """A release may open search_enabled for this contract's hash, and nothing else."""

    from capsprom.recon_global import check_release

    releases = sorted(ROOT.glob("configs/capsprom_g3_local_study_v2_search_release_*.yaml"))
    config = _load(CONFIG)
    digest = hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    assert releases or config["execution_gates"]["search_enabled"] is False
    for path in releases:
        release = _load(path)
        scope = release["scope"]
        assert scope["study_contract_sha256"] == digest
        for key in ("frozen_space", "training_contract", "materialization_record"):
            assert scope[f"{key}_sha256"] == config["inherits"][f"{key}_sha256"]
        assert list(release["execution_gates"]) == ["search_enabled"]
        if release["release"]["status"] == "draft_pending_owner_authorization":
            assert release["execution_gates"]["search_enabled"] is False
            with pytest.raises(ValueError, match="does not open"):
                check_release(path, "study_contract_sha256", digest, "search_enabled")
            release["execution_gates"]["search_enabled"] = True
            opened = tmp_path / path.name
            opened.write_text(yaml.safe_dump(release), encoding="utf-8")
            check_release(opened, "study_contract_sha256", digest, "search_enabled")
        else:
            check_release(path, "study_contract_sha256", digest, "search_enabled")


def test_the_release_probes_the_cost_before_it_commits_the_rest():
    """R-991: no rate is carried across models, so the run measures its own first."""

    for path in sorted(ROOT.glob("configs/capsprom_g3_local_study_v2_search_release_*.yaml")):
        probe = _load(path)["timing_probe"]
        assert "--max-fits" in probe["command"] and "--dataset" in probe["command"]
        assert "--study configs/capsprom_g3_local_study_v2.yaml" in " ".join(probe["command"].split())
        assert probe["report_before_continuing"] and probe["stop_rule"]
