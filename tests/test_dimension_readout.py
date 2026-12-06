"""Two-arm readout of the capsule-dimension search of T0 on a synthetic D lock record (R-650)."""

import copy
import json
from pathlib import Path

import pytest
import yaml

from capsprom.data.loading import sha256_file
from capsprom.dimension_readout import (
    _job_dir,
    degenerate_search,
    load_dimension_readout,
    prepare_plan,
    reading,
    run_unit,
)
from capsprom.efficient_local import load_efficient_study

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "efficient_capsprom_dimension_readout_v1.yaml"
STUDY = ROOT / "configs" / "efficient_capsprom_dimension_study_v1.yaml"
RELEASE = ROOT / "configs" / "efficient_capsprom_dimension_study_v1_search_release_v1.yaml"
E_RECORD = ROOT / "manifests" / "provenance" / "efficient_capsprom_local_study_v1_locks" / "locks.json"
# small: the E lock at d_out 16 (identical, R5); medium: smaller dimensions; large: the largest
D_DIMS = {"small": (None, 16), "medium": (6, 8), "large": (16, 32)}


def _synthetic(tmp_path: Path, *, training_open: bool = False) -> Path:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    record = json.loads(E_RECORD.read_text(encoding="utf-8"))
    space = load_efficient_study(STUDY, ROOT).space()
    record.update(study_contract=STUDY.relative_to(ROOT).as_posix(), study_contract_sha256=sha256_file(STUDY),
                  search_release_sha256=sha256_file(RELEASE))
    for number, entry in enumerate(config["design"]["datasets"], start=3):
        lock = record["datasets"][entry["dataset_id"]]
        d_in, d_out = D_DIMS[entry["size_class"]]
        lock["config"] = {**lock["config"], "primary_dim": d_in or lock["config"]["primary_dim"], "output_dim": d_out}
        lock["trial"], lock["parameters"] = number, space.parameter_count(lock["config"])
        entry["lock_trial_D"] = number
        config["parameter_counts"][entry["dataset_id"]]["D"] = lock["parameters"]
    path = tmp_path / "locks.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    config["inputs"].update(lock_record=str(path), lock_record_sha256=sha256_file(path))
    config["execution_gates"]["training_enabled"] = training_open
    out = tmp_path / CONFIG.name
    out.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return out


def _files(readout) -> dict:
    return {d: {"train_path": f"{d}.csv", "fold_manifest": f"{d}.folds.csv"} for d in readout.locks}


def test_a_contract_without_the_d_lock_record_is_refused(tmp_path: Path) -> None:
    config = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    config["inputs"]["lock_record_sha256"] = None
    path = tmp_path / CONFIG.name
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="D lock record is pending"):
        load_dimension_readout(path, ROOT)


def test_the_contract_loads_the_returned_d_locks() -> None:
    readout = load_dimension_readout(CONFIG, ROOT)
    assert all(readout.arms_of(d) == ("D", "E") for d in readout.locks)
    assert [readout.locks[d]["D"]["output_dim"] for d in readout.locks] == [32, 16, 8]


def test_the_synthetic_record_loads_and_an_identical_lock_runs_e_only(tmp_path: Path) -> None:
    readout = load_dimension_readout(_synthetic(tmp_path), ROOT)
    small, medium, large = readout.locks

    assert readout.arms_of(small) == ("E",) and readout.arms_of(medium) == readout.arms_of(large) == ("D", "E")
    assert readout.locks[medium]["D"]["output_dim"] == 8 and "output_dim" not in readout.locks[medium]["E"]
    plan = prepare_plan(readout, _files(readout), tmp_path / "out")
    assert len(plan["units"]) == (1 + 2 + 2) * 3
    assert [d["identical"] for d in plan["datasets"]] == [True, False, False]
    with pytest.raises(FileExistsError):
        prepare_plan(readout, _files(readout), tmp_path / "out")
    with pytest.raises(ValueError, match="blocked by the contract"):
        readout.gate(None)


def test_a_count_that_differs_from_the_record_is_refused(tmp_path: Path) -> None:
    path = _synthetic(tmp_path)
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    dataset = config["design"]["datasets"][1]["dataset_id"]
    config["parameter_counts"][dataset]["D"] += 1
    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="differs from the readout contract"):
        load_dimension_readout(path, ROOT)


def _scored(plan: dict, scores: dict) -> dict:
    plan = copy.deepcopy(plan)
    for unit in plan["units"]:
        value = scores[(unit["dataset_id"], unit["arm"], unit["seed"])]
        for fold, job in enumerate(unit["jobs"].values()):
            job.update(status="completed", best_validation_mcc=value[fold] if isinstance(value, list) else value)
    return plan


