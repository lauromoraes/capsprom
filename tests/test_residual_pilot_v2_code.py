import json
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")

from capsprom import residual_pilot_v2 as pilot_v2  # noqa: E402
from capsprom.capsule_diagnostics import measure  # noqa: E402
from capsprom.weight_decay_pilot import plan_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs/capsprom_global_recon_residual_pilot_v2.yaml"
PILOT = pilot_v2.load_pilot(CONTRACT, ROOT)
BASES = {base["id"]: base for base in PILOT["base_configurations"]}
SEEDS = [int(s) for s in PILOT["design"]["seeds"]]
DATASETS = [d["dataset_id"] for d in PILOT["design"]["datasets"]]


def test_contract_loads_with_eleven_arms_and_f1():
    assert len(pilot_v2.ARMS) == 11 and pilot_v2.ARMS["b0"] == (0, "post_add")
    assert PILOT["_sha256"]


def test_run_refuses_without_a_release():
    with pytest.raises(ValueError, match="training_enabled is closed"):
        pilot_v2.run(CONTRACT, ROOT, release_path=None)


def _fake_run_arms(output_root, collapse_at=None, calls=None):
    """Write completed plans and histories as the shared loop would, without training."""

    def fake(pilot, root, adjusts, *, release_path, device, max_fits):
        calls.append((tuple(adjusts), max_fits))
        for seed in SEEDS:
            for arm in adjusts:
                jobs = []
                for point in BASES:
                    for dataset in DATASETS:
                        mcc = 0.0 if (seed, point, dataset) == collapse_at else 0.6
                        jobs.append({"point_id": point, "dataset_id": dataset, "status": "completed",
                                     "best_validation_mcc": mcc})  # fmt: skip
                        folder = pilot_v2.job_dir(output_root, seed, arm, BASES[point], dataset)
                        folder.mkdir(parents=True, exist_ok=True)
                        history = [{"epoch": e, "validation_mcc": mcc if e < 8 else 0.6} for e in range(1, 12)]
                        (folder / "state.json").write_text(json.dumps({"history": history}))
                path = plan_path(output_root, seed, arm)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps({"jobs": jobs}))
        return output_root

    return fake


def test_a_b0_collapse_stops_before_the_residual_arms(tmp_path):
    calls = []
    fake = _fake_run_arms(tmp_path, collapse_at=(43, "s20", DATASETS[0]), calls=calls)
    result = pilot_v2.run(CONTRACT, ROOT, release_path=None, run_arms=fake)
    assert result["stage"] == "control" and not result["control"]["passes"]
    assert result["control"]["collapsed"] == [[43, "s20", DATASETS[0], 0.0]]
    assert result["control"]["late_starts"] == 1  # only the collapsed fit starts after epoch 5
    assert calls == [(("b0",), None)]


def test_a_clean_b0_runs_the_ten_residual_arms_within_the_budget(tmp_path):
    calls = []
    result = pilot_v2.run(CONTRACT, ROOT, release_path=None, run_arms=_fake_run_arms(tmp_path, calls=calls),
                          max_fits=30)  # fmt: skip
    assert result["stage"] == "residual" and result["control"]["passes"]
    assert result["control"]["fits"] == 18 and result["control"]["late_starts"] == 0
    assert calls[0] == (("b0",), 30)
    assert set(calls[1][0]) == set(pilot_v2.ARMS) - {"b0"} and calls[1][1] == 12


