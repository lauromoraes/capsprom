"""Runner of modeling pilot U (R-535, R-553) on its contract, fakes, and a tiny materialized dataset."""

import json
import random
from pathlib import Path

import pytest
import torch
import yaml
from test_modeling_pilot_q import _files, _release
from test_recon_global import _contract

from capsprom.canonical_neural import _canonical_training_config
from capsprom.final_fit_pilot import FOLDS
from capsprom.modeling_pilot_q import fit_config, run_queue
from capsprom.modeling_pilot_u import (
    ARMS,
    ENGINE_MODELS,
    MINUS10_CONSENSUS,
    TSS_INDEX,
    adjust_for,
    build_pwm,
    decide,
    diagnose,
    head_terms,
    load_pilot,
    make_u_fit,
    minus10_pwms,
    minus10_symmetry,
    prepare_plan,
    pwm_score,
    read_rows,
    reverse_complement,
)
from capsprom.models.capsprom_rc import CapsPromRC, CapsPromRCConfig
from capsprom.neural_training import build_neural_model
from capsprom.recon_global import (
    ReconFit,
    config_key,
    materialize_recon_training,
    materialized_files,
    model_contract,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_u_v1.yaml"
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}
LOCK = {"convolution_filters": 32, "convolution_kernel": 9, "primary_channels": 3, "primary_dim": 8,
        "primary_kernel": 9, "primary_stride": 2, "routing_iterations": 2, "routing_gradient_mode": "full",
        "learning_rate": 0.001, "batch_size": 16}  # fmt: skip
# Returned pilot outputs the contract pins; git-ignored, so absent on remote check hosts.
SNAPSHOTS = [ROOT / "outputs/remote_snapshots" / p for p in ("modeling_pilot_r_v1/decide.json",
             "capsprom_stem_norm_pilot_v1/readout.json", "capsprom_f1_rate_pilot_v1/readout.json")]  # fmt: skip
needs_snapshots = pytest.mark.skipif(
    not all(p.exists() for p in SNAPSHOTS), reason="the returned pilot snapshots are not on this machine"
)


@pytest.fixture(scope="module")
def pilot():
    if not all(p.exists() for p in SNAPSHOTS):
        pytest.skip("the returned pilot snapshots are not on this machine")
    return load_pilot(CONFIG, ROOT)


def _random(rng, n=81):
    return "".join(rng.choice("ACGT") for _ in range(n))


def _pwms(datasets, rng=random.Random(0)):
    pwm = build_pwm([_random(rng) for _ in range(20)], [_random(rng) for _ in range(20)])
    return {d: {f"fold{k}": pwm for k in FOLDS} for d in datasets}


@pytest.mark.parametrize("arm", ARMS)
def test_each_arm_is_the_lock_with_the_training_changes_and_its_model(pilot, arm, tmp_path):
    for dataset, lock in pilot.locks.items():
        base = _canonical_training_config(
            model_contract("capsprom", fit_config(lock, arm, 43), RULES), 43, tmp_path
        )
        job = adjust_for(arm, 2.0)(base)
        entry = next(d for d in pilot.config["design"]["datasets"] if d["dataset_id"] == dataset)
        assert job.model_name == ENGINE_MODELS[arm]
        assert job.learning_rate == pytest.approx(entry["learning_rate"], rel=1e-12)
        assert (job.batch_size, job.random_seed, job.capsule.vote_scaling) == (
            lock["batch_size"],
            43,
            "inverse_sqrt",
        )
        model = build_neural_model(job)
        assert (
            sum(p.numel() for p in model.parameters())
            == pilot.config["parameter_matching"]["counts"][dataset][arm]
        )
        if arm in ("U2", "U3"):
            assert (model.digit_capsules.beta is not None) == (arm == "U2")


