"""The primary-scale pilot (R-706, R-727, R-731): contract, the b0-first run, rules 1 to 5 and 7."""

import hashlib
import json
from pathlib import Path

import pytest
import yaml

torch = pytest.importorskip("torch")

from capsprom import primary_scale_pilot as pilot  # noqa: E402
from capsprom import residual_pilot_v2 as pilot_v2  # noqa: E402
from capsprom.capsule_diagnostics import measure  # noqa: E402
from capsprom.weight_decay_pilot import plan_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_primary_scale_pilot_v1.yaml"
V2 = ROOT / "configs/capsprom_global_recon_residual_pilot_v2.yaml"
PILOT = pilot.load_pilot(CONTRACT, ROOT)
BASES = {base["id"]: base for base in PILOT["base_configurations"]}
SEEDS = [int(s) for s in PILOT["design"]["seeds"]]
DATASETS = [d["dataset_id"] for d in PILOT["design"]["datasets"]]


def test_pins_and_the_v2_design():
    inputs = PILOT["inputs"]
    for name, value in inputs.items():
        if name.endswith("_sha256") and (ROOT / inputs[name.removesuffix("_sha256")]).exists():
            assert hashlib.sha256((ROOT / inputs[name.removesuffix("_sha256")]).read_bytes()).hexdigest() == value, name
    v2 = yaml.safe_load(V2.read_text(encoding="utf-8"))
    for key in ("datasets", "training_folds", "validation_fold", "seeds", "test_partitions_read"):
        assert PILOT["design"][key] == v2["design"][key], key
    assert PILOT["base_configurations"] == v2["base_configurations"]
    assert PILOT["design"]["planned_fits"].startswith(f"{len(pilot.ARMS) * 2 * 3 * 3} ")  # 126


def test_approved_with_training_and_test_closed_refuses_to_run_without_a_release():
    assert PILOT["contract"]["status"] == "design_approved_execution_blocked"
    gates = PILOT["execution_gates"]
    assert gates["owner_design_approval"] is True
    assert not gates["training_enabled"] and not gates["test_evaluation_enabled"]
    with pytest.raises(ValueError, match="training_enabled is closed"):
        pilot.run(CONTRACT, ROOT, release_path=None)


def _settings(arm, folder):
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.recon_global import RUNNER_CONTRACT_VERSION, model_contract

    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu",
                "maximum_epochs": 50, "patience": 15}  # fmt: skip
    return pilot.adjust_for(*pilot.ARMS[arm])(
        _canonical_training_config(model_contract("capsprom", BASES["s47"], training), 42, folder)
    )


@pytest.mark.parametrize("arm", list(pilot.ARMS))
def test_each_arm_sets_its_levers_and_only_those(tmp_path, arm):
    blocks, variant, normalization, floor = pilot.ARMS[arm]
    settings = _settings(arm, tmp_path)
    capsule = settings.capsule
    assert (capsule.stem_residual_blocks, capsule.primary_normalization, settings.patience_floor_mcc) == (
        blocks, normalization, floor)
    assert capsule.vote_scaling == "inverse_sqrt" and capsule.class_bias == "none"
    if blocks:
        assert capsule.stem_residual_variant == variant


def test_b0_equals_the_v2_control(tmp_path):
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.recon_global import RUNNER_CONTRACT_VERSION, model_contract

    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu",
                "maximum_epochs": 50, "patience": 15}  # fmt: skip
    base = _canonical_training_config(model_contract("capsprom", BASES["s20"], training), 42, tmp_path)
    assert pilot.adjust_for(*pilot.ARMS["b0"])(base) == pilot_v2.adjust_for(*pilot_v2.ARMS["b0"])(base)


def _fake_run_arms(output_root, calls, collapse_at=None):
    def fake(contract, root, adjusts, *, release_path, device, max_fits):
        calls.append((tuple(adjusts), max_fits))
        for seed in SEEDS:
            for arm in adjusts:
                jobs = []
                for point in BASES:
                    for dataset in DATASETS:
                        mcc = 0.0 if (seed, point, dataset) == collapse_at else 0.6
                        jobs.append({"point_id": point, "dataset_id": dataset, "status": "completed",
                                     "best_validation_mcc": mcc})  # fmt: skip
                        folder = pilot.job_dir(output_root, seed, arm, BASES[point], dataset)
                        folder.mkdir(parents=True, exist_ok=True)
                        history = [{"epoch": e, "validation_mcc": mcc if e < 8 else 0.6} for e in range(1, 12)]
                        (folder / "state.json").write_text(json.dumps({"history": history}))
                path = plan_path(output_root, seed, arm)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"jobs": jobs}))
        return output_root

    return fake


def test_a_b0_collapse_stops_before_the_other_arms(tmp_path):
    calls = []
    result = pilot.run(CONTRACT, ROOT, release_path=None,
                       run_arms=_fake_run_arms(tmp_path, calls, collapse_at=(43, "s20", DATASETS[0])))  # fmt: skip
    assert result["stage"] == "control" and calls == [(("b0",), None)]


