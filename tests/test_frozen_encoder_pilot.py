"""The frozen-encoder capsule head pilot (R-807, R-808): contract, heads, extraction, training, readout."""

import json
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
np = pytest.importorskip("numpy")

from capsprom import frozen_encoder_pilot as pilot_module  # noqa: E402
from capsprom.features.dna_bert import token_embeddings  # noqa: E402
from capsprom.models.frozen_encoder_heads import ARMS, HIDDEN, TOKENS, build_head  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/frozen_encoder_capsule_head_pilot_v1.yaml"
DATASETS = ["a", "b", "c"]


def _pilot():
    return {"_sha256": pilot_module.CONTRACT_SHA256, "design": {"datasets": [{"dataset_id": d} for d in DATASETS]}}


def test_contract_pins_and_design():
    pilot = pilot_module.load_pilot(CONTRACT, ROOT)
    assert pilot["execution_gates"] == {"owner_design_approval": True, "training_enabled": False,
                                        "test_evaluation_enabled": False}  # fmt: skip
    assert {arm: pilot["arms"][arm]["parameters"] for arm in ARMS} == {
        arm: sum(p.numel() for p in build_head(arm, 0).parameters()) for arm in ARMS
    }


def test_heads_shapes_and_shared_primary_init():
    x = torch.randn(3, TOKENS, HIDDEN)
    assert build_head("linear_probe", 1)(x).shape == (3,)
    assert build_head("cnn_head", 1)(x).shape == (3,)
    capsule = build_head("capsule_head", 1)
    assert capsule(x).shape == (3, 2) and capsule.primary(x).shape == (3, 1088, 8)
    cnn = build_head("cnn_head", 1)
    assert torch.equal(cnn.primary_convolution.weight, capsule.primary_convolution.weight)


class _Tokenizer:
    def __call__(self, texts, return_tensors, padding):
        assert return_tensors == "pt" and padding is False
        length = len(texts[0].split()) + 2
        return {"input_ids": torch.arange(length).repeat(len(texts), 1)}


class _Model:
    def __call__(self, input_ids):
        hidden = input_ids[..., None].float().expand(-1, -1, 4)

        class Output:
            last_hidden_state = hidden

        return Output()


def test_token_embeddings_drop_cls_and_sep():
    out = token_embeddings(["ACGTACGTA", "TTTTTTTTT"], _Tokenizer(), _Model(), batch_size=1)
    assert out.shape == (2, 4, 4) and out.dtype == np.float32
    assert out[0, :, 0].tolist() == [1.0, 2.0, 3.0, 4.0]  # positions 0 and 5 were [CLS] and [SEP]
    with pytest.raises(ValueError, match="one token per k-mer"):
        token_embeddings(["ACGTACGTA", "ACGTACGTAC"], _Tokenizer(), _Model())


def test_steps_need_a_release(tmp_path):
    with pytest.raises(ValueError, match="no release"):
        pilot_module.run(_pilot(), tmp_path, release_path=None)
    with pytest.raises(ValueError, match="no release"):
        pilot_module.extract(_pilot(), ROOT, tmp_path, release_path=None)


def test_weights_must_match_the_register(tmp_path):
    for name in pilot_module.WEIGHT_FILES:
        (tmp_path / name).write_text("x")
    with pytest.raises(ValueError, match="differ from the register"):
        pilot_module.check_weights(tmp_path)


