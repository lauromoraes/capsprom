"""GPU cost of the TPE search of the local G3 study against its random start-up (R-335).

Descriptive and post hoc, never used to choose anything. For each of the 36 studies of
configs/capsprom_g3_local_study_v1.yaml it reads the returned ledger and the MLflow store of
the search, then reports:

- the GPU time of the search, of its S random start-up trials (trials 0 to S-1, never
  pruned), and the time pruning saved (missing fits times the mean fit time);
- the stage-3 time (inner folds and final fits of configs/capsprom_g3_local_final_v1.yaml);
- the rule-B lock (M-17, delta 0.01) of the full study and the counterfactual lock that
  rule B would give on the start-up trials alone, with the search time spent until the lock
  and the best trial had finished.

Fit time is end_time - start_time of the MLflow run whose `capsprom.fit_key` tag is
"<config key>/<dataset>/fold-<k>". Runs longer than --max-fit-seconds are taken as wall
time of an interrupted run, not as fit time, and are imputed like missing runs: with the
mean fit time of the same study. Every score is an inner-validation MCC; nothing here reads
a test partition, and inner MCC favors the larger search (the maximum over more trials is
more optimistic).
"""

from __future__ import annotations

import argparse
import copy
import json
import sqlite3
import statistics
from pathlib import Path

import yaml

from capsprom.recon_global import config_key
from capsprom.search import select_lock

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOTS = ROOT / "outputs/remote_snapshots"
STUDY = ROOT / "configs/capsprom_g3_local_study_v1.yaml"
LOCKS = ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json"
DELTA = 0.01


def run_seconds(database: Path, *, by_tag: str | None) -> dict[str, float]:
    """Seconds per finished MLflow run, keyed by run id or by the value of tag `by_tag`."""
    with sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True) as connection:
        if by_tag is None:
            rows = connection.execute("select run_uuid, start_time, end_time from runs where end_time is not null")
        else:
            rows = connection.execute(
                "select t.value, r.start_time, r.end_time from runs r join tags t on t.run_uuid = r.run_uuid"
                " and t.key = ? where r.end_time is not null",
                (by_tag,),
            )
        return {key: (end - start) / 1000 for key, start, end in rows}


def trial_times(ledger: dict, dataset: str, fit_seconds: dict[str, float], cap: float) -> list[dict]:
    """Seconds and fit counts per trial, imputing missing or capped fits with the study mean."""
    trials, known = [], []
    for trial in ledger["trials"]:
        folds = trial["fold_scores"].get(dataset, {})
        seconds = [fit_seconds.get(f"{config_key(trial['config'])}/{dataset}/fold-{fold}") for fold in folds]
        measured = [s for s in seconds if s is not None and s <= cap]
        known += measured
        trials.append({"number": trial["number"], "state": trial["state"], "value": trial["value"],
                       "parameters": trial["parameters"], "fits": len(folds), "seconds": sum(measured),
                       "imputed": len(folds) - len(measured)})  # fmt: skip
    mean = statistics.fmean(known)
    for trial in trials:
        trial["seconds"] += trial["imputed"] * mean
    return trials


def analyze_study(ledger: dict, dataset: str, fit_seconds: dict[str, float], *, startup: int, folds: int,
                  trials_k: int, cap: float) -> dict:  # fmt: skip
    trials = trial_times(ledger, dataset, fit_seconds, cap)
    lock = select_lock(ledger, DELTA)
    early = copy.deepcopy(ledger)
    early["trials"] = [t for t in ledger["trials"] if t["number"] < startup]
    random_lock = select_lock(early, DELTA)
    measured = [t["seconds"] / t["fits"] for t in trials if t["fits"] and not t["imputed"]]
    elapsed, finished = 0.0, {}
    for trial in trials:
        elapsed += trial["seconds"]
        finished[trial["number"]] = elapsed
    completed = [t for t in trials if t["state"] == "completed"]
    fits = sum(t["fits"] for t in trials)
    return {
        "search_seconds": elapsed,
        "startup_seconds": sum(t["seconds"] for t in trials if t["number"] < startup),
        "fits": fits,
        "imputed_fits": sum(t["imputed"] for t in trials),
        "pruning_saved_seconds": (trials_k * folds - fits) * statistics.fmean(measured),
        "lock": {k: lock[k] for k in ("trial", "value", "parameters", "best_trial", "best_value")},
        "random_lock": {k: random_lock[k] for k in ("trial", "value", "parameters", "best_value")},
        "seconds_until_lock": finished[lock["trial"]],
        "seconds_until_best": finished[lock["best_trial"]],
        "median_completed_value": {
            "startup": statistics.median(t["value"] for t in completed if t["number"] < startup),
            "tpe": statistics.median(t["value"] for t in completed if t["number"] >= startup),
        },
    }


