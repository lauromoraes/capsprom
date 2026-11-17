import json
import random
from pathlib import Path

import pytest
import yaml

from capsprom.data.loading import sha256_file
from capsprom.lr_batch_sweep import (
    cell_config,
    is_reference_cell,
    job_contract,
    run_unit,
    summarize,
    unit_key,
)
from capsprom.modeling_pilot import arm_config
from capsprom.modeling_pilot import unit_key as pilot_unit_key
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/capsprom_lr_batch_sweep_v1.yaml"
RELEASE = ROOT / "configs/capsprom_lr_batch_sweep_release_v1.yaml"
PILOT = ROOT / "configs/modeling_pilot_p_v1.yaml"


def _config():
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def test_contract_is_closed_and_matches_the_design():
    config = _config()
    design = config["design"]
    assert config["execution_gates"]["training_enabled"] is False
    assert design["grid"]["learning_rates"] == [3e-5, 1e-4, 3e-4, 1e-3]
    assert design["grid"]["batch_sizes"] == [16, 32, 64, 128]
    assert design["seeds"] == [42, 43, 44] and design["folds"] == [0, 1, 2, 3, 4]
    assert design["fits"] == 3 * 16 * 3 * 5 and design["new_fits_if_reference_cell_imported"] == 675
    pilot = yaml.safe_load(PILOT.read_text(encoding="utf-8"))
    assert design["datasets"] == pilot["design"]["datasets"]
    assert design["models"] == pilot["design"]["models"]
    assert config["reuse"]["pilot_config_sha256"] == sha256_file(PILOT)


def test_release_opens_only_training_and_pins_the_config():
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    assert release["scope"]["pilot_config_sha256"] == sha256_file(CONFIG)
    expected = release["release"]["status"] == "authorized"  # R-241
    assert release["execution_gates"] == {"training_enabled": expected}
    assert yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["execution_gates"]["training_enabled"] is False


@pytest.mark.parametrize("lr,batch", [(3e-5, 16), (1e-3, 128), (1e-4, 64)])
def test_cells_change_only_learning_rate_and_batch(lr, batch, tmp_path):
    config = _config()
    job = cell_config(config, ROOT, lr, batch, 43, tmp_path, "cpu")
    reference = arm_config(yaml.safe_load(PILOT.read_text(encoding="utf-8")), ROOT, "A0", 43, 2, tmp_path, "cpu")
    assert (job.learning_rate, job.batch_size) == (lr, batch)
    for field in ("model_name", "capsule", "maximum_epochs", "patience", "random_seed", "learning_rate_schedule"):
        assert getattr(job, field) == getattr(reference, field)


def test_reference_cell_contract_equals_pilot_a0(tmp_path):
    config = _config()
    assert is_reference_cell(config, 1e-4, 64) and not is_reference_cell(config, 1e-4, 32)
    sweep = cell_config(config, ROOT, 1e-4, 64, 42, tmp_path / "sweep", "cuda")
    pilot = arm_config(yaml.safe_load(PILOT.read_text(encoding="utf-8")), ROOT, "A0", 42, 0, tmp_path / "pilot", "cuda")
    assert job_contract(sweep, "abc", 1) == job_contract(pilot, "abc", 1)
    assert job_contract(sweep, "abc", 1) != job_contract(sweep, "abc", 2)