def test_a_clean_b0_runs_the_six_other_arms_within_the_budget(tmp_path):
    calls = []
    result = pilot.run(CONTRACT, ROOT, release_path=None, run_arms=_fake_run_arms(tmp_path, calls), max_fits=30)
    assert result["stage"] == "arms" and result["control"]["fits"] == 18
    assert set(calls[1][0]) == set(pilot.ARMS) - {"b0"} and calls[1][1] == 12


def test_diagnose_rebuilds_a_lever_arm_and_reads_the_normalized_primaries(tmp_path):
    from capsprom.neural_training import build_neural_model, encode_one_hot

    settings = _settings("bn_branch-b2-pn", tmp_path)
    torch.manual_seed(0)
    model = build_neural_model(settings)
    torch.save({"model_state": model.state_dict()}, settings.checkpoint_path)
    sequences = ["ACGT" * 20 + "A", "TTGACA" * 13 + "TGC"] * 4
    result = pilot.diagnose_checkpoint(settings, sequences)
    expected = measure(model, encode_one_hot(sequences, 81))
    assert result.keys() == expected.keys()
    assert all(result[k] == pytest.approx(v, rel=1e-5) for k, v in expected.items())
    assert 0.0 <= result["class_saturated_share"] <= 1.0
    assert result["primary_presquash_norm_mean"] < 10  # near sqrt(11) after the BatchNorm, in eval


def _plans(effect, collapses=(), noise=0.01, twin=None):
    """Plans keyed by (seed, arm): b0 at 0.6 plus seed noise, each arm at b0 + effect[arm]."""

    jitter = {42: -noise, 43: 0.0, 44: noise}
    plans = {}
    for seed in SEEDS:
        for arm in pilot.ARMS:
            jobs = []
            for point in BASES:
                for dataset in DATASETS:
                    mcc = 0.6 + jitter[seed] + effect.get(arm, 0.0)
                    if (seed, arm, point, dataset) in collapses:
                        mcc = 0.0
                    if twin is not None and arm == pilot.TWIN and (seed, pilot.ANCHOR, point, dataset) in collapses:
                        mcc = twin
                    jobs.append({"point_id": point, "dataset_id": dataset, "status": "completed",
                                 "best_validation_mcc": mcc})  # fmt: skip
            plans[(seed, arm)] = {"jobs": jobs}
    return plans


def test_rule_1_a_costly_lever_leaves_the_residual_arms_descriptive():
    result = pilot.decide(_plans({"b0-pn": -0.02}))
    assert result["decision"] == "owner_told_lever_not_admissible" and not result["lever_admissible"]


def test_rule_3_a_gain_over_b0_pn_is_named():
    result = pilot.decide(_plans({"bottleneck-b2-pn": 0.03, "bn_branch-b2-pn": 0.02}))
    assert result["decision"] == "owner_decides_gain_named" and result["named"] == "bottleneck-b2-pn"


def test_rule_4_eligible_without_gain_is_neutral():
    result = pilot.decide(_plans({"identity_start-b2-pn": 0.005, "bn_branch-b2-pn": -0.05}))
    assert result["decision"] == "owner_told_residual_axis_neutral"
    assert result["residual"]["identity_start-b2-pn"]["eligible"] and not result["residual"]["bn_branch-b2-pn"]["gain"]


def test_rule_5_no_eligible_residual_arm():
    effect = {arm: -0.02 for arm in pilot.RESIDUAL}
    assert pilot.decide(_plans(effect))["decision"] == "owner_told_no_residual_arm_eligible"


def test_a_control_collapse_stops_the_rule():
    result = pilot.decide(_plans({}, collapses={(44, "b0", "s47", DATASETS[2])}))
    assert result["decision"] == "owner_told_control_collapse"


ANCHOR_COLLAPSES = {(42, pilot.ANCHOR, "s20", DATASETS[0]), (43, pilot.ANCHOR, "s47", DATASETS[1])}


@pytest.mark.parametrize("collapses, twin, decision", [
    (set(), None, "f3_not_tested_owner_told"),
    (ANCHOR_COLLAPSES, 0.0, "f3_dropped"),
    (ANCHOR_COLLAPSES, 0.4, "f3_adopted_for_its_scope"),
])  # fmt: skip
def test_rule_7_reads_the_anchor_and_its_twin(collapses, twin, decision):
    plans = _plans({}, collapses=collapses, twin=twin)
    f3 = pilot.decide(plans)["f3"]
    assert f3["decision"] == decision and f3["anchor_collapses"] == len(collapses)
    if twin == 0.4:
        assert f3["escaped"] == 2 and f3["median_shift_of_other_fits"] == pytest.approx(0.0)


def test_rule_7_a_shift_of_the_other_fits_blocks_adoption():
    plans = _plans({pilot.TWIN: -0.05}, collapses=ANCHOR_COLLAPSES, twin=0.4)
    assert pilot.decide(plans)["f3"]["decision"] == "f3_neither_owner_decides"


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_release_targets_this_contract_and_opens_one_gate(tmp_path, version):
    from capsprom.recon_global import check_release

    path = ROOT / f"configs/capsprom_primary_scale_pilot_v1_release_{version}.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("contract", "training_contract", "materialization_record"):
        assert hashlib.sha256((ROOT / scope[key]).read_bytes()).hexdigest() == scope[f"{key}_sha256"], key
    assert scope["maximum_fits"].startswith("126 ")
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
