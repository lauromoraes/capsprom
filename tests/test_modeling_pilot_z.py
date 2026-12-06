import dataclasses
import json
from pathlib import Path

import pytest
import torch
from test_modeling_pilot_u import LOCK

from capsprom.canonical_neural import _canonical_training_config
from capsprom.g3_test import training_settings
from capsprom.modeling_pilot_q import fit_config
from capsprom.modeling_pilot_u import adjust_for
from capsprom.modeling_pilot_z import (
    anchor_jobs,
    arm_adjust,
    decide,
    family_rates,
    intergenic_row_ids,
    load_pilot,
    prepare_plan,
    recode_intergenic,
    run,
)
from capsprom.models.capsprom import margin_loss_rows
from capsprom.neural_training import (
    MODEL_ADAPTERS,
    _epoch_config,
    _serializable_contract,
    build_neural_model,
    run_training_with_validation,
)
from capsprom.recon_global import model_contract

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/modeling_pilot_z_v1.yaml"
PLAN = ROOT / "outputs/remote_snapshots/capsprom_g3_local_final_v2/plan_state.json"  # git-ignored
RULES = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 1, "patience": 1}
APPROVED_SHA256 = "5cb3c9d4754ae8c8de888470fa6d84b5bc354e24de837584663936ad96d6c0bd"  # R-685
FIELDS = ("label_smoothing", "trim_fraction", "trim_start_epoch", "intergenic_negative_weight")


def test_the_contract_is_the_approved_one():
    from capsprom.data.loading import sha256_file

    assert sha256_file(CONFIG) == APPROVED_SHA256  # a change needs a new version


def _engine(tmp_path, **changes):
    base = _canonical_training_config(model_contract("capsprom", fit_config(LOCK, "Z0", 42), RULES), 42, tmp_path)
    return dataclasses.replace(adjust_for("U0", 2.0)(base), **changes)


def _batch():
    torch.manual_seed(0)
    x = torch.nn.functional.one_hot(torch.randint(0, 4, (10, 81)), 4).float()
    return x, torch.tensor([1, 0, 2, 1, 0, 2, 2, 1, 0, 1])


def test_engine_fields_are_absent_when_off_and_checked(tmp_path):
    plain = _engine(tmp_path)
    assert not plain.robust_loss
    assert not set(FIELDS) & set(_serializable_contract(plain))  # earlier state hashes stay valid
    on = _engine(tmp_path, trim_fraction=0.1, trim_start_epoch=6)
    assert {k: _serializable_contract(on)[k] for k in ("trim_fraction", "trim_start_epoch")} == {
        "trim_fraction": 0.1, "trim_start_epoch": 6}  # fmt: skip
    assert _epoch_config(on, 5).trim_fraction == 0.0 and _epoch_config(on, 6) is on
    for bad in ({"label_smoothing": 0.5}, {"trim_fraction": 1.0}, {"intergenic_negative_weight": 0.0},
                {"label_smoothing": 0.1, "reconstruction_weight": 0.1},
                {"label_smoothing": 0.1, "negative_class_weight": 0.5}):  # fmt: skip
        with pytest.raises(ValueError):
            _engine(tmp_path, **bad)


class _Fixed(torch.nn.Module):
    """A model whose capsule scores are fixed, so every row has its own loss."""

    def __init__(self):
        super().__init__()
        self.scores = torch.tensor([[0.2, 0.7], [0.1, 0.9], [0.6, 0.3], [0.5, 0.5], [0.05, 0.2],
                                    [0.3, 0.8], [0.9, 0.1], [0.4, 0.2], [0.7, 0.6], [0.0, 0.95]])  # fmt: skip

    def forward(self, features, labels=None):
        return type("Output", (), {"scores": self.scores})()


@pytest.mark.parametrize("changes", [{"label_smoothing": 0.1}, {"trim_fraction": 0.3},
                                     {"intergenic_negative_weight": 0.5}])  # fmt: skip
def test_robust_loss_matches_its_formula_and_leaves_validation_alone(tmp_path, changes):
    config = _engine(tmp_path, **changes)
    plain = _engine(tmp_path)
    x, coded = _batch()
    y = torch.where(coded == 2, 0, coded)
    loss = MODEL_ADAPTERS[config.model_name].loss
    model = _Fixed().train()
    scores = model.scores
    rows = margin_loss_rows(y, scores)
    eps = config.label_smoothing
    rows = (1 - eps) * rows + eps * margin_loss_rows(1 - y, scores)
    weights = torch.where(coded == 2, config.intergenic_negative_weight, 1.0)
    dropped = int(config.trim_fraction * len(rows))
    if dropped:
        weights[rows.argsort(descending=True)[:dropped]] = 0.0
    expected = (weights * rows).sum() / weights.sum()
    assert float(loss(model, x, coded, config)[0]) == pytest.approx(float(expected))
    assert float(expected) != pytest.approx(float(margin_loss_rows(y, scores).mean()))
    real = build_neural_model(config).eval()  # validation: the default loss on the original labels
    with torch.no_grad():
        assert float(loss(real, x, y, config)[0]) == float(loss(real, x, y, plain)[0])


