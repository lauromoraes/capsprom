from pathlib import Path

import pytest
import yaml

from capsprom.modeling_pilot import ARMS, arm_config, decide, permutation_seed, run_unit, unit_key
from capsprom.models.capsprom_variants import VARIANT_MODELS

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_p_v1.yaml"


def _config():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def test_contract_is_closed_and_matches_the_design():
    config = _config()
    assert config["execution_gates"]["training_enabled"] is False
    assert tuple(config["design"]["arms"]) == ARMS
    assert config["design"]["seeds"] == [42, 43, 44] and config["design"]["fits"] == 7 * 3 * 3 * 5
    assert {spec["model_name"] for arm, spec in config["arms"].items() if arm != "A0"} == set(VARIANT_MODELS) - {"capsprom_embed_k2_fast"}


@pytest.mark.parametrize("arm", ARMS)
def test_every_arm_builds_on_the_reference(arm, tmp_path):
    if arm == "A3" and not (ROOT / "data/raw/references/normalized-dinuc.tsv").exists():
        pytest.skip("reference property tables are local data, not in git")
    config = _config()
    job = arm_config(config, ROOT, arm, 42, 3, tmp_path, "cpu")
    reference = arm_config(config, ROOT, "A0", 42, 3, tmp_path, "cpu")
    assert job.model_name == config["arms"][arm]["model_name"]
    for field in ("batch_size", "learning_rate", "maximum_epochs", "patience", "capsule", "random_seed"):
        assert getattr(job, field) == getattr(reference, field)
    if arm == "A6":
        assert job.capsprom_variant.permutation_seed == permutation_seed(42, 3) == 42003
    if arm == "A3":
        assert len(job.capsprom_variant.property_table) == 16
        assert len(job.capsprom_variant.property_table[0]) == 38


def _plan(scores):
    units = []
    for (dataset, arm, seed), value in scores.items():
        units.append({"key": unit_key(dataset, arm, seed), "dataset_id": dataset, "arm": arm, "seed": seed,
                      "jobs": {f"fold{k}": {"status": "completed", "best_validation_mcc": value} for k in range(5)}})
    return {"datasets": [{"dataset_id": d} for d in ("s", "m", "l")], "units": units}


def test_promotion_rule():
    base = {"s": 0.50, "m": 0.60, "l": 0.70}
    shifts = {"A0": (0, 0, 0), "A1": (0.02, 0.02, 0), "A2": (0.02, 0.0, 0.02), "A3": (0.02, 0.02, -0.02),
              "A4": (0.03, 0.03, 0.0), "A5": (0.0, 0.0, 0.0), "A6": (0.025, 0.0, 0.0)}
    scores = {(d, arm, seed): base[d] + shifts[arm][i]
              for arm in ARMS for seed in (42, 43, 44) for i, d in enumerate(("s", "m", "l"))}
    result = decide(_plan(scores), _config())
    promoted = result["promoted"]
    assert promoted["A2"] is True and promoted["A1"] is True  # A1 rides along with A2
    assert promoted["A3"] is False  # -0.02 in the third dataset
    assert promoted["A4"] is False  # beats A0 but not A6 in two datasets
    assert promoted["A5"] is False
    assert "A6_vs_A0" in result["readings_only"]


def test_incomplete_cells_give_no_verdict():
    scores = {(d, arm, 42): 0.5 for arm in ARMS for d in ("s", "m", "l")}
    del scores[("l", "A2", 42)]
    assert decide(_plan(scores), _config())["promoted"]["A2"] is None


def test_runner_refuses_without_a_release(tmp_path):
    with pytest.raises(ValueError, match="blocked"):
        run_unit(CONFIG, ROOT, tmp_path, "any")


def test_release_pins_the_contract_and_opens_only_training():
    import hashlib

    release = yaml.safe_load((ROOT / "configs/modeling_pilot_p_release_v1.yaml").read_text(encoding="utf-8"))
    assert release["scope"]["pilot_config_sha256"] == hashlib.sha256(CONFIG.read_bytes()).hexdigest()
    assert release["execution_gates"] == {"training_enabled": True}  # authorized, R-228
    assert release["release"]["status"] == "authorized"
