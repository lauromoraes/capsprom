import dataclasses
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from capsprom.dropout_pilot import ARMS, adjust_for, curve_facts, load_pilot, run  # noqa: E402
from capsprom.models.capsprom import CapsProm, CapsPromConfig, require_original_stem_and_votes  # noqa: E402
from capsprom.neural_training import NeuralTrainingConfig, _serializable_contract  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_dropout_pilot_v1.yaml"
CAPSULE = CapsPromConfig(
    sequence_length=28, convolution_filters=8, primary_channels=2, primary_dim=4,
    output_capsules=2, output_dim=4, decoder_hidden=(8, 8), routing_iterations=1,
    decoder_mode="disabled",
)  # fmt: skip


def _config(tmp_path: Path, **capsule) -> NeuralTrainingConfig:
    return NeuralTrainingConfig(
        model_name="capsprom_basic", random_seed=42, validation_fraction=0.2, batch_size=8,
        learning_rate=0.001, maximum_epochs=2, patience=2, checkpoint_path=tmp_path / "best.pt",
        state_path=tmp_path / "state.json", capsule=dataclasses.replace(CAPSULE, **capsule),
        reconstruction_weight=0.0,
    )  # fmt: skip


def test_default_keeps_the_model_and_the_payload(tmp_path):
    assert "stem_dropout" not in _serializable_contract(_config(tmp_path))["capsule"]
    assert _serializable_contract(_config(tmp_path, stem_dropout=0.2))["capsule"]["stem_dropout"] == 0.2
    torch.manual_seed(0)
    plain = CapsProm(CAPSULE)
    torch.manual_seed(0)
    dropped = CapsProm(dataclasses.replace(CAPSULE, stem_dropout=0.3))
    assert all(torch.equal(a, b) for a, b in zip(plain.state_dict().values(), dropped.state_dict().values()))
    with pytest.raises(ValueError, match="stem_dropout"):
        dataclasses.replace(CAPSULE, stem_dropout=1.0)
    with pytest.raises(ValueError, match="no stem dropout"):
        require_original_stem_and_votes(dataclasses.replace(CAPSULE, stem_dropout=0.1), "a variant")


def test_dropout_acts_in_training_only():
    torch.manual_seed(0)
    model = CapsProm(dataclasses.replace(CAPSULE, stem_dropout=0.5))
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (6, 28)), 4).float()
    model.eval()
    assert torch.equal(model(x).scores, model(x).scores)
    model.train()
    assert not torch.equal(model(x).scores, model(x).scores)


def test_contract_loads_and_arms_set_f1_and_dropout(tmp_path):
    load_pilot(CONTRACT, ROOT)
    config = adjust_for(ARMS["stem-0.2"])(_config(tmp_path))
    assert config.capsule.vote_scaling == "inverse_sqrt" and config.capsule.stem_dropout == 0.2
    assert adjust_for(ARMS["none"])(_config(tmp_path)).capsule.stem_dropout == 0.0


def test_run_refuses_without_a_release():
    with pytest.raises(ValueError, match="not approved|training_enabled is closed"):
        run(CONTRACT, ROOT, release_path=None)


def test_curve_facts():
    curve = [{"epoch": e, "validation_mcc": m} for e, m in enumerate([0.0] * 6 + [0.5] + [0.4] * 20, 1)]
    assert curve_facts(curve) == {"late_start": True, "drop_after_best": pytest.approx(-0.1)}
    early = [{"epoch": 1, "validation_mcc": 0.3}, {"epoch": 2, "validation_mcc": 0.6}]
    assert curve_facts(early) == {"late_start": False, "drop_after_best": None}


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    import hashlib

    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/capsprom_dropout_pilot_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("contract", "training_contract", "materialization_record"):
        assert hashlib.sha256((ROOT / scope[key]).read_bytes()).hexdigest() == scope[f"{key}_sha256"]
    digest = scope["contract_sha256"]
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open training_enabled"):
            check_release(path, "contract_sha256", digest, "training_enabled")
        release["execution_gates"]["training_enabled"] = True
        path = tmp_path / "authorized.yaml"
        path.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert check_release(path, "contract_sha256", digest, "training_enabled")
    release["execution_gates"]["test_evaluation_enabled"] = True
    (tmp_path / "both.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        check_release(tmp_path / "both.yaml", "contract_sha256", digest, "training_enabled")
