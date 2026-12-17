import hashlib
import subprocess
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml

from capsprom.data.loading import sha256_file
from capsprom.models.motif_caps import MotifCapsNet
from capsprom.models.pgcaps import (
    BOX,
    MINUS_10,
    MINUS_35,
    R644,
    PGCapsNet,
    build_arm,
    sigma70_tss_set,
)
from capsprom.models.spacing_caps import NEGATIVE_SPACERS, POSITIVE_SPACERS, one_hot
from capsprom import pgcaps_synthetic as runner


def test_generator_shares_positions_and_determinism():
    sequences, labels, records = sigma70_tss_set(600, seed=3)
    assert labels.mean() == 0.5 and len(sequences[0]) == 81
    kinds = records["kind"][labels == 0]
    assert {kind: int((kinds == kind).sum()) for kind in set(kinds)} == {
        "wrong_spacer": 100,
        "one_box": 100,
        "background": 100,
    }
    positive = labels == 1
    assert set(records["spacer"][positive]) <= set(POSITIVE_SPACERS)
    assert set(records["spacer"][records["kind"] == "wrong_spacer"]) <= set(NEGATIVE_SPACERS)
    tss = records["tss"][positive]
    assert (tss == records["minus_10_start"][positive] + BOX - 1 + 7).all() and tss.max() <= 80
    assert (records["tss"][~positive] == -1).all()
    decoys = records["decoy_start"] >= 0
    assert 0.2 < decoys.mean() < 0.4
    for row in np.flatnonzero(decoys):
        starts = [records["minus_35_start"][row], records["minus_10_start"][row]]
        assert all(abs(records["decoy_start"][row] - s) >= BOX for s in starts if s >= 0)
    again = sigma70_tss_set(600, seed=3)
    assert again[0] == sequences and (again[1] == labels).all()


def test_generator_never_lets_a_decoy_change_the_label():
    # Background can form a box by chance (as in v1); the check is on the placed boxes only.
    _, labels, records = sigma70_tss_set(900, seed=5, mutation_rate=0.0, decoy_rate=1.0)
    assert (records["decoy_start"] >= 0).mean() > 0.95
    for row, label in enumerate(labels):
        boxes = [
            (records["minus_35_start"][row], MINUS_35),
            (records["minus_10_start"][row], MINUS_10),
        ]
        boxes = [(s, b) for s, b in boxes if s >= 0]
        if records["decoy_start"][row] >= 0:
            boxes.append((records["decoy_start"][row], records["decoy_box"][row]))
        m35 = [s for s, b in boxes if b == MINUS_35]
        m10 = [s for s, b in boxes if b == MINUS_10]
        assert sum(b - (a + BOX) in POSITIVE_SPACERS for a in m35 for b in m10) == label


def test_vote_kernel_peaks_at_the_predicted_position():
    model = PGCapsNet("length")
    assert torch.allclose(model.centre[:2], torch.tensor([18.5, 19.5]))
    with torch.no_grad():
        model.delta.copy_(torch.tensor([-10.0, 0.0, 5.0, 12.0]))
    kernel = model.kernel()  # [M, Q, T]
    for m, delta in enumerate((-10.0, 0.0, 5.0, 12.0)):
        q = 20
        peak = int(kernel[m, q].argmax())
        assert abs(peak - (model.centre[q].item() + delta)) <= 0.5
    assert torch.allclose(model.sigma(), torch.full((4,), 4.0))


def test_pg1_is_the_r644_model():
    x = one_hot(sigma70_tss_set(8, seed=0)[0])
    torch.manual_seed(7)
    reference = MotifCapsNet(motif_layer=True, sparse=False, position=False, window=9, dilation=4,
                             head={"logit": "cosine", "query": "learned", "pooling": "sum_sqrt_k"})  # fmt: skip
    torch.manual_seed(7)
    pg1 = build_arm("PG1")
    assert torch.equal(pg1(x), reference(x))
    assert R644["head"] == {"logit": "cosine", "query": "learned", "pooling": "sum_sqrt_k"}


@pytest.mark.parametrize("arm", ["PG1", "PG2", "PG2p"])
def test_every_arm_scores_and_trains_one_step(arm):
    x = one_hot(sigma70_tss_set(6, seed=0)[0])
    torch.manual_seed(0)
    model = build_arm(arm)
    out = model(x)
    assert out.shape == (6,)
    out.sum().backward()
    unused = (
        {"class_weight", "bias", "log_gain"} if arm == "PG1" else set()
    )  # R-644's idle built-in class layer
    assert all(p.grad is not None for name, p in model.named_parameters() if name not in unused)
    if arm != "PG1":
        assert model.last_tss.shape == (6,) and int(model.last_tss.max()) <= 80
    if arm == "PG2p":
        assert ((model.last_presence > 0) & (model.last_presence < 1)).all()


