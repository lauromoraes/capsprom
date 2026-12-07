import json
from pathlib import Path

import pytest

pytest.importorskip("torch")

from capsprom import residual_pilot_v2 as pilot_v2  # noqa: E402
from capsprom import residual_pilot_v3 as pilot_v3  # noqa: E402
from capsprom.weight_decay_pilot import plan_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_global_recon_residual_pilot_v3.yaml"
PILOT = pilot_v3.load_pilot(CONTRACT, ROOT)
BASES = {base["id"]: base for base in PILOT["base_configurations"]}
SEEDS = [int(s) for s in PILOT["design"]["seeds"]]
DATASETS = [d["dataset_id"] for d in PILOT["design"]["datasets"]]
SNAPSHOTS = all((ROOT / p).exists() for p in pilot_v3.ANCHOR_ROOTS.values())


def test_contract_loads_with_two_bn_branch_arms_and_the_v2_training_contract():
    assert pilot_v3.ARMS == {"bn_branch-b1-e15": 1, "bn_branch-b2-e15": 2}
    assert (
        PILOT["_training"]
        == pilot_v2.load_pilot(ROOT / PILOT["inputs"]["precedent"], ROOT)["_training"]
    )


def test_run_refuses_without_a_release(tmp_path):
    with pytest.raises(ValueError, match="training_enabled is closed"):
        pilot_v3.run(CONTRACT, ROOT, release_path=None, output_root=tmp_path)


def test_the_check_fit_trains_as_the_dropout_pilot_none_arm():
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.dropout_pilot import adjust_for as dropout_adjust
    from capsprom.recon_global import RUNNER_CONTRACT_VERSION, model_contract

    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu",
                "maximum_epochs": 50, "patience": 15}  # fmt: skip
    config = _canonical_training_config(
        model_contract("capsprom", BASES["s47"], training), 42, Path("x")
    )
    assert pilot_v3.adjust_for(0, None)(config) == dropout_adjust(0.0)(config)
    arm = pilot_v3.adjust_for(2, pilot_v3.FLOOR)(config)
    assert (arm.capsule.stem_residual_blocks, arm.capsule.stem_residual_variant) == (2, "bn_branch")
    assert arm.patience_floor_mcc == 0.05 and arm.capsule.vote_scaling == "inverse_sqrt"


def _write_fit(output_root, seed, arm, point, dataset, mcc, best_epoch=5, late=False):
    folder = pilot_v2.job_dir(output_root, seed, arm, BASES[point], dataset)
    folder.mkdir(parents=True, exist_ok=True)
    history = [{"epoch": e, "validation_mcc": 0.0 if late and e < 8 else mcc} for e in range(1, 12)]
    (folder / "state.json").write_text(json.dumps(
        {"history": history, "best_epoch": best_epoch, "best_validation_mcc": mcc}))  # fmt: skip
    return {
        "point_id": point,
        "dataset_id": dataset,
        "status": "completed",
        "best_validation_mcc": mcc,
    }


def _fake_run_arms(check_epoch, calls):
    def fake(pilot, root, adjusts, *, release_path, device, max_fits=None):
        calls.append((tuple(adjusts), max_fits))
        output_root = root / pilot["execution"]["output_root"]
        for seed in pilot["design"]["seeds"]:
            for arm in adjusts:
                jobs = [
                    _write_fit(output_root, seed, arm, base["id"], d["dataset_id"],
                               pilot_v3.CHECK_BEST_MCC if arm == "none" else 0.6,
                               best_epoch=check_epoch if arm == "none" else 5)
                    for base in pilot["base_configurations"] for d in pilot["design"]["datasets"]
                ]  # fmt: skip
                path = plan_path(output_root, seed, arm)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"jobs": jobs}))
        return output_root

    return fake


def test_a_failed_equivalence_check_stops_before_the_arms(tmp_path):
    calls = []
    result = pilot_v3.run(CONTRACT, ROOT, release_path=None, output_root=tmp_path,
                          run_arms=_fake_run_arms(pilot_v3.CHECK_BEST_EPOCH + 1, calls))  # fmt: skip
    assert result["stage"] == "equivalence" and not result["equivalence"]["passes"]
    assert calls == [(("none",), None)]


def test_a_passed_check_runs_the_two_arms_once(tmp_path):
    calls = []
    fake = _fake_run_arms(pilot_v3.CHECK_BEST_EPOCH, calls)
    result = pilot_v3.run(
        CONTRACT, ROOT, release_path=None, output_root=tmp_path, run_arms=fake, max_fits=10
    )
    assert result["stage"] == "arms" and result["equivalence"]["passes"]
    assert calls == [(("none",), None), (tuple(pilot_v3.ARMS), 10)]
    pilot_v3.run(CONTRACT, ROOT, release_path=None, output_root=tmp_path, run_arms=fake)
    assert calls[2] == (tuple(pilot_v3.ARMS), None)  # the check is not rerun