def test_one_epoch_fit_accepts_intergenic_coded_training_labels(tmp_path):
    torch.manual_seed(1)
    bases = "ACGT"
    seqs = ["".join(bases[i] for i in torch.randint(0, 4, (81,)).tolist()) for _ in range(40)]
    labels = [1, 0, 2, 0] * 10
    config = _engine(tmp_path, intergenic_negative_weight=0.5, label_smoothing=0.1, trim_fraction=0.1)
    result = run_training_with_validation(seqs[:32], labels[:32], seqs[32:], [min(v, 1) for v in labels[32:]],
                                          config, "a" * 64, 0)  # fmt: skip
    assert result.epochs_completed == 1


def test_intergenic_rows_are_found_and_recoded(tmp_path):
    path = tmp_path / "train.csv"
    path.write_text("record_id,sequence,label,group,negative_family\n"
                    "a,AC,1,1,positive\nb,AC,0,1,negative_intergenic\nc,AC,0,2,negative_cds\n"
                    "d,AC,0,2,negative_intergenic\n")  # fmt: skip
    ids = intergenic_row_ids(tmp_path, {"train_path": "train.csv"})
    assert ids == {"row-000000002", "row-000000004"}
    rows, _, facts = recode_intergenic(ids)([("A", 1, "row-000000001"), ("C", 0, "row-000000002"),
                                             ("G", 0, "row-000000003")], None)  # fmt: skip
    assert rows == [("A", 1), ("C", 2), ("G", 0)] and facts == {"training_intergenic_share": 1 / 3}
    path.write_text(path.read_text().replace("b,AC,0,1,negative_intergenic", "b,AC,1,1,negative_intergenic"))
    with pytest.raises(ValueError, match="not a negative"):
        intergenic_row_ids(tmp_path, {"train_path": "train.csv"})


def test_family_rates():
    rates = family_rates([1, 1, 0, 0, 0], ["positive", "positive", "negative_cds", "negative_intergenic",
                                          "negative_intergenic"], [0.9, 0.5, 0.6, 0.4, 0.7])  # fmt: skip
    assert rates == {"positive_recall": 0.5, "fpr_cds": 1.0, "fpr_intergenic": 0.5}


def _pilot(tmp_path):
    try:
        pilot = load_pilot(CONFIG, ROOT)
    except FileNotFoundError:  # the pinned v2 plan and the training files are git-ignored
        pytest.skip("pinned v2 plan or training files absent")
    return dataclasses.replace(pilot, output_root=tmp_path / "out")


def test_contract_pins_arms_and_engine_configs(tmp_path):
    pilot = _pilot(tmp_path)
    assert pilot.config["execution_gates"] == {"training_enabled": False, "test_evaluation_enabled": False}
    assert len(pilot.datasets) == 7 and pilot.seeds == [13, 29, 42]
    assert set(pilot.config["decision"]["noisy_datasets"]) < set(pilot.datasets)
    dataset = pilot.datasets[0]
    lock = pilot.stage.locks[dataset]["config"]
    base = _canonical_training_config(model_contract("capsprom", lock, training_settings(pilot.stage, "cpu")), 13,
                                      tmp_path)  # fmt: skip
    z0 = arm_adjust(pilot, "Z0")(base)
    assert z0.capsule.vote_scaling == "inverse_sqrt" and z0.learning_rate == 2 * base.learning_rate
    assert not z0.robust_loss and z0.reconstruction_weight == 0.0
    assert arm_adjust(pilot, "Z1")(base) == dataclasses.replace(z0, label_smoothing=0.1)
    assert arm_adjust(pilot, "Z2")(base) == dataclasses.replace(z0, trim_fraction=0.1, trim_start_epoch=6)
    assert arm_adjust(pilot, "Z3")(base) == dataclasses.replace(z0, intergenic_negative_weight=0.5)
    assert len(anchor_jobs(pilot, ROOT)) == 105
    with pytest.raises(ValueError, match="closed"):
        run(pilot, ROOT)