def _records(path: Path) -> None:
    rng = random.Random(0)
    lines = ["record_id,sequence,label,group,partition"]
    for i in range(60):
        partition = "test" if i % 6 == 5 else f"train:{i % 5}"
        sequence = "".join(rng.choice("ACGT") for _ in range(81))
        lines.append(f"r{i},{sequence},{i % 2},g{i},{partition}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _setup(tmp_path, *, tamper_fold=None):
    config = _config()
    config["design"]["datasets"] = config["design"]["datasets"][:1]
    config["inputs"]["training_contract"] = str(ROOT / config["inputs"]["training_contract"])
    config["design"]["models"]["capsprom"]["configuration"] = str(ROOT / config["design"]["models"]["capsprom"]["configuration"])
    dataset_id = config["design"]["datasets"][0]["dataset_id"]
    config_path = tmp_path / "sweep.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    records = tmp_path / "records.csv"
    _records(records)
    records_sha = sha256_file(records)
    output = tmp_path / "out"
    key = unit_key(dataset_id, 1e-4, 64, 42)
    plan = {"config_sha256": sha256_file(config_path),
            "datasets": [{"dataset_id": dataset_id, "records_path": records.relative_to(tmp_path).as_posix(),
                          "records_sha256": records_sha}],
            "units": [{"key": key, "dataset_id": dataset_id, "learning_rate": 1e-4, "batch_size": 64, "seed": 42,
                       "jobs": {f"fold{k}": {"status": "pending"} for k in range(5)}}]}
    output.mkdir()
    write_json_atomic(output / "plan_state.json", plan)
    pilot_out = tmp_path / "pilot"
    pilot_key = pilot_unit_key(dataset_id, "A0", 42)
    jobs = {}
    pilot_config = yaml.safe_load(PILOT.read_text(encoding="utf-8"))
    for fold in range(5):
        job = arm_config(pilot_config, ROOT, "A0", 42, fold, pilot_out / "units" / pilot_key / f"fold{fold}", "cuda")
        contract = job_contract(job, records_sha, fold)
        if fold == tamper_fold:
            contract["learning_rate"] = 0.001
        contract.update({"checkpoint_path": "x", "state_path": "y"})
        state = {"contract": contract, "best_epoch": 10 + fold, "best_validation_mcc": 0.5 + fold / 100}
        write_json_atomic(pilot_out / "units" / pilot_key / f"fold{fold}" / "state.json", state)
        jobs[f"fold{fold}"] = {"status": "completed", "best_epoch": 10 + fold,
                               "best_validation_mcc": 0.5 + fold / 100, "epochs_completed": 25 + fold}
    write_json_atomic(pilot_out / "plan_state.json", {"config_sha256": config["reuse"]["pilot_config_sha256"],
                                                      "units": [{"key": pilot_key, "jobs": jobs}]})
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    release["scope"]["pilot_config_sha256"] = sha256_file(config_path)
    release["execution_gates"]["training_enabled"] = True
    release_path = tmp_path / "release.yaml"
    release_path.write_text(yaml.safe_dump(release), encoding="utf-8")
    return config_path, output, key, release_path, pilot_out


def test_training_is_gated(tmp_path):
    config_path, output, key, _, pilot_out = _setup(tmp_path)
    with pytest.raises(ValueError, match="blocked"):
        run_unit(config_path, tmp_path, output, key, pilot_output=pilot_out)


def test_reference_cell_is_imported_without_training(tmp_path):
    config_path, output, key, release, pilot_out = _setup(tmp_path)
    unit = run_unit(config_path, tmp_path, output, key, release_path=release, pilot_output=pilot_out)
    assert all(job["source"] == "imported_from_pilot_p" for job in unit["jobs"].values())
    assert [job["best_epoch"] for job in unit["jobs"].values()] == [10, 11, 12, 13, 14]
    assert not (output / "units").exists()  # nothing was trained
    plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    row = summarize(plan, _config())["cells"][0]
    assert row["imported_folds"] == 5 and row["median_mcc"] == pytest.approx(0.52)


def test_a_different_pilot_contract_is_not_imported(tmp_path, monkeypatch):
    config_path, output, key, release, pilot_out = _setup(tmp_path, tamper_fold=3)
    trained = []

    def fake_training(*args, **kwargs):
        trained.append(args[-1])
        from capsprom.neural_training import NeuralTrainingResult
        return NeuralTrainingResult(7, 0.4, 22, Path("best.pt"))

    monkeypatch.setattr("capsprom.lr_batch_sweep.run_training_with_validation", fake_training)
    unit = run_unit(config_path, tmp_path, output, key, release_path=release, pilot_output=pilot_out)
    assert trained == [3]
    assert unit["jobs"]["fold3"]["source"] == "trained"
    assert sum(job["source"] == "imported_from_pilot_p" for job in unit["jobs"].values()) == 4