def test_the_readings_reproduction_and_degenerate_fits(tmp_path: Path) -> None:
    readout = load_dimension_readout(_synthetic(tmp_path), ROOT)
    small, medium, large = readout.locks
    plan = prepare_plan(readout, _files(readout), tmp_path / "out")
    scores = {}
    for seed in (42, 43, 44):
        scores[(small, "E", seed)] = 0.6
        scores[(medium, "E", seed)], scores[(medium, "D", seed)] = 0.6, 0.595  # within delta
        scores[(large, "E", seed)] = 0.6
        scores[(large, "D", seed)] = [0.0, 0.6, 0.6, 0.6, 0.6] if seed == 42 else 0.6  # one degenerate fold at seed 42
    result = reading(_scored(plan, scores), readout)
    primary, late = result["primary"]["datasets"], result["sensitivity_seeds_43_44"]["datasets"]
    counts = readout.config["parameter_counts"]

    assert primary[small] == {"identical": True, "median_difference": 0.0, "parsimony": False}
    assert primary[medium]["median_difference"] == pytest.approx(-0.005)
    assert primary[medium]["parsimony"] is (counts[medium]["D"] < counts[medium]["E"]) is True
    assert primary[large]["median_difference"] == pytest.approx(0.0) and primary[large]["parsimony"] is False
    assert result["primary"]["screen_summary"] == "exploratory_null"  # one parsimonious dataset of three
    assert late[large]["median_difference"] == pytest.approx(0.0)
    refit = result["degenerate_fits"]["refit"]
    assert refit[large]["D"] == {"fits": 15, "rate": pytest.approx(1 / 15)} and refit[large]["E"]["rate"] == 0.0
    assert set(result["seed_42_reproduction_max_abs_difference"]) == {"D", "E"}
    assert result["degenerate_fits"]["search"] == {}  # no search ledger in the repository


def test_the_screen_is_positive_with_two_parsimonious_datasets_and_incomplete_until_every_seed(tmp_path: Path) -> None:
    readout = load_dimension_readout(_synthetic(tmp_path), ROOT)
    small, medium, large = readout.locks
    plan = prepare_plan(readout, _files(readout), tmp_path / "out")
    readout.config["parameter_counts"][large]["D"] = readout.config["parameter_counts"][large]["E"] - 1
    scores = {(d, arm, s): 0.6 for d in readout.locks for arm in ("D", "E") for s in (42, 43, 44)}
    assert reading(_scored(plan, scores), readout)["primary"]["screen_summary"] == "positive"
    scores[(medium, "D", 43)] = 0.5  # median of (0, -0.1, 0) stays 0
    assert reading(_scored(plan, scores), readout)["primary"]["screen_summary"] == "positive"
    scores[(medium, "D", 42)] = 0.5  # median -0.1, below delta
    assert reading(_scored(plan, scores), readout)["primary"]["screen_summary"] == "exploratory_null"
    assert reading(plan, readout)["primary"]["screen_summary"] == "incomplete"


def test_degenerate_search_rates_per_cell() -> None:
    ledger = {"trials": [
        {"config": {"primary_dim": 4, "output_dim": 32}, "fold_scores": {"x": {"0": 0.0, "1": 0.6}}},
        {"config": {"primary_dim": 4, "output_dim": 32}, "fold_scores": {"x": {"0": 0.7}}},
        {"config": {"primary_dim": 8, "output_dim": 16}, "fold_scores": {}},
    ]}  # fmt: skip
    assert degenerate_search(ledger) == {"i4-o32": {"fits": 3, "rate": pytest.approx(1 / 3)},
                                         "i8-o16": {"fits": 0, "rate": None}}


class _Fit:
    """Writes a result per fold where the real fit would, and records the configs it was given."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir, self.configs = output_dir, []

    def __call__(self, config, dataset, fold):
        self.configs.append(dict(config))
        path = _job_dir(self, config, dataset, fold)
        path.mkdir(parents=True)
        (path / "result.json").write_text(json.dumps({"best_epoch": 3, "best_validation_mcc": 0.5,
                                                      "epochs_completed": 18}), encoding="utf-8")


def test_a_unit_trains_its_arm_lock_with_its_output_dim_and_resumes(tmp_path: Path) -> None:
    readout = load_dimension_readout(_synthetic(tmp_path, training_open=True), ROOT)
    medium = list(readout.locks)[1]
    out = tmp_path / "out"
    prepare_plan(readout, _files(readout), out)
    fits = []

    def factory(contract, root, plan, unit, output_dir, **_):
        fits.append(_Fit(output_dir / "units" / unit["key"]))
        return fits[-1]

    unit = run_unit(readout, ROOT, out, f"{medium}--D--s43", fit_factory=factory)
    assert all(job["status"] == "completed" for job in unit["jobs"].values())
    assert {c["output_dim"] for c in fits[0].configs} == {8} and {c["pilot_seed"] for c in fits[0].configs} == {43}
    run_unit(readout, ROOT, out, f"{medium}--D--s43", fit_factory=factory)
    assert fits[1].configs == []  # every fold completed, nothing rerun
