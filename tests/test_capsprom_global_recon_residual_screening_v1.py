import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study, model_contract
from capsprom.search_spaces import CapsPromSearchSpace

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "configs/capsprom_global_recon_residual_screening_v1.yaml"
CONTRACT = yaml.safe_load(PATH.read_text(encoding="utf-8"))


def _sha(relative):
    return hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()


def test_pins_match_their_files():
    inherits = CONTRACT["inherits"]
    for key in ("e15_study", "training_contract", "dependency_manifest", "screening_sample", "stride_screening"):
        assert _sha(inherits[key]) == inherits[f"{key}_sha256"]
    e15 = yaml.safe_load((ROOT / inherits["e15_study"]).read_text(encoding="utf-8"))["inherits"]
    for key in ("training_contract", "dependency_manifest", "screening_sample"):
        assert inherits[key] == e15[key]
    for key in ("stage_1_plan", "stride_screening_plan"):
        if (ROOT / inherits[key]).exists():
            assert _sha(inherits[key]) == inherits[f"{key}_sha256"]
    stride = yaml.safe_load((ROOT / inherits["stride_screening"]).read_text(encoding="utf-8"))
    assert stride["inherits"]["stage_1_plan_sha256"] == inherits["stage_1_plan_sha256"]


def test_configurations_are_the_bases_with_only_the_blocks_changed():
    sample = yaml.safe_load((ROOT / CONTRACT["inherits"]["screening_sample"]).read_text(encoding="utf-8"))
    base = {c["id"]: c for c in sample["configurations"]}
    stage = CONTRACT["stage_1_screening"]
    assert stage["values"] == [0, 1, 2]
    space = CapsPromSearchSpace(stem_residual_blocks=(0, 1, 2))
    expected = []
    for member in stage["base_configurations"]:
        for blocks in stage["values"]:
            suffix = "" if blocks == 0 else f"-res{blocks}"
            config = {**base[member], "id": member + suffix, "stem_residual_blocks": blocks}
            expected.append(config)
            point = {k: v for k, v in config.items() if k != "id"}
            assert space.parameter_count(point) == stage["trainable_parameters"][member][blocks]
            filters = point["convolution_filters"]
            assert (
                stage["trainable_parameters"][member][blocks] - stage["trainable_parameters"][member][0]
                == blocks * (6 * filters**2 + 2 * filters)
            )
    assert CONTRACT["configurations"] == expected
    assert stage["planned_fits"].startswith(f"{len(expected) * 30} ")


def test_runner_carries_the_blocks_to_the_model():
    training = {"runner_contract_version": 6, "device": "cpu", "maximum_epochs": 50, "patience": 15}
    for config in CONTRACT["configurations"]:
        point = {k: v for k, v in config.items() if k != "id"}
        architecture = model_contract("capsprom", point, training)["model"]["architecture"]
        assert architecture["stem_residual_blocks"] == config["stem_residual_blocks"]


def test_it_loads_as_an_e15_contract_with_its_own_sample_and_stays_closed():
    study = load_study(PATH, ROOT)
    e15 = load_study(ROOT / CONTRACT["inherits"]["e15_study"], ROOT)
    assert study.model == "capsprom" and study.identities == e15.identities and study.weights == e15.weights
    assert study.screening_configurations(ROOT) == CONTRACT["configurations"]
    assert study.output_root == ROOT / CONTRACT["execution"]["output_root"]
    assert int(study.e15["stage_1_screening"]["seed"]) == int(e15.e15["stage_1_screening"]["seed"])
    assert CONTRACT["study"]["status"] == "design_approved_execution_blocked"
    assert CONTRACT["execution_gates"] == {"owner_study_approval": True, "screening_enabled": False, "search_enabled": False}
    with pytest.raises(ValueError, match="closed"):  # approved in design, still needs a release
        study.gate("screening_enabled", None)