def _data(rows=40, seed=0):
    generator = np.random.default_rng(seed)
    labels = np.array([0, 1] * (rows // 2))
    embeddings = generator.normal(size=(rows, TOKENS, HIDDEN)).astype(np.float32)
    embeddings[labels == 1, :, 0] += 3.0  # separable
    folds = np.arange(rows) % 5
    return embeddings, labels, folds


@pytest.mark.parametrize("arm", ARMS)
def test_train_job_reads_fold_zero_and_writes_atomically(tmp_path, arm):
    embeddings, labels, folds = _data()
    result = pilot_module.train_job(arm, 42, embeddings, labels, folds, tmp_path, maximum_epochs=2, patience=1)
    assert result["validation_rows"] == 8 and result["training_rows"] == 32
    assert (tmp_path / "best.pt").exists() and json.loads((tmp_path / "result.json").read_text())["arm"] == arm
    again = pilot_module.train_job(arm, 42, embeddings, labels, folds, tmp_path / "again", maximum_epochs=2, patience=1)
    assert again["best_validation_mcc"] == result["best_validation_mcc"]


def test_f3_patience_waits_for_the_floor(tmp_path):
    embeddings, labels, folds = _data()
    labels[folds == 0] = 0  # one validation class: MCC stays 0, below the floor
    result = pilot_module.train_job("linear_probe", 42, embeddings, labels, folds, tmp_path, maximum_epochs=4, patience=1)
    assert result["best_validation_mcc"] < pilot_module.FLOOR and result["epochs_completed"] == 4


def test_plan_order_and_contract_check(tmp_path):
    state = pilot_module.plan(_pilot(), tmp_path)
    assert len(state["units"]) == 27
    assert [u["arm"] for u in state["units"][:9]] == ["linear_probe"] * 9
    assert [u["arm"] for u in state["units"][9:11]] == ["cnn_head", "capsule_head"]
    with pytest.raises(ValueError, match="hashes differ"):
        pilot_module.plan({**_pilot(), "_sha256": "other"}, tmp_path)


def _state(values):
    """values[(arm, dataset)] = the three seeds' scores."""

    return {"units": [{"arm": a, "dataset_id": d, "seed": s, "status": "completed", "best_validation_mcc": v}
                      for (a, d), scores in values.items() for s, v in zip(pilot_module.SEEDS, scores)]}  # fmt: skip


def _values(capsule, cnn=0.5, probe=0.3):
    return {**{("linear_probe", d): [probe] * 3 for d in DATASETS}, **{("cnn_head", d): [cnn] * 3 for d in DATASETS},
            **{("capsule_head", d): [c] * 3 for d, c in zip(DATASETS, capsule)}}  # fmt: skip


def test_decide_r1_and_r3():
    assert pilot_module.decide(_state(_values([0.52, 0.52, 0.5])))["r1"] == "capsules add something"
    assert pilot_module.decide(_state(_values([0.52, 0.52, 0.48])))["r1"] == "capsules add nothing"
    assert pilot_module.decide(_state(_values([0.51, 0.5, 0.5])))["r1"] == "capsules add nothing"
    collapsed = _values([0.52, 0.52, 0.5])
    collapsed[("capsule_head", "c")] = [0.0, 0.75, 0.75]  # same mean, one collapse
    assert pilot_module.decide(_state(collapsed))["r1"] == "capsules add nothing"
    floor = pilot_module.decide(_state(_values([0.2, 0.2, 0.2], cnn=0.2, probe=0.3)))
    assert not floor["r3_floor"]["passes"] and floor["r1"].startswith("reported, not read")
    comparator = {(s, "s20", d): 0.4 for s in pilot_module.SEEDS for d in DATASETS}
    r2 = pilot_module.decide(_state(_values([0.52, 0.52, 0.5])), comparator)["r2_capsule_minus_b0"]
    assert r2["s20"]["a"] == pytest.approx(0.12)


def test_decide_waits_for_every_fit():
    state = _state(_values([0.52, 0.52, 0.5]))
    state["units"][0]["status"] = "pending"
    assert pilot_module.decide(state)["decision"] == "incomplete"


def test_diagnostic_rows_are_fold_zero_and_fixed():
    folds = np.arange(2000) % 5
    rows = pilot_module.diagnostic_rows(folds)
    assert len(rows) == 256 and set(folds[rows]) == {0}
    assert np.array_equal(rows, pilot_module.diagnostic_rows(folds))
    geometry = pilot_module.capsule_geometry(build_head("capsule_head", 0), torch.randn(4, TOKENS, HIDDEN))
    assert 0.0 <= geometry["class_saturated_share"] <= 1.0
