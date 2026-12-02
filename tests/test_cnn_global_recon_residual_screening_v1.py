import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "configs/cnn_global_recon_residual_screening_v1.yaml"
CONTRACT = yaml.safe_load(PATH.read_text(encoding="utf-8"))
TWIN = yaml.safe_load((ROOT / CONTRACT["inherits"]["e15_twin"].split()[0]).read_text(encoding="utf-8"))


def _sha(relative):
    return hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()


def test_pins_match_their_files():
    inherits = CONTRACT["inherits"]
    for key in ("e16_study", "e16_screening_release", "e15_study", "training_contract"):
        assert _sha(inherits[key]) == inherits[f"{key}_sha256"]
    e16 = yaml.safe_load((ROOT / inherits["e16_study"]).read_text(encoding="utf-8"))["inherits"]
    for key in ("e15_study", "e15_study_sha256", "training_contract", "training_contract_sha256"):
        assert inherits[key] == e16[key]


def test_values_and_rule_are_those_of_the_e15_twin():
    stage, twin = CONTRACT["stage_1_screening"], TWIN["stage_1_screening"]
    assert stage["varied_axis"] == twin["varied_axis"] == "stem_residual_blocks"
    assert stage["values"] == twin["values"] == [0, 1, 2]
    for key in ("training_folds", "validation_fold", "test_partitions_read", "seed", "epoch_rule"):
        assert stage[key] == twin[key]
    assert CONTRACT["readout"]["fixed_before_any_score"] is True
    assert "-0.01" in CONTRACT["readout"]["rule"] and "-0.01" in TWIN["readout"]["rule"]


def test_it_loads_as_an_e16_draft_with_the_lean_set_and_opens_nothing():
    from capsprom.search_spaces import CnnSearchSpace
    from scripts.analyze_e16_residual_screening import configurations

    study = load_study(PATH, ROOT)
    e16 = load_study(ROOT / CONTRACT["inherits"]["e16_study"], ROOT)
    assert study.model == "cnn" and study.identities == e16.identities and study.weights == e16.weights
    assert study.output_root == ROOT / CONTRACT["execution"]["output_root"]
    stage = CONTRACT["stage_1_screening"]
    listed = study.screening_configurations(ROOT)
    assert listed == configurations(stage["members"], e16.screening_configurations(ROOT))
    assert stage["planned_fits"].startswith(f"{len(listed) * len(study.identities)} ")
    space = CnnSearchSpace(stem_residual_blocks=(0, 1, 2))
    for c in listed:
        member = c["id"].partition("-res")[0]
        assert stage["trainable_parameters"][member][c["stem_residual_blocks"]] == space.parameter_count(c)
    assert CONTRACT["study"]["status"] == "draft_pending_owner_approval"
    assert not any(CONTRACT["execution_gates"].values())
    with pytest.raises(ValueError, match="not approved"):
        study.gate("screening_enabled", None)


def test_release_draft_waits_for_the_completed_contract(tmp_path):
    path = ROOT / "configs/cnn_global_recon_residual_screening_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    assert scope["study_contract"] == "configs/cnn_global_recon_residual_screening_v1.yaml"
    assert scope["e16_study_contract_sha256"] == CONTRACT["inherits"]["e16_study_sha256"]
    assert scope["e15_study_contract_sha256"] == CONTRACT["inherits"]["e15_study_sha256"]
    assert scope["training_contract_sha256"] == CONTRACT["inherits"]["training_contract_sha256"]
    fits = len(CONTRACT["configurations"]) * len(load_study(PATH, ROOT).identities)
    assert scope["maximum_fits"].startswith(f"{fits} ")
    assert all(c["id"] in scope["configurations"] for c in CONTRACT["configurations"])
    if CONTRACT["execution_gates"]["owner_study_approval"] is not True:  # the contract is still a draft
        assert release["release"]["status"] == "draft_pending_owner_authorization"
        assert scope["study_contract_sha256"].startswith("PENDING")
        assert not any(release["execution_gates"].values())
        release["execution_gates"]["screening_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        study = load_study(PATH, ROOT)
        with pytest.raises(ValueError, match="not approved"):
            study.gate("screening_enabled", opened)
        from capsprom.recon_global import check_release

        with pytest.raises(ValueError, match="different contract"):
            check_release(opened, "study_contract_sha256", study.sha256, "screening_enabled")
