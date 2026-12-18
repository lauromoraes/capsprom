import dataclasses
import json
import random

import pytest

from capsprom.search import (
    SearchSettings,
    cluster_weights,
    dataset_regret,
    run_search,
    select_lock,
)
from capsprom.search_spaces import CapsPromSearchSpace, CnnSearchSpace
from scripts.generate_g3_screening_sample import map_point as g3_map_point

CNN = CnnSearchSpace()
USUAL = {"layers": [[200, 21, 2, 1]], "dense_units": 128, "learning_rate": 0.001, "batch_size": 16}
MATCHED = {"layers": [[256, 9, 0, 1], [256, 9, 0, 2]], "dense_units": 32, "learning_rate": 0.0001, "batch_size": 64}


def _fit(config, dataset, fold):
    """A deterministic stand-in for one inner fit."""

    width = sum(layer[0] for layer in config["layers"])
    base = {"a": 0.5, "b": 0.3, "c": 0.4}[dataset]
    return base + 0.2 * (1 - abs(width - 256) / 1024) - 0.01 * fold + 0.05 * (config["batch_size"] == 64)


def _settings(**overrides):
    datasets = ("a", "b", "c")
    values = {
        "datasets": datasets,
        "weights": cluster_weights(datasets, {"a": "x", "b": "x", "c": "y"}),
        "trials": 14,
        "startup_trials": 4,
        "starting_configs": (USUAL, MATCHED),
    }
    values.update(overrides)
    return SearchSettings(**values)


def test_cluster_weights_split_each_cluster_equally():
    weights = cluster_weights(["a", "b", "c"], {"a": "x", "b": "x", "c": "y"})
    assert weights == {"a": 0.25, "b": 0.25, "c": 0.5}


def test_resumed_search_equals_an_uninterrupted_one(tmp_path):
    whole = run_search(_settings(), CNN, tmp_path / "whole.json", _fit)
    path = tmp_path / "chunks.json"
    for _ in range(200):
        ledger = run_search(_settings(), CNN, path, _fit, max_fits=7)
        if len(ledger["trials"]) == 14 and ledger["trials"][-1]["state"] != "running":
            break
    assert json.loads(path.read_text()) == whole
    assert len(whole["trials"]) == 14
    assert [t["config"] for t in whole["trials"][:2]] == [USUAL, MATCHED]
    assert [t["source"] for t in whole["trials"][:3]] == ["enqueued", "enqueued", "sampler"]


def test_pruning_spares_startup_trials_and_cuts_at_inner_rungs(tmp_path):
    ledger = run_search(_settings(), CNN, tmp_path / "l.json", _fit)
    states = [t["state"] for t in ledger["trials"]]
    assert "pruned" in states
    assert all(state == "completed" for state in states[:4])
    for trial in ledger["trials"]:
        if trial["state"] == "pruned":
            assert set(trial["rung_scores"]) <= {"2", "4"} and trial["number"] >= 4
        if trial["state"] == "completed":
            assert set(trial["rung_scores"]) == {"2", "4", "5"}
            assert all(len(trial["fold_scores"][d]) == 5 for d in "abc")


def test_failed_fit_ends_the_trial_and_is_kept(tmp_path):
    def flaky(config, dataset, fold):
        if config == MATCHED and dataset == "b":
            raise RuntimeError("out of memory")
        return _fit(config, dataset, fold)

    ledger = run_search(_settings(trials=3), CNN, tmp_path / "l.json", flaky)
    assert ledger["trials"][1]["state"] == "failed"
    assert "out of memory" in ledger["trials"][1]["error"]
    assert [t["state"] for t in ledger["trials"]][::2] == ["completed", "completed"]


def test_ledger_of_other_settings_is_refused(tmp_path):
    path = tmp_path / "l.json"
    run_search(_settings(trials=2), CNN, path, _fit, max_fits=1)
    with pytest.raises(ValueError, match="different settings"):
        run_search(_settings(trials=3), CNN, path, _fit)


def test_lock_takes_the_smallest_trial_within_delta():
    trials = [
        {"number": 0, "state": "completed", "value": 0.80, "parameters": 900, "config": {}},
        {"number": 1, "state": "completed", "value": 0.795, "parameters": 300, "config": {}},
        {"number": 2, "state": "completed", "value": 0.70, "parameters": 100, "config": {}},
        {"number": 3, "state": "pruned", "value": None, "parameters": 50, "config": {}},
    ]
    lock = select_lock({"trials": trials}, 0.01)
    assert (lock["trial"], lock["rank"], lock["best_trial"], lock["eligible_trials"]) == (1, 2, 0, [0, 1])


def test_regret_is_zero_for_the_best_trial_of_each_dataset(tmp_path):
    settings = _settings(trials=4)
    ledger = run_search(settings, CNN, tmp_path / "l.json", _fit)
    lock = select_lock(ledger, settings.lock_delta)
    regret = dataset_regret(ledger, settings, lock["trial"])
    assert set(regret) == {"a", "b", "c"} and min(regret.values()) >= 0