@needs_snapshots
def test_load_refuses_a_changed_rate(tmp_path):
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["design"]["datasets"][0]["learning_rate"] *= 1.5
    changed = tmp_path / "modeling_pilot_u_v1.yaml"
    changed.write_text(yaml.safe_dump(config, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="learning rates"):
        load_pilot(changed, ROOT)


def test_pwm_finds_the_planted_box_and_the_divergent_match():
    rng = random.Random(1)
    start = TSS_INDEX - 12
    positives = [
        (s := _random(rng))[:start] + MINUS10_CONSENSUS + s[start + 6 :] for _ in range(50)
    ]
    pwm = build_pwm(positives, [_random(rng) for _ in range(200)])
    assert [("ACGT"[max(range(4), key=row.__getitem__)]) for row in pwm] == list(MINUS10_CONSENSUS)
    for _ in range(20):
        plain = _random(rng)
        window = plain[:start] + MINUS10_CONSENSUS + plain[start + 6 :]
        found = minus10_symmetry(pwm, window)
        assert found["forward_start"] == start and found["forward"] > 5
        # the reverse score reads forward indices a..a+5 on the RC strand, a within 2 of start + 1
        expected = max(
            pwm_score(pwm, reverse_complement(window[a : a + 6]))
            for a in range(start - 1, start + 4)
        )
        assert found["reverse"] == pytest.approx(expected)


def test_pwms_never_use_the_rows_of_their_fold():
    rng = random.Random(2)
    rows = [(_random(rng), 1, k) for k in FOLDS for _ in range(5)]
    marked = TSS_INDEX - 12
    rows += [
        ("C" * marked + "GGGGGG" + "C" * (81 - marked - 6), 1, 0)
    ] * 50  # fold-0 rows with a G box
    pwms = minus10_pwms({"d": rows})["d"]
    g = "ACGT".index("G")
    assert all(row[g] < 1.0 for row in pwms["fold0"])  # fold 0's own rows never enter its PWM
    assert all(row[g] > 1.0 for row in pwms["fold1"])


def _plan_with_means(means, dataset="d"):
    units = []
    for arm, values in means.items():
        for seed, value in enumerate(values, start=42):
            units.append(
                {
                    "key": f"{dataset}--{arm}--s{seed}",
                    "dataset_id": dataset,
                    "arm": arm,
                    "seed": seed,
                    "jobs": {
                        f"fold{k}": {"status": "completed", "best_validation_mcc": value}
                        for k in FOLDS
                    },
                }
            )
    return {"datasets": [{"dataset_id": dataset, "lock": LOCK}], "units": units}


def test_decide_applies_the_rule_with_the_beta_guard(pilot):
    base = {"U0": [0.50, 0.52, 0.51], "U1": [0.50, 0.52, 0.51]}
    kept = decide(
        _plan_with_means(base | {"U2": [0.495, 0.515, 0.50], "U3": [0.48, 0.50, 0.49]}),
        pilot.config,
    )
    assert kept["u2_kept"] is True and kept["head_needs_no_orientation"] is False
    bounds = decide(
        _plan_with_means(base | {"U2": [0.49, 0.51, 0.50], "U3": [0.48, 0.50, 0.49]}), pilot.config
    )
    assert bounds["u2_kept"] is True  # -delta and +delta exactly reach their bounds
    no_beta = decide(
        _plan_with_means(base | {"U2": [0.50, 0.52, 0.51], "U3": [0.50, 0.52, 0.51]}), pilot.config
    )
    assert no_beta["u2_kept"] is False and no_beta["head_needs_no_orientation"] is True
    collapsed = decide(
        _plan_with_means(base | {"U2": [0.50, 0.02, 0.51], "U3": [0.0, 0.0, 0.0]}), pilot.config
    )
    assert collapsed["collapses"]["U3/d"] == 15 and collapsed["collapses"]["U2/d"] == 5


class _FakeFit:
    calls: list = []

    def __init__(self, pilot, root, plan, unit, output_dir, *, release_sha256=None, device=None):
        self.output_dir = output_dir / "units" / unit["key"]

    def __call__(self, config, identity, fold):
        _FakeFit.calls.append(config["pilot_arm"])
        job = self.output_dir / "jobs" / config_key(config) / identity / f"fold-{fold}"
        job.mkdir(parents=True)
        score = 0.5 + 0.01 * ARMS.index(config["pilot_arm"])
        (job / "result.json").write_text(json.dumps({"best_validation_mcc": score, "best_epoch": 3,
                                                     "epochs_completed": 18}))  # fmt: skip
        history = [{"epoch": e, "validation_mcc": score if e > 6 else 0.0} for e in range(1, 19)]
        (job / "state.json").write_text(json.dumps({"history": history}))
        return score


def test_plan_runs_and_decides(pilot, tmp_path):
    assert pilot.config["execution_gates"]["training_enabled"] is False
    with pytest.raises(ValueError, match="blocked"):
        pilot.gate(None)
    out = tmp_path / "out"
    plan = prepare_plan(pilot, _files(pilot), _pwms(pilot.locks), out)
    assert len(plan["units"]) == 60 and (out / "minus10_pwm.json").exists()
    with pytest.raises(FileExistsError):
        prepare_plan(pilot, _files(pilot), _pwms(pilot.locks), out)
    _FakeFit.calls = []
    run_queue(pilot, ROOT, out, release_path=_release(tmp_path, pilot.sha256), fit_factory=_FakeFit)
    assert len(_FakeFit.calls) == 300
    result = decide(json.loads((out / "plan_state.json").read_text()), pilot.config, out)
    # fake scores rise with the arm index: U2 - U1 = +0.01 passes, U2 - U3 = -0.01 fails the beta guard
    assert (result["u2_matches_u1"], result["u2_beats_u3"], result["u2_kept"]) == (
        True,
        False,
        False,
    )
    assert set(result["late_starts"].values()) == {25}  # every fold starts after epoch 5


def test_u_fit_uses_the_arm_adjust(pilot, tmp_path):
    plan = {"datasets": [{"dataset_id": d, "files": f} for d, f in _files(pilot).items()]}
    unit = {"key": "k", "dataset_id": next(iter(pilot.locks)), "arm": "U2", "seed": 44}
    fit = make_u_fit(pilot, ROOT, plan, unit, tmp_path, device="cpu")
    assert fit.tags["capsprom.pilot_arm"] == "U2" and fit.seed == 44
    base = _canonical_training_config(
        model_contract("capsprom", fit_config(LOCK, "U2", 44), RULES), 44, tmp_path
    )
    job = fit.adjust(base)
    assert (job.model_name, job.learning_rate, job.capsule.primary_channels) == (
        "capsprom_rc_signed",
        0.002,
        4,
    )


def test_head_terms_match_the_oriented_contributions():
    torch.manual_seed(0)
    config = CapsPromRCConfig(**{k: v for k, v in LOCK.items() if k not in ("learning_rate", "batch_size")}
                              | {"primary_channels": 4, "vote_scaling": "inverse_sqrt"},
                              head="signed", rc_minus_dims=8, oriented_bias=True)  # fmt: skip
    model = CapsPromRC(config)
    with torch.no_grad():
        model.digit_capsules.beta.normal_()
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (5, 81)), 4).float()
    with torch.no_grad():
        terms = head_terms(model, x)
        lengths = model(x).scores
    assert torch.allclose(terms["maps"].sum(-1), terms["inner"], atol=1e-6)
    squared = terms["total"]
    assert torch.allclose(
        lengths,
        squared / (1 + squared) / torch.sqrt(squared + 1e-8) * torch.sqrt(squared),
        atol=1e-5,
    )