def stage3_seconds(plan: dict, run_seconds_by_id: dict[str, float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for job in plan["jobs"]:
        out[job["dataset"]] = out.get(job["dataset"], 0.0) + run_seconds_by_id.get(job.get("run_id"), 0.0)
    return out


def summarize(studies: dict[str, dict], stage3: dict[str, float], startup_trials: int) -> dict:
    hours = lambda seconds: round(seconds / 3600, 2)  # noqa: E731
    search = sum(s["search_seconds"] for s in studies.values())
    startup = sum(s["startup_seconds"] for s in studies.values())
    saved = sum(s["pruning_saved_seconds"] for s in studies.values())
    final = sum(stage3[d] for d in studies)
    gains = [s["lock"]["value"] - s["random_lock"]["value"] for s in studies.values()]
    return {
        "gpu_hours": {
            "no_search_stage3_only": hours(final),
            "startup_trials_then_rule_b": hours(startup + final),
            "full_tpe_as_run": hours(search + final),
            "full_tpe_without_pruning_estimated": hours(search + saved + final),
            "search": hours(search),
            "startup_trials": hours(startup),
            "pruning_saved": hours(saved),
            "search_until_lock": hours(sum(s["seconds_until_lock"] for s in studies.values())),
            "search_until_best": hours(sum(s["seconds_until_best"] for s in studies.values())),
        },
        "fits": sum(s["fits"] for s in studies.values()),
        "imputed_fits": sum(s["imputed_fits"] for s in studies.values()),
        "lock_value_gain_tpe_minus_startup": {
            "median": statistics.median(gains), "min": min(gains), "max": max(gains),
            "above_delta": sorted(d for d, s in studies.items() if s["lock"]["value"] - s["random_lock"]["value"] > DELTA),
        },  # fmt: skip
        "same_lock": sum(s["lock"]["trial"] == s["random_lock"]["trial"] for s in studies.values()),
        "lock_in_startup": sum(s["lock"]["trial"] < startup_trials for s in studies.values()),
        "best_in_startup": sum(s["lock"]["best_trial"] < startup_trials for s in studies.values()),
        "median_of_study_medians": {
            arm: statistics.median(s["median_completed_value"][arm] for s in studies.values()) for arm in ("startup", "tpe")
        },
        "lock_parameter_ratio_tpe_over_startup_median": statistics.median(
            s["lock"]["parameters"] / s["random_lock"]["parameters"] for s in studies.values()
        ),
        "studies_until_lock_fraction_median": statistics.median(
            s["seconds_until_lock"] / s["search_seconds"] for s in studies.values()
        ),
    }


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, default=SNAPSHOTS)
    parser.add_argument("--max-fit-seconds", type=float, default=3600.0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    search = yaml.safe_load(STUDY.read_text(encoding="utf-8"))["search"]
    study_dir = args.snapshots / "capsprom_g3_local_study_v1"
    final_dir = args.snapshots / "capsprom_g3_local_final_v1/final_fits"
    fit_seconds = run_seconds(study_dir / "mlflow.db", by_tag="capsprom.fit_key")
    datasets = list(json.loads(LOCKS.read_text(encoding="utf-8"))["datasets"])
    studies = {
        dataset: analyze_study(
            json.loads((study_dir / "search" / dataset / "ledger.json").read_text(encoding="utf-8")), dataset,
            fit_seconds, startup=search["startup_trials_s"], folds=5, trials_k=search["trials_k"],
            cap=args.max_fit_seconds,
        )
        for dataset in datasets
    }  # fmt: skip
    plan = json.loads((final_dir / "plan_state.json").read_text(encoding="utf-8"))
    stage3 = stage3_seconds(plan, run_seconds(final_dir / "mlflow.db", by_tag=None))
    for dataset, study in studies.items():
        study["stage3_seconds"] = stage3[dataset]
    result = {"summary": summarize(studies, stage3, search["startup_trials_s"]), "studies": studies}
    text = json.dumps(result, indent=1)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))
    return result


if __name__ == "__main__":
    main()