def test_short_fit_reports_every_readout_field():
    result = runner.train_fit("PG2p", 0, epochs=1, sets=((60, 1), (40, 2)))
    final = result["final"]
    for key in ("accuracy", "mcc", "row_distance", "collapsed", "one_box_rejection", "tss_share_within",
                "delta", "sigma", "class_saturation", "presence_above_095", "presence_below_005"):  # fmt: skip
        assert key in final, key
    assert len(result["trace"]) == 1


def _fits(pg1, pg2, pg2p):
    def arm(values):
        return {
            s: {"mcc": m, "collapsed": c, "tss_share_within": t}
            for s, (m, c, t) in enumerate(values)
        }

    return {"PG1": arm(pg1), "PG2": arm(pg2), "PG2p": arm(pg2p)}


def test_gate_rules():
    pg1 = [(0.90, False, 0.0)] * 10
    good = [(0.92, False, 0.9)] * 9 + [(0.0, True, 0.0)]
    flat = [(0.905, False, 0.9)] * 10  # +0.005 < +0.01
    report = runner.gate(_fits(pg1, good, flat))
    assert report["PG2"]["pass"] and not report["PG2p"]["G2_spacing"]
    ceiling = runner.gate(
        _fits([(0.98, False, 0.0)] * 10, [(0.975, False, 0.85)] * 10, [(0.96, False, 0.85)] * 10)
    )
    assert ceiling["pg1_at_ceiling"] and ceiling["PG2"]["pass"] and not ceiling["PG2p"]["pass"]
    two_collapses = [(0.95, False, 0.9)] * 8 + [(0.0, True, 0.0)] * 2
    assert not runner.gate(_fits(pg1, two_collapses, good))["PG2"]["G1_no_collapse"]


def test_mcc_matches_definition():
    labels, predictions = np.array([1, 1, 0, 0]), np.array([1, 0, 0, 0])
    assert runner.mcc(labels, predictions) == pytest.approx(1 / np.sqrt(3))
    assert runner.mcc(labels, np.zeros(4, dtype=int)) == 0.0


def test_contract_matches_the_runner():
    path = Path("configs/pgcaps_synthetic_stage_v1.yaml")
    assert sha256_file(path) == runner.CONTRACT_SHA256
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert (
        contract["gates"]["code"]["status"] == "closed"
        and contract["gates"]["execution"]["status"] == "closed"
    )
    design, generator = contract["design"], contract["generator"]
    assert tuple(design["arms"]) == runner.ARMS and tuple(design["seeds"]) == runner.SEEDS
    assert design["fits"] == len(runner.ARMS) * len(runner.SEEDS)
    assert (generator["sets"]["train"]["rows"], generator["sets"]["train"]["seed"]) == runner.TRAIN
    assert (
        generator["sets"]["validation"]["rows"],
        generator["sets"]["validation"]["seed"],
    ) == runner.VALIDATION
    assert generator["boxes"] == {
        "minus_35": MINUS_35,
        "minus_10": MINUS_10,
        "per_base_mutation_rate": 0.1,
    }
    # specification_file pins the proposal as drafted (R-665); the D3 note of R-666 changed it since (R-677)
    for key in ("class_head_code", "generator_base_code"):
        assert sha256_file(Path(contract["inputs"][key])) == contract["inputs"][f"{key}_sha256"], (
            key
        )
    # motif_layer_code changed after the run (d306fae6): its pin is the file the run used, at the
    # commit the contract names
    motif = subprocess.run(
        ["git", "show", f"118ed4f:{contract['inputs']['motif_layer_code']}"],
        capture_output=True,
        check=True,
    ).stdout
    assert hashlib.sha256(motif).hexdigest() == contract["inputs"]["motif_layer_code_sha256"]


def test_run_refuses_without_a_matching_release(tmp_path):
    runner.prepare(tmp_path)
    with pytest.raises(ValueError, match="no release"):
        runner.run(tmp_path, 1, None)
    wrong = tmp_path / "wrong.yaml"
    wrong.write_text(
        yaml.safe_dump(
            {"scope": {"contract_sha256": "0" * 64}, "execution_gates": {"training_enabled": True}}
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="different contract"):
        runner.run(tmp_path, 1, wrong)
    closed = tmp_path / "closed.yaml"
    closed.write_text(
        yaml.safe_dump(
            {
                "scope": {"contract_sha256": runner.CONTRACT_SHA256},
                "execution_gates": {"training_enabled": False},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="does not open"):
        runner.run(tmp_path, 1, closed)
    assert not (tmp_path / "fits").exists()
