from pathlib import Path

import numpy as np
import pytest
import torch

from capsprom.models.capsprom import CapsPromConfig
from capsprom.models.capsprom_efficient import EfficientCapsProm
from capsprom.models.content_pool import ContentCapsProm
from capsprom.sparse_content_stage1 import (
    FIXED_START,
    MINUS_10,
    MINUS_35,
    build_model,
    covering_positions,
    fit_unit,
    load_contract,
    make_data,
    shift_consistency,
    shift_sequences,
    synthetic_set,
    units,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/sparse_content_stage1_v1.yaml"
SMALL = CapsPromConfig(convolution_filters=8, convolution_kernel=9, primary_channels=3, primary_dim=4,
                       primary_kernel=11, primary_stride=1, decoder_mode="disabled")  # fmt: skip


def test_contract_arms_and_units():
    contract = load_contract(CONFIG)
    assert len(contract["design"]["arms"]) == 17
    assert len(units(contract)) == contract["design"]["fits"] == 306


def test_generator_plants_only_the_stated_motifs():
    for condition in ("fixed", "shift_decoy", "two_motif"):
        data = synthetic_set(condition, 200, seed=1)
        for sequence, label, true in zip(
            data["sequences"], data["labels"], data["true_starts"], strict=True
        ):
            assert len(sequence) == 81
            full = sequence.count(MINUS_10) + sequence.count(MINUS_35)
            if condition == "two_motif":
                assert full == 2 if label else full == 1
                assert len(true) == (2 if label else 0)
            else:
                assert full == label
                assert all(sequence[s : s + 6] == MINUS_10 for s in true)
            if condition == "fixed" and label:
                assert true == [FIXED_START]


def test_shift_sequences_moves_the_window():
    (right,) = shift_sequences(["ACGT" * 20 + "A"], 2, seed=0)
    (left,) = shift_sequences(["ACGT" * 20 + "A"], -2, seed=0)
    assert right[2:] == ("ACGT" * 20 + "A")[:-2] and left[:-2] == ("ACGT" * 20 + "A")[2:]


def test_shift_consistency_separates_mask_from_moving_map():
    rng = np.random.default_rng(0)
    m0 = rng.random((5, 2, 30))
    assert np.allclose(shift_consistency(m0, m0, 3), 0.0)  # a fixed map
    moved = np.zeros_like(m0)
    moved[..., 3:] = m0[..., :-3]
    assert np.allclose(shift_consistency(m0, moved, 3), 1.0)  # a map that moves with the sequence


def test_covering_positions_hold_the_motif():
    covered = covering_positions(40, SMALL, 63)
    assert covered == list(range(40 - (9 + 10 - 6), 41))


def test_t3_options_match_sparsecapsprom():
    torch.manual_seed(0)
    reference = EfficientCapsProm("sparsecapsprom", SMALL)
    content = ContentCapsProm(SMALL)
    state = reference.state_dict()
    content.load_state_dict(state, strict=False)
    with torch.no_grad():
        content.digit_capsules.weight.copy_(reference.digit_capsules.weight)
        content.digit_capsules.bias.copy_(torch.randn_like(reference.digit_capsules.bias))
        reference.digit_capsules.bias.copy_(content.digit_capsules.bias)
        content.digit_capsules.log_gain.copy_(reference.digit_capsules.log_gain)
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (3, 81)), 4).float()
    assert torch.allclose(content(x).scores, reference(x).scores, atol=1e-6)


@pytest.mark.parametrize("arm", sorted(load_contract(CONFIG)["design"]["arms"]))
def test_every_arm_runs_forward_and_backward(arm):
    model = build_model(load_contract(CONFIG)["design"]["arms"][arm], SMALL)
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (4, 81)), 4).float()
    scores = model(x).scores
    assert scores.shape == (4, 2) and torch.isfinite(scores).all()
    scores.sum().backward()


def test_one_fit_reports_the_diagnostics():
    contract = load_contract(CONFIG)
    design = contract["design"]
    design.update(capsule={k: getattr(SMALL, k) for k in design["capsule"]}, train_sizes=[64], valid_size=32,
                  readout_size=32)  # fmt: skip
    design["training"].update(max_epochs=2, patience=1)
    design["diagnostics"].update(shift_rows=8)
    data = make_data(contract)
    unit = {"unit": "u", "condition": "shift_decoy", "arm": "C5", "train_size": 64, "seed": 42}
    record = fit_unit(contract, unit, data, "cpu")
    for key in (
        "readout_mcc",
        "row_distance_median",
        "localization_mass",
        "shift_consistency_median",
        "gain",
    ):
        assert key in record
    assert 0.0 <= record["localization_mass"] <= 1.0
