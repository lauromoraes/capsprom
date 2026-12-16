"""Explainability readings XA1 and XA2 (capsprom.xa1_internals, xa2_attribution, xa_run) on small synthetic models."""

from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

torch = pytest.importorskip("torch")

from capsprom import xa1_internals as x1  # noqa: E402
from capsprom import xa2_attribution as x2  # noqa: E402
from capsprom import xa_run  # noqa: E402
from capsprom.models.capsprom import CapsProm, CapsPromConfig  # noqa: E402
from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig  # noqa: E402
from capsprom.neural_training import encode_one_hot  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MOTIF = "TATAAT"


def _capsprom(**changes):
    torch.manual_seed(0)
    config = CapsPromConfig(convolution_filters=8, convolution_kernel=6, primary_channels=4, primary_dim=4, primary_kernel=9,
                            primary_stride=2, output_dim=4, decoder_mode="disabled", **changes)  # fmt: skip
    return CapsProm(config).eval()


def _sequences(n, planted=True, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        s = list(rng.choice(list("ACGT"), size=81))
        if planted:
            s[30:36] = MOTIF
        out.append("".join(s))
    return out


def test_derived_seed_is_deterministic_and_64_bit():
    a = x1.derived_seed(("d", "m", 13, 0, "xa1-c1"))
    assert a == x1.derived_seed(("d", "m", 13, 0, "xa1-c1")) and 0 <= a < 2**64
    assert a != x1.derived_seed(("d", "m", 13, 1, "xa1-c1"))


def test_dinucleotide_shuffle_keeps_counts_and_ends():
    rng = np.random.default_rng(1)
    for s in _sequences(20, planted=False):
        t = x1.dinucleotide_shuffle(s, rng)
        assert Counter(zip(s, s[1:])) == Counter(zip(t, t[1:]))
        assert (t[0], t[-1]) == (s[0], s[-1]) and len(t) == len(s)


def test_receptive_field_of_stem_and_primary():
    net = _capsprom()
    assert x1.receptive_field([net.convolution]) == (6, 1, 0)
    assert x1.receptive_field([net.convolution, net.primary_convolution]) == (14, 2, 0)


def test_unit_maps_g3_and_g2a_pairs_have_equal_depth_shapes():
    x = encode_one_hot(_sequences(3), 81)
    g3 = x1.unit_maps(_capsprom(), x, None)
    assert g3["s"][0].shape == (3, 8, 76) and g3["p"][0].shape == (3, 4, 34)
    cnn = CnnPromLayered(CnnPromLayeredConfig(layers=((8, 6, 0), (16, 9, 0, 2)))).eval()
    settings = SimpleNamespace(capsule=SimpleNamespace(primary_channels=4, primary_dim=4))
    g2a = x1.unit_maps(cnn, x, settings)
    assert g2a["s"][0].shape == (3, 8, 76) and g2a["p"][0].shape == (3, 4, 34)
    assert g2a["p"][1] == g3["p"][1] and g2a["s"][1] == g3["s"][1]


def test_unit_matrices_recover_a_planted_window():
    seqs = _sequences(50)
    responses = np.ones((50, 1))
    starts = np.full((50, 1), 30)
    m = x1.unit_matrices(seqs, responses, starts, np.array([0.5]), 6, cap=40)
    assert m["windows"][0] == 40
    assert "".join("ACGT"[i] for i in m["ppm"][0].argmax(axis=1)) == MOTIF
    assert m["ic"][0].min() > 1.5


def test_max_windows_skip_positions_outside_the_sequence():
    maps = np.zeros((1, 1, 5))
    maps[0, 0, 0] = 9.0  # its window starts at -2 under this field
    maps[0, 0, 3] = 1.0
    best, start = x1.max_windows(maps, (6, 1, -2), width=8)
    assert best[0, 0] == 1.0 and start[0, 0] == 1


def test_best_alignment_finds_identity_and_shift():
    rng = np.random.default_rng(2)
    ppm = rng.dirichlet(np.ones(4), size=(1, 10))
    sim, offset = x1.best_alignment(ppm, ppm)
    assert sim[0, 0] == pytest.approx(1.0) and offset[0, 0] == 0
    sim, offset = x1.best_alignment(ppm, ppm[:, 3:])
    assert sim[0, 0] == pytest.approx(1.0) and offset[0, 0] == 3


def test_stability_matches_a_shared_motif_against_a_random_null():
    rng = np.random.default_rng(3)
    motif = np.eye(4)[[3, 0, 3, 0, 0, 3]] * 0.9 + 0.025

    def fit(ppm):
        return {"ppm": ppm, "ic": 2 + (ppm * np.log2(ppm)).sum(axis=2), "windows": np.full(len(ppm), 100),
                "median_start": np.full(len(ppm), 30.0)}

    real = [fit(np.stack([motif, rng.dirichlet(np.ones(4) * 5, size=6)])) for _ in range(5)]
    null = [fit(rng.dirichlet(np.ones(4) * 5, size=(2, 6))) for _ in range(5)]
    result = x1.stability(real, null)
    motif_units = [u for u in result["units"] if u["unit"] == 0]
    assert all(u["matched_fits"] == 5 for u in motif_units)
    assert all(u["median_displacement"] == 0 for u in motif_units)


def test_integrated_gradients_complete_on_a_linear_model_with_an_on_simplex_baseline():
    w = torch.randn(81, 4)
    f = lambda z: (z * w).sum(dim=(1, 2))  # noqa: E731
    x = encode_one_hot(_sequences(4), 81)
    attr, error = x2.integrated_gradients(f, x, x2.composition_baseline([0.3, 0.2, 0.2, 0.3], 4), 8)
    assert attr.shape == (4, 81, 4) and error.max() < 1e-4


def test_integrated_gradients_run_on_capsprom():
    net = _capsprom(vote_scaling="inverse_sqrt", class_bias="learned")
    x = encode_one_hot(_sequences(4), 81)
    _, error = x2.integrated_gradients(x2.score_function(net), x, x2.composition_baseline([0.25] * 4, 4), 16)
    assert np.isfinite(error).all()


def test_score_function_takes_the_full_routing_gradient_of_a_final_iteration_checkpoint():
    trained = _capsprom(routing_iterations=3, routing_gradient_mode="final_iteration")
    full = _capsprom(routing_iterations=3, routing_gradient_mode="full")
    x = encode_one_hot(_sequences(4), 81)
    with torch.no_grad():
        before = trained(x).scores
    grads = []
    for net in (trained, full):
        z = x.clone().requires_grad_(True)
        grads.append(torch.autograd.grad(x2.score_function(net)(z).sum(), z)[0])
    with torch.no_grad():
        assert torch.equal(trained(x).scores, before)
    assert torch.equal(grads[0], grads[1])  # the dropped path is small on an untrained net


def test_vote_decomposition_adds_to_the_positive_capsule_length():
    net = _capsprom(vote_scaling="inverse_sqrt", class_bias="learned")
    with torch.no_grad():
        net.digit_capsules.class_bias.normal_()
    x = encode_one_hot(_sequences(5), 81)
    per_capsule, bias = x2.vote_decomposition(net, x)
    caps = net.digit_capsules
    caps.record_routing = True
    with torch.no_grad():
        net(x)
        s = caps.last_routing[2][:, 1] + caps.class_bias[1]
    caps.record_routing = False
    assert per_capsule.shape == (5, 4, 34)
    np.testing.assert_allclose(per_capsule.sum(axis=(1, 2)) + bias, torch.linalg.vector_norm(s, dim=-1).numpy(), rtol=1e-5)


def test_per_base_spreads_mass_over_the_receptive_field():
    values = np.ones((1, 34))
    profile = x2.per_base(values, (14, 2, 0))
    assert profile.sum() == pytest.approx(34.0)
    assert profile[0, 0] == pytest.approx(1 / 14)


def test_cascade_reinitializes_from_the_output_layer_down():
    net = _capsprom()
    layers = x2.cascade_layers(net)
    assert layers == ["digit_capsules", "primary_convolution", "convolution"]
    steps = x2.cascade(net, lambda: CapsProm(net.config), layers, ("d", "m"))
    assert len(steps) == 3
    assert not torch.equal(steps[0].digit_capsules.weight, net.digit_capsules.weight)
    assert torch.equal(steps[0].convolution.weight, net.convolution.weight)
    assert not torch.equal(steps[2].convolution.weight, net.convolution.weight)


def test_agreement_and_step_rule():
    p = np.linspace(0, 1, 81)
    row = x2.agreement(p, p, p, p, votes=p)
    assert row["primary_spearman"] == pytest.approx(1.0) and row["primary_top10_jaccard"] == 1.0
    rule = x2.chosen_steps({32: np.array([0.05]), 64: np.array([0.008]), 128: np.array([0.001])})
    assert rule["steps"] == 64 and rule["met"]
    assert x2.chosen_steps({32: np.array([0.5]), 128: np.array([0.2])})["steps"] == 128


def test_contract_gates_match_the_driver():
    for contract, gate in xa_run.STAGES.values():
        gates = yaml.safe_load((ROOT / contract).read_text(encoding="utf-8"))["execution_gates"]
        assert gate in gates and gates[gate] is False


def test_a_release_that_does_not_open_the_gate_is_refused(tmp_path):
    from capsprom.data.loading import sha256_file

    release = tmp_path / "release.yaml"
    release.write_text(yaml.safe_dump({
        "scope": {"contract_sha256": sha256_file(ROOT / xa_run.STAGES["xa1"][0]), "stage": "xa1"},
        "execution_gates": {"implementation_validated": False, "inner_reading_enabled": False}}), encoding="utf-8")
    with pytest.raises(ValueError, match="does not open"):
        xa_run.open_stage(ROOT, release, "xa1", "cpu")


def test_representation_is_the_layer_each_model_decides_from():
    x = encode_one_hot(_sequences(5), 81)
    net = _capsprom()
    capsules = xa_run.representation(net, x)
    assert capsules.shape == (5, 2, 4)
    assert np.allclose(np.linalg.norm(capsules, axis=-1), net(x).scores.detach().numpy(), atol=1e-6)
    cnn = CnnPromLayered(CnnPromLayeredConfig(layers=((8, 6, 0), (16, 9, 0, 2)), dense_units=7)).eval()
    dense = xa_run.representation(cnn, x)
    assert dense.shape == (5, 7) and (dense >= 0).all()
    assert torch.allclose(cnn.output(torch.as_tensor(dense)), cnn(x), atol=1e-6)


def test_xa3_reads_final_models_only():
    run = SimpleNamespace(scope={"stage": "xa3-test", "models": {"a": []}, "datasets": ["d1", "d2"], "seeds": [13, 29, 42]},
                          shard=(0, 1))  # fmt: skip
    assert len(xa_run.plan_jobs(run)) == 6 and {j["fold"] for j in xa_run.plan_jobs(run)} == {"final"}


def test_plan_jobs_split_by_stage():
    run = SimpleNamespace(scope={"stage": "xa2-test", "models": {"a": [], "b": []}, "datasets": ["d1", "d2"], "seeds": [13, 29]},
                          shard=(0, 1))  # fmt: skip
    assert len(xa_run.plan_jobs(run)) == 8 and {j["fold"] for j in xa_run.plan_jobs(run)} == {"final"}
    run.scope["stage"] = "xa1"
    assert len(xa_run.plan_jobs(run)) == 40
    run.shard = (1, 4)
    assert len(xa_run.plan_jobs(run)) == 10


def test_entry_for_follows_the_sources_when_an_entry_lists_no_datasets():
    usual = SimpleNamespace(datasets=("d1", "d2"))
    table2 = SimpleNamespace(datasets=("d3",))
    run = SimpleNamespace(sources={"cnnprom": [usual, table2]},
                          scope={"datasets": ["d1", "d2", "d3"],
                                 "models": {"cnnprom": [{"kind": "g1", "datasets": ["d1", "d2"]}, {"kind": "g1", "contract": "t2"}]}})  # fmt: skip
    assert xa_run.entry_for(run, "cnnprom", "d3")["contract"] == "t2"
    assert xa_run.entry_for(run, "cnnprom", "d1")["kind"] == "g1"


def test_unit_matrices_give_a_silent_unit_no_window():
    sequences = _sequences(6, planted=False)
    responses = np.array([[0.0, 0.0]] * 5 + [[0.0, 2.0]])
    m = x1.unit_matrices(sequences, responses, np.zeros((6, 2), dtype=int), np.zeros(2), 6)
    assert m["windows"].tolist() == [0, 1] and np.isnan(m["median_start"][0])


def test_recompute_xa1_drops_silent_units_and_keeps_the_others(tmp_path, monkeypatch):
    sequences = _sequences(8)
    rows = [f"r{i}" for i in range(8)]
    monkeypatch.setattr(xa_run, "split", lambda run, d: (sequences, [1] * 8, rows, dict.fromkeys(rows, 1)))
    real, shuffled = xa_run._discovery_inputs(list(zip(sequences, rows)), "d", 13, 0)
    response = np.column_stack([np.arange(8.0), np.zeros(8)])  # a live unit and a silent one
    starts, threshold = np.zeros((8, 2), dtype=int), np.array([4.5, 0.0])
    tail = Path("m") / "d" / "seed-13-0"
    source = tmp_path / "old"
    (source / "jobs" / tail).mkdir(parents=True)
    (source / "host_only" / tail).mkdir(parents=True)
    hashes = {}
    for condition, seq in {"real": real, "c1": real, "c2": shuffled}.items():
        old = x1.unit_matrices(seq, response, starts, np.array([4.5, -1.0]), 6)  # -1: every sequence passes, as `>=` gave
        arrays = {f"{p}_{k}": v for p in "sp" for k, v in {**old, "threshold": threshold, "receptive_field": np.array((6, 1, 0))}.items()}
        hashes[condition] = xa_run._save(source / "jobs" / tail / f"{condition}.npz", **arrays)
        stored = {f"{p}_{k}": v for p in "sp" for k, v in {"response": response, "start": starts}.items()}
        np.savez(source / "host_only" / tail / f"{condition}_candidates.npz", row_id=np.array(rows), **stored)
    job = {"model": "m", "dataset": "d", "seed": 13, "fold": 0}
    summary = {"discovery_promoters": 8, "unperturbed": {}, "checkpoint_sha256": "c", "model_contract_sha256": "k", "npz_sha256": hashes}
    xa_run.write_json_atomic(source / "plan_state.json", {"release_sha256": "x", "jobs": [{**job, "status": "completed", "summary": summary}]})
    scope = {"recompute_from": "old", "recompute_release_sha256": "x"}
    run = SimpleNamespace(root=tmp_path, output_dir=tmp_path / "new", scope=scope,
                          contract={"discovery": {"maximum_windows_per_unit": 500, "pseudocount": 0.25}})  # fmt: skip
    assert xa_run.recompute_xa1(run, job)["windows"]["real_p"] == 3
    with np.load(tmp_path / "new" / "jobs" / tail / "real.npz") as z:
        assert z["p_windows"].tolist() == [3, 0]
    with pytest.raises(ValueError, match="another release"):
        xa_run.recompute_xa1(SimpleNamespace(**{**vars(run), "scope": {**scope, "recompute_release_sha256": "y"}}), job)


def test_unit_matrices_keep_windows_tied_at_a_positive_threshold():
    responses = np.array([[1.0], [3.0], [3.0]])  # the best k-mer recurs, so the threshold is the maximum response
    m = x1.unit_matrices(_sequences(3, planted=False), responses, np.zeros((3, 1), dtype=int), np.array([3.0]), 6)
    assert m["windows"].tolist() == [2]