def test_settings_reject_bad_weights_and_rungs():
    with pytest.raises(ValueError):
        _settings(weights={"a": 0.5, "b": 0.5, "c": 0.5})
    with pytest.raises(ValueError):
        _settings(rungs=(2, 4))


def test_capsprom_space_decodes_like_the_screening_v1_mapping():
    space = CapsPromSearchSpace()
    rng = random.Random(7)
    for _ in range(200):
        u = [rng.random() for _ in range(space.dimensions)]
        config = space.decode(u)
        assert config == g3_map_point(u)
        assert space.decode(space.encode(config)) == config


def test_cnn_space_round_trips_and_keeps_every_point_valid():
    rng = random.Random(11)
    for _ in range(300):
        config = CNN.decode([rng.random() for _ in range(CNN.dimensions)])
        assert CNN.decode(CNN.encode(config)) == config
        assert CNN.parameter_count(config) > 0
    for config in (USUAL, MATCHED):
        assert CNN.decode(CNN.encode(config)) == config
    assert CNN.parameter_count(MATCHED) == 869_986


def test_reference_capsprom_is_reachable_and_counted():
    space = CapsPromSearchSpace()
    reference = {
        "convolution_filters": 256, "convolution_kernel": 9, "primary_channels": 32, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 3,
        "routing_gradient_mode": "final_iteration", "learning_rate": 0.0001, "batch_size": 64,
    }  # fmt: skip
    assert space.decode(space.encode(reference)) == reference
    assert space.parameter_count(reference) == 869_888


def test_infrastructure_rerun_completes_a_failed_trial_and_replays(tmp_path):
    from capsprom.search import rerun_infrastructure_failure

    def flaky(config, dataset, fold):
        if config == MATCHED and dataset == "b" and fold == 4:
            raise RuntimeError("CUDA out of memory")
        return _fit(config, dataset, fold)

    path = tmp_path / "l.json"
    settings = _settings(trials=6)
    before = run_search(settings, CNN, path, flaky)
    assert before["trials"][1]["state"] == "failed"
    with pytest.raises(ValueError, match="needs its reason"):
        rerun_infrastructure_failure(settings, CNN, path, _fit, 1, " ")
    with pytest.raises(ValueError, match="not a failed trial"):
        rerun_infrastructure_failure(settings, CNN, path, _fit, 0, "out of memory")
    calls = []

    def counted(config, dataset, fold):
        calls.append((dataset, fold))
        return _fit(config, dataset, fold)

    after = rerun_infrastructure_failure(settings, CNN, path, counted, 1, "out of memory, R-121 rule 1")
    trial = after["trials"][1]
    assert calls == [("b", 4), ("c", 4)]
    assert (trial["state"], trial["sampler_state"], trial["error"]) == ("completed", "failed", None)
    assert "out of memory" in trial["infrastructure_reruns"][0]["error"]
    assert trial["value"] == trial["rung_scores"]["5"]
    assert after["fits_completed"] == before["fits_completed"] + 2
    assert [t["point"] for t in after["trials"]] == [t["point"] for t in before["trials"]]
    assert run_search(settings, CNN, path, _fit) == after  # the resumed study still replays
    assert select_lock(after, 1.0)["eligible_trials"].count(1) == 1


def test_infrastructure_rerun_that_fails_again_stays_failed(tmp_path):
    from capsprom.search import rerun_infrastructure_failure

    def broken(config, dataset, fold):
        if config == MATCHED and dataset == "b":
            raise RuntimeError("CUDA out of memory")
        return _fit(config, dataset, fold)

    path = tmp_path / "l.json"
    settings = _settings(trials=3)
    run_search(settings, CNN, path, broken)
    ledger = rerun_infrastructure_failure(settings, CNN, path, broken, 1, "out of memory")
    trial = ledger["trials"][1]
    assert trial["state"] == "failed" and "out of memory" in trial["error"]
    assert len(trial["infrastructure_reruns"]) == 1


@dataclasses.dataclass(frozen=True)
class _RejectsWideLayers(CnnSearchSpace):
    """A space whose widest points cannot be built, as a non-positive primary length cannot (R-1062)."""

    def parameter_count(self, config):
        if config["layers"][0][0] > 300:
            raise ValueError("sequence_length is too short for the configured convolutions")
        return super().parameter_count(config)


def test_an_unbuildable_point_is_recorded_and_the_search_goes_on(tmp_path):
    space = _RejectsWideLayers()
    ledger = run_search(_settings(), space, tmp_path / "ledger.json", _fit)
    failed = [t for t in ledger["trials"] if t["state"] == "failed"]
    assert failed, "the space must reject at least one sampled point for this test to mean anything"
    for trial in failed:
        assert trial["error"].startswith("unbuildable config: ValueError:")
        assert trial["parameters"] is None and trial["fold_scores"] == {}
    assert len(ledger["trials"]) == 14
    assert any(t["state"] == "completed" for t in ledger["trials"])
    path = tmp_path / "resumed.json"
    for _ in range(200):
        chunk = run_search(_settings(), space, path, _fit, max_fits=7)
        if len(chunk["trials"]) == 14 and chunk["trials"][-1]["state"] != "running":
            break
    assert json.loads(path.read_text()) == ledger