def _plans(effect, low=None, noise=0.01):
    """Plans keyed by (seed, name): every anchor at 0.6 plus seed noise, the arms at 0.6 + effect."""

    jitter = {42: -noise, 43: 0.0, 44: noise}
    plans = {}
    for seed in SEEDS:
        for name in list(pilot_v3.ARMS) + list(pilot_v3.ANCHORS):
            jobs = []
            for point in BASES:
                for dataset in DATASETS:
                    mcc = 0.6 + jitter[seed] + effect.get(name, 0.0)
                    if (seed, name, point, dataset) == low:
                        mcc = 0.0
                    jobs.append({"point_id": point, "dataset_id": dataset, "status": "completed",
                                 "best_validation_mcc": mcc})  # fmt: skip
            plans[(seed, name)] = {"jobs": jobs}
    return plans


PASSED = {"passes": True}


def test_eligible_at_the_margin_goes_to_the_owner():
    result = pilot_v3.decide(
        _plans({"bn_branch-b2-e15": -0.009, "bn_branch-b1-e15": -0.05}), PASSED
    )
    assert result["decision"] == "owner_decides_bn_branch_eligible"
    assert result["median_b2"] == pytest.approx(-0.009) and result["noise_floor"] == pytest.approx(
        0.01
    )


def test_a_deficit_or_a_collapse_keeps_b0():
    assert (
        pilot_v3.decide(_plans({"bn_branch-b2-e15": -0.02}), PASSED)["decision"]
        == "b0_stays_residual_axis_closes"
    )
    collapsed = pilot_v3.decide(_plans({"bn_branch-b2-e15": 0.05}, low=(42, "bn_branch-b1-e15", "s20", DATASETS[0])),
                                PASSED)  # fmt: skip
    assert collapsed["decision"] == "b0_stays_residual_axis_closes" and collapsed["collapses"] == 1


@pytest.mark.parametrize("equivalence, low", [({"passes": False}, None), (None, None),
                                              (PASSED, (43, "b0-e15", "s47", DATASETS[1]))])  # fmt: skip
def test_no_rule_without_a_passed_check_or_with_a_low_anchor(equivalence, low):
    assert (
        pilot_v3.decide(_plans({}, low=low), equivalence)["decision"]
        == "owner_told_no_rule_applied"
    )


def test_f3_acted_only_below_the_floor_past_the_patience_window():
    assert pilot_v3.f3_acted([{"epoch": e, "validation_mcc": 0.0} for e in range(1, 20)])
    assert not pilot_v3.f3_acted(
        [{"epoch": e, "validation_mcc": 0.0 if e < 15 else 0.3} for e in range(1, 20)]
    )


@pytest.mark.skipif(not SNAPSHOTS, reason="the anchor snapshots under outputs/ are not committed")
def test_the_check_values_are_those_of_the_stored_fit():
    folder = pilot_v2.job_dir(ROOT / pilot_v3.ANCHOR_ROOTS["dropout_pilot"], pilot_v3.CHECK_SEED, "none",
                              BASES[pilot_v3.CHECK_BASE], pilot_v3.CHECK_DATASET)  # fmt: skip
    state = json.loads((folder / "state.json").read_text(encoding="utf-8"))
    assert (state["best_epoch"], state["best_validation_mcc"]) == (
        pilot_v3.CHECK_BEST_EPOCH,
        pilot_v3.CHECK_BEST_MCC,
    )


@pytest.mark.skipif(not SNAPSHOTS, reason="the anchor snapshots under outputs/ are not committed")
def test_readout_reads_the_anchor_snapshots(tmp_path):
    pilot_v3.run(CONTRACT, ROOT, release_path=None, output_root=tmp_path,
                 run_arms=_fake_run_arms(pilot_v3.CHECK_BEST_EPOCH, []))  # fmt: skip
    result = pilot_v3.read(CONTRACT, ROOT, output_root=tmp_path)
    assert result["equivalence"]["passes"]
    assert result["noise_floor"] == pytest.approx(0.01175, abs=5e-5)  # the v2 b0 floor
    assert {name: c["fits"] for name, c in result["curves"].items()} == dict.fromkeys(
        list(pilot_v3.ARMS) + list(pilot_v3.ANCHORS), 18
    )
    assert (
        result["curves"]["b0-2x"]["late_starts"] == 6
        and result["curves"]["b0-e15"]["late_starts"] == 8
    )
    assert all(c["f3_acted"] == 0 for c in result["curves"].values())
    assert set(result["descriptive"]) == {"against_b0_e15", "rate_effect_b1", "rate_effect_b2"}
