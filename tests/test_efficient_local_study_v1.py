from pathlib import Path

import pytest
import torch
import yaml

from capsprom.efficient_local import EfficientSearchSpace, load_efficient_study
from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.capsprom_efficient import build_efficient
from capsprom.neural_training import NeuralTrainingConfig

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "configs" / "efficient_capsprom_local_study_v1.yaml"
G3 = ROOT / "configs" / "capsprom_g3_local_study_v1.yaml"
FROZEN = ROOT / "configs" / "capsprom_g3_frozen_space_v1.yaml"
SAME_SEARCH = ("sampler", "multivariate", "sampler_seed", "workers", "trials_k", "startup_trials_s",
               "starting_trials", "trial_unit", "criterion", "pruning", "failed_trial")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_the_search_protocol_and_training_rules_are_those_of_g3() -> None:
    study, g3 = _load(STUDY), _load(G3)

    for key in SAME_SEARCH:
        assert study["search"][key] == g3["search"][key], key
    for key in ("selection_seed", "maximum_epochs", "patience"):
        assert study["training"][key] == g3["training"][key], key
    assert study["lock"]["rule"].startswith("rule B of M-17")
    assert study["execution_gates"] == {"owner_study_approval": True, "search_enabled": False,
                                        "test_evaluation_enabled": False}


def test_the_space_is_the_g3_frozen_space_with_a_wider_learning_rate() -> None:
    space, frozen = _load(STUDY)["search"]["space"], _load(FROZEN)["frozen_space"]

    assert set(space) == set(frozen)
    changed = {key for key in space if space[key] != frozen[key]}
    assert changed == {"learning_rate", "routing_iterations", "routing_gradient_modes"}
    assert space["learning_rate"] == [0.0001, 0.001]
    assert space["learning_rate"][0] < frozen["learning_rate"][0] < frozen["learning_rate"][1] < space["learning_rate"][1]


def test_the_study_loads_three_datasets_and_the_s2g_model() -> None:
    study = load_efficient_study(STUDY, ROOT)

    assert study.model_name == "capsprom_effcaps_pool_gain"
    assert len(study.datasets) == 3
    settings = study.settings(study.datasets[0])
    assert (settings.trials, settings.startup_trials, settings.folds, settings.lock_delta) == (50, 10, 5, 0.01)
    with pytest.raises(ValueError, match="search_enabled is closed"):
        study.gate("search_enabled", None)


@pytest.mark.parametrize("corner", [0.0, 1.0])
def test_parameter_counts_match_the_built_model_at_the_corners(corner: float) -> None:
    space = load_efficient_study(STUDY, ROOT).space()
    config = space.decode([corner] * space.dimensions)
    assert space.decode(space.encode(config)) == config
    capsule = CapsPromConfig(output_capsules=2, output_dim=16, decoder_mode="disabled",
                             **{axis: config[axis] for axis in space.base_axes[:8]})
    model = build_efficient(space.model_name, capsule)
    assert space.parameter_count(config) == sum(p.numel() for p in model.parameters() if p.requires_grad)
    with torch.no_grad():
        scores = model(torch.nn.functional.one_hot(torch.randint(0, 4, (2, 81)), 4).float()).scores
    assert scores.shape == (2, 2) and torch.isfinite(scores).all()


def test_the_space_counts_differ_from_capsprom() -> None:
    space = EfficientSearchSpace(model_name="capsprom_effcaps_pool_gain")
    config = space.decode([0.5] * space.dimensions)
    from capsprom.search_spaces import CapsPromSearchSpace

    assert space.parameter_count(config) != CapsPromSearchSpace().parameter_count(config)


def test_the_fit_swaps_the_model_and_keeps_everything_else(tmp_path: Path) -> None:
    if not (ROOT / "data/interim/prokaryotic_orig_common_training_v2").exists():
        pytest.skip("materialized training files are local data, not in git")
    study = load_efficient_study(STUDY, ROOT)
    fit = study.fit(ROOT, device="cpu")
    base = NeuralTrainingConfig(model_name="capsprom_basic", random_seed=42, validation_fraction=0.2, batch_size=32,
                                learning_rate=1e-3, maximum_epochs=2, patience=1,
                                checkpoint_path=tmp_path / "m.pt", state_path=tmp_path / "s.json",
                                capsule=CapsPromConfig(decoder_mode="disabled"), reconstruction_weight=0.0)
    adjusted = fit.adjust(base)

    assert adjusted.model_name == "capsprom_effcaps_pool_gain"
    assert (adjusted.capsule, adjusted.learning_rate, adjusted.batch_size) == (base.capsule, 1e-3, 32)
    assert fit.seed == 42 and set(fit.datasets) == set(study.datasets)
    with pytest.raises(ValueError, match="CapsProm engine config"):
        fit.adjust(adjusted)


def test_the_search_release_targets_the_study_and_opens_only_the_search() -> None:
    import hashlib

    from capsprom.recon_global import check_release

    path = ROOT / "configs" / "efficient_capsprom_local_study_v1_search_release_v1.yaml"
    release = _load(path)
    digest = hashlib.sha256(STUDY.read_bytes()).hexdigest()
    study = _load(STUDY)

    assert release["scope"]["study_contract_sha256"] == digest
    for key in ("frozen_space", "training_contract", "materialization_record"):
        assert release["scope"][f"{key}_sha256"] == study["inherits"][f"{key}_sha256"], key
    assert set(release["execution_gates"]) == {"search_enabled"}
    if release["release"]["status"] == "authorized":
        assert check_release(path, "study_contract_sha256", digest, "search_enabled") == \
            hashlib.sha256(path.read_bytes()).hexdigest()
    else:
        assert release["execution_gates"]["search_enabled"] is False
        with pytest.raises(ValueError, match="does not open search_enabled"):
            check_release(path, "study_contract_sha256", digest, "search_enabled")