def test_run_checks_first_resumes_and_decides(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(pilot, ROOT)
    assert len(plan["units"]) == 63
    with pytest.raises(FileExistsError):
        prepare_plan(pilot, ROOT)
    anchor = anchor_jobs(pilot, ROOT)
    calls = []

    class Fake:
        def __init__(self, dataset, arm, seed, shift):
            self.output_dir, self.arm, self.seed, self.shift = tmp_path / "fake" / arm / str(seed), arm, seed, shift

        def __call__(self, config, dataset, fold):
            calls.append((dataset, self.arm, self.seed, fold))
            job = anchor[(dataset, self.seed, fold)]
            gain = self.shift if "-02-" in dataset or "-10-" in dataset else 0.0
            from capsprom.recon_global import config_key

            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            (out / "result.json").write_text(json.dumps({
                "best_epoch": job["best_epoch"], "best_validation_mcc": job["best_validation_mcc"] + gain,
                "epochs_completed": 9, "mlflow_run_id": None}))  # fmt: skip

    def factory(shift):
        return lambda pilot, root, dataset, arm, seed, **_: Fake(dataset, arm, seed, shift)

    first = run(pilot, ROOT, limit=2, fit_factory=factory(0.02))
    assert first["check"] == "passed" and len(first["ran"]) == 2 and len(calls) == 1 + 10
    run(pilot, ROOT, fit_factory=factory(0.02))
    assert len(calls) == 1 + 315  # the check is not rerun; completed jobs are skipped
    result = decide(pilot, json.loads((pilot.output_root / "plan_state.json").read_text()), anchor)
    for arm in ("Z1", "Z2", "Z3"):
        assert result["arms"][arm]["helps"] is True
        assert len(result["arms"][arm]["noisy_up"]) == 2 and result["arms"][arm]["down"] == []


def test_failed_check_stops_the_run(tmp_path, monkeypatch):
    pilot = _pilot(tmp_path)
    monkeypatch.setitem(pilot.config["execution_gates"], "training_enabled", True)
    plan = prepare_plan(pilot, ROOT)

    class Off:
        output_dir = tmp_path / "off"

        def __call__(self, config, dataset, fold):
            from capsprom.recon_global import config_key

            out = self.output_dir / "jobs" / config_key(config) / dataset / f"fold-{fold}"
            out.mkdir(parents=True, exist_ok=True)
            expected = plan["check"]["expected"]
            (out / "result.json").write_text(json.dumps({**expected, "best_validation_mcc":
                                                         expected["best_validation_mcc"] + 1e-6}))  # fmt: skip

    with pytest.raises(RuntimeError, match="equivalence"):
        run(pilot, ROOT, fit_factory=lambda *a, **k: Off())
    assert json.loads((pilot.output_root / "plan_state.json").read_text())["check"]["status"] == "failed"


def test_the_release_targets_the_approved_contract_and_opens_only_training():
    import yaml

    from capsprom.recon_global import check_release

    path = ROOT / "configs/modeling_pilot_z_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert release["scope"]["pilot_contract_sha256"] == APPROVED_SHA256
    assert set(release["execution_gates"]) == {"training_enabled"}
    if release["release"]["status"] != "authorized":  # a draft never opens the gate
        assert release["execution_gates"]["training_enabled"] is False
        with pytest.raises(ValueError, match="does not open"):
            check_release(path, "pilot_contract_sha256", APPROVED_SHA256, "training_enabled")
    else:
        assert check_release(path, "pilot_contract_sha256", APPROVED_SHA256, "training_enabled")


def test_diagnose_scores_each_fold_checkpoint_on_its_validation_rows(tmp_path, monkeypatch):
    import capsprom.g3_seed_ensemble as ens
    from capsprom.modeling_pilot_z import diagnose

    pilot = _pilot(tmp_path)
    labels = {}  # sequence -> label, so the fake model is a perfect classifier
    seen = []

    def fake_predictor(stage):
        def predict(path, config, seed, sequences):
            seen.append((path, len(sequences)))
            return __import__("numpy").array([0.9 if labels[s] else 0.1 for s in sequences])

        return predict

    monkeypatch.setattr(ens, "checkpoint_predictor", fake_predictor)
    pilot = dataclasses.replace(pilot, config={**pilot.config, "design": {**pilot.config["design"],
                                                                          "datasets": pilot.datasets[4:5]}})  # fmt: skip
    import csv

    files = pilot.stage.study.fit(ROOT, device="cpu").datasets[pilot.datasets[0]]
    with (ROOT / files["train_path"]).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    labels.update({r["sequence"]: r["label"] == "1" for r in rows})
    unit = {"dataset_id": pilot.datasets[0], "arm": "Z1", "seed": 13,
            "jobs": {f"fold{k}": {"status": "completed"} for k in range(5)}}  # fmt: skip
    report = diagnose(pilot, ROOT, {"units": [unit]})[pilot.datasets[0]]
    assert report["Z2"] is None and report["Z3"] is None
    for arm in ("Z0", "Z1"):
        assert report[arm] == {"positive_recall": 1.0, "fpr_cds": 0.0, "fpr_intergenic": 0.0}
    assert len(seen) == 15 + 5 and sum(n for _, n in seen[:5]) == len(rows)  # Z0: 3 seeds x 5 folds
    assert all("capsprom_g3_local_final_v2/epochs/seed-" in p.as_posix() for p, _ in seen[:15])
    assert all("units/Z1/seed-13" in p.as_posix() for p, _ in seen[15:])