@pytest.mark.parametrize("arm", ["b0", "bn_branch-b2"])
def test_diagnose_rebuilds_the_arm_model_from_its_job_folder(tmp_path, arm):
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.neural_training import build_neural_model, encode_one_hot
    from capsprom.recon_global import RUNNER_CONTRACT_VERSION, model_contract

    training = {"runner_contract_version": RUNNER_CONTRACT_VERSION, "device": "cpu",
                "maximum_epochs": 50, "patience": 15}  # fmt: skip
    folder = pilot_v2.job_dir(tmp_path, 42, arm, BASES["s47"], DATASETS[0])
    settings = pilot_v2.adjust_for(*pilot_v2.ARMS[arm])(
        _canonical_training_config(model_contract("capsprom", BASES["s47"], training), 42, folder)
    )
    torch.manual_seed(0)
    model = build_neural_model(settings)
    assert model.config.stem_residual_blocks == pilot_v2.ARMS[arm][0] and model.config.vote_scaling == "inverse_sqrt"
    folder.mkdir(parents=True)
    torch.save({"model_state": model.state_dict()}, settings.checkpoint_path)
    sequences = ["ACGT" * 20 + "A", "TTGACA" * 13 + "TGC"] * 4
    assert pilot_v2.diagnose_checkpoint(settings, sequences) == measure(model, encode_one_hot(sequences, 81))


def _plans(effect, collapse=None, noise=0.01):
    """Plans keyed by (seed, arm): b0 at 0.6 plus seed noise, each arm at b0 + effect[arm]."""

    jitter = {42: -noise, 43: 0.0, 44: noise}
    plans = {}
    for seed in SEEDS:
        for arm in pilot_v2.ARMS:
            jobs = []
            for point in BASES:
                for dataset in DATASETS:
                    mcc = 0.6 + jitter[seed] + effect.get(arm, 0.0)
                    if (seed, arm, point, dataset) == collapse:
                        mcc = 0.0
                    jobs.append({"point_id": point, "dataset_id": dataset, "status": "completed",
                                 "best_validation_mcc": mcc})  # fmt: skip
            plans[(seed, arm)] = {"jobs": jobs}
    return plans


def test_rule_2_identity_start_by_default():
    result = pilot_v2.decide(_plans({"bottleneck-b2": 0.005}))
    assert result["decision"] == "identity_start" and result["noise_floor"] == pytest.approx(0.01)


def test_rule_3_a_variant_beating_identity_start_by_more_than_the_floor():
    result = pilot_v2.decide(_plans({"bn_branch-b2": 0.03, "dilated-b2": 0.02}))
    assert result["chosen"] == "bn_branch" and result["combination_note"]
    assert result["beating_identity_start"] == ["bn_branch", "dilated"]


def test_rule_1_a_collapse_or_a_deficit_makes_a_variant_ineligible():
    result = pilot_v2.decide(_plans({"bn_branch-b2": 0.05, "dilated-b2": -0.02},
                                    collapse=(42, "bn_branch-b1", "s20", DATASETS[0])))  # fmt: skip
    assert not result["variants"]["bn_branch"]["eligible"] and not result["variants"]["dilated"]["eligible"]
    assert result["decision"] == "identity_start"


def test_rule_4_no_new_variant_eligible():
    effect = {f"{v}-b2": -0.02 for v in pilot_v2.NEW_VARIANTS}
    assert pilot_v2.decide(_plans(effect))["decision"] == "owner_told_no_new_variant_eligible"


def test_rule_5_a_control_collapse_stops_the_rule():
    result = pilot_v2.decide(_plans({}, collapse=(44, "b0", "s47", DATASETS[2])))
    assert result["decision"] == "owner_told_control_collapse"
    assert result["control_collapses"] == [(44, "s47", DATASETS[2], 0.0)]


def test_rule_6_identity_start_not_eligible_names_the_best_other():
    result = pilot_v2.decide(_plans({"identity_start-b2": -0.02, "dilated-b2": 0.001, "bn_branch-b2": 0.004}))
    assert result["decision"] == "owner_decides_identity_start_not_eligible" and result["named"] == "bn_branch"


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    import hashlib

    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/capsprom_global_recon_residual_pilot_v2_release_v1.yaml"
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


def test_job_dir_matches_the_folder_the_shared_loop_writes():
    # run_recon_screening keys the folder on the configuration without its id; these are the
    # folders the first homegpu01 run wrote (R-630)
    assert pilot_v2.job_dir(Path("o"), 42, "b0", BASES["s20"], DATASETS[0]).parts[4] == "5edb258776a0f3a4"
    assert pilot_v2.job_dir(Path("o"), 42, "b0", BASES["s47"], DATASETS[0]).parts[4] == "a2f222a3b983cd97"