def test_diagnose_rescores_validation_rows(pilot, tmp_path):
    contract_path = _contract(tmp_path, gate=True)
    materialize_recon_training(contract_path, tmp_path)
    contract = yaml.safe_load(contract_path.read_text())
    files = {"d1.recon": materialized_files(contract, tmp_path, "d1.recon")}
    training = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
    rows = read_rows(tmp_path, files["d1.recon"])
    assert {f for _, _, f in rows} == set(FOLDS)
    out = tmp_path / "pilot"
    out.mkdir()
    pwms = minus10_pwms({"d1.recon": rows})
    (out / "minus10_pwm.json").write_text(json.dumps(pwms))
    from capsprom.data.loading import sha256_file

    plan = {"config_sha256": pilot.sha256, "minus10_pwm": {"path": "minus10_pwm.json",
                                                           "sha256": sha256_file(out / "minus10_pwm.json")},
            "datasets": [{"dataset_id": "d1.recon", "lock": LOCK, "files": files["d1.recon"]}],
            "units": [{"key": f"d1--{arm}--s43", "dataset_id": "d1.recon", "arm": arm, "seed": 43,
                       "jobs": {f"fold{k}": {"status": "completed"} for k in FOLDS}} for arm in ARMS]}  # fmt: skip
    (out / "plan_state.json").write_text(json.dumps(plan))

    def factory(pilot, root, plan, unit, output_dir, **_):
        return ReconFit("capsprom", tmp_path, output_dir / "units" / unit["key"], files, training, seed=43,
                        adjust=adjust_for(unit["arm"], 2.0))  # fmt: skip

    for unit in plan["units"]:
        fit = factory(pilot, tmp_path, plan, unit, out)
        for fold in FOLDS:
            fit(fit_config(LOCK, unit["arm"], 43), "d1.recon", fold)
    report = diagnose(pilot, tmp_path, out, fit_factory=factory)
    assert set(report) == {f"d1--{arm}--s43" for arm in ARMS}
    assert report["d1--U3--s43"]["mean_absolute_gap"] == pytest.approx(
        0.0, abs=1e-5
    )  # exactly invariant
    u2 = report["d1--U2--s43"]
    assert u2["rows"] == len(rows) and len(u2["beta_norm_by_class"]) == 2
    assert len(u2["position_center_offsets"]) == len(u2["position_map_by_label"]["label1"][0])
    assert u2["minus10"]["positives"] == sum(y for _, y, _ in rows)
