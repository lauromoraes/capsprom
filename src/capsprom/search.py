"""Sequential TPE search over one or several datasets (R-149, R-261, R-263, R-266).

One study samples configurations on the unit cube of a search space. A trial trains its
configuration on inner folds 0 to 4 of every dataset of the study, fold by fold. The
trial score after f folds is the weighted mean, over datasets, of each dataset's mean
inner MCC on those folds. With one dataset of weight 1 this is the local search of the
selection protocol; with several datasets and cluster weights it is the global study of
E15 and E16.

- **Pruning.** Folds are the resource (D5, R-149). A rung closes when its fold is done on
  every dataset. At the rungs before the last, a trial numbered S or later stops if its
  score is below the median score of the earlier trials at that rung.
- **State.** A JSON ledger, rewritten atomically after each fit, is the source of truth.
  On resume, the Optuna study is rebuilt in memory with the same seed, and the ledger's
  trials are replayed in order. Each `ask` must return the recorded point, otherwise the
  run stops, so a resumed study equals an uninterrupted one.
- **Lock.** Rule B of M-17: the completed trial with the fewest parameters within delta
  of the best score, with ties going to the lower trial number.

The fit itself is injected: `fit(config, dataset_id, fold) -> inner MCC`. Test partitions
are never an input of this module.
"""

from __future__ import annotations

import hashlib
import json
import math
import statistics
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping, Protocol, Sequence

from .state import write_json_atomic

LEDGER_VERSION = 1
Fit = Callable[[Mapping[str, Any], str, int], float]


class UnitCubeSpace(Protocol):
    axes: tuple[str, ...]

    @property
    def dimensions(self) -> int: ...

    def decode(self, u: Sequence[float]) -> dict[str, Any]: ...

    def encode(self, config: Mapping[str, Any]) -> list[float]: ...

    def parameter_count(self, config: Mapping[str, Any]) -> int: ...


def cluster_weights(datasets: Sequence[str], clusters: Mapping[str, str]) -> dict[str, float]:
    """Equal weight per cluster, then per dataset inside it (M-18a)."""

    counts = Counter(clusters[dataset] for dataset in datasets)
    return {dataset: 1.0 / len(counts) / counts[clusters[dataset]] for dataset in datasets}


@dataclass(frozen=True)
class SearchSettings:
    datasets: tuple[str, ...]
    weights: Mapping[str, float]
    trials: int = 50
    startup_trials: int = 10
    sampler_seed: int = 42
    folds: int = 5
    rungs: tuple[int, ...] = (2, 4, 5)
    lock_delta: float = 0.01
    starting_configs: tuple[Mapping[str, Any], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if set(self.weights) != set(self.datasets) or len(set(self.datasets)) != len(self.datasets):
            raise ValueError("weights must cover each dataset exactly once")
        if not math.isclose(sum(self.weights.values()), 1.0, abs_tol=1e-12):
            raise ValueError("weights must sum to 1")
        if self.rungs[-1] != self.folds or list(self.rungs) != sorted(set(self.rungs)):
            raise ValueError("rungs must increase and end at the number of folds")
        if len(self.starting_configs) > self.trials:
            raise ValueError("more starting configurations than trials")

    def identity(self, space: UnitCubeSpace) -> str:
        payload = {
            "settings": {**asdict(self), "weights": dict(sorted(self.weights.items()))},
            "space": {"class": type(space).__name__, **asdict(space)},  # type: ignore[call-overload]
        }
        # Absent without the residual stem axis (R-416), so earlier plan identities stay valid.
        if payload["space"].get("stem_residual_blocks") == (0,):
            payload["space"].pop("stem_residual_blocks")
        # Same for the class-capsule axis (R-1062). A space that does not search output_dim keeps
        # the identity it had before the axis existed; EfficientSearchSpace, which carried the
        # field first, is the one exception and its two studies are finished.
        if payload["space"].get("output_dims") == ():
            payload["space"].pop("output_dims")
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=list).encode()
        ).hexdigest()


def trial_score(trial: Mapping[str, Any], settings: SearchSettings, folds: int) -> float:
    total = 0.0
    for dataset in settings.datasets:
        scores = [trial["fold_scores"][dataset][str(fold)] for fold in range(folds)]
        total += settings.weights[dataset] * statistics.fmean(scores)
    return total


def _fold_done(trial: Mapping[str, Any], settings: SearchSettings, fold: int) -> bool:
    return all(str(fold) in trial["fold_scores"].get(dataset, {}) for dataset in settings.datasets)


@contextmanager
def _claimed(path: Path) -> Iterator[None]:
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(f"search is already running: {path}") from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _new_study(settings: SearchSettings, space: UnitCubeSpace):
    import optuna

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    sampler = optuna.samplers.TPESampler(
        seed=settings.sampler_seed, multivariate=True, n_startup_trials=settings.startup_trials
    )
    study = optuna.create_study(direction="maximize", sampler=sampler)
    for config in settings.starting_configs:
        point = space.encode(config)
        if space.decode(point) != dict(config):
            raise ValueError(f"starting configuration is outside the space: {config}")
        study.enqueue_trial({_name(i): value for i, value in enumerate(point)})
    return study


def _name(index: int) -> str:
    return f"u{index:02d}"


def _ask(study, space: UnitCubeSpace):
    trial = study.ask()
    point = [trial.suggest_float(_name(i), 0.0, 1.0) for i in range(space.dimensions)]
    return trial, point


def _finish(study, trial, record: Mapping[str, Any]) -> None:
    import optuna

    state = record["state"]
    if state == "completed":
        study.tell(trial, record["value"])
    elif state == "pruned":
        study.tell(trial, state=optuna.trial.TrialState.PRUNED)
    elif state == "failed":
        study.tell(trial, state=optuna.trial.TrialState.FAIL)


def _replay(study, space: UnitCubeSpace, ledger: Mapping[str, Any]):
    """Re-ask every recorded trial; return the open trial, if any."""

    open_trial = None
    for record in ledger["trials"]:
        trial, point = _ask(study, space)
        if point != record["point"]:
            raise ValueError(
                f"replay diverged at trial {record['number']}; the ledger does not match this study"
            )
        for rung, score in sorted(record["rung_scores"].items(), key=lambda item: int(item[0])):
            trial.report(score, int(rung))
        if record["state"] == "running":
            open_trial = trial
        else:  # the sampler saw a rerun infrastructure failure as failed (R-121 rule 1)
            _finish(study, trial, {**record, "state": record.get("sampler_state", record["state"])})
    return open_trial


def _should_prune(
    ledger: Mapping[str, Any], record: Mapping[str, Any], rung: int, settings: SearchSettings
) -> bool:
    if rung == settings.folds or record["number"] < settings.startup_trials:
        return False
    earlier = [
        item["rung_scores"][str(rung)]
        for item in ledger["trials"]
        if item["number"] < record["number"] and str(rung) in item["rung_scores"]
    ]
    return bool(earlier) and record["rung_scores"][str(rung)] < statistics.median(earlier)


def load_or_create_ledger(
    path: Path, settings: SearchSettings, space: UnitCubeSpace
) -> dict[str, Any]:
    identity = settings.identity(space)
    if path.exists():
        ledger = json.loads(path.read_text(encoding="utf-8"))
        if ledger["identity"] != identity:
            raise ValueError("ledger belongs to different settings or another space")
        return ledger
    ledger = {"version": LEDGER_VERSION, "identity": identity, "trials": [], "fits_completed": 0}
    write_json_atomic(path, ledger)
    return ledger


def run_search(
    settings: SearchSettings,
    space: UnitCubeSpace,
    ledger_path: Path,
    fit: Fit,
    *,
    max_fits: int | None = None,
) -> dict[str, Any]:
    """Advance the study by at most `max_fits` fits (all remaining if None); return the ledger."""

    with _claimed(ledger_path.with_suffix(".lock")):
        ledger = load_or_create_ledger(ledger_path, settings, space)
        study = _new_study(settings, space)
        trial = _replay(study, space, ledger)
        fits = 0
        while True:
            if trial is None:
                if len(ledger["trials"]) >= settings.trials:
                    return ledger
                trial, point = _ask(study, space)
                config = space.decode(point)
                number = len(ledger["trials"])
                try:  # a point no model can be built from, e.g. a non-positive primary-capsule
                    parameters, error = space.parameter_count(config), None  # output length
                except Exception as exc:  # recorded and told to the sampler, never fitted (R-1062)
                    parameters, error = None, f"unbuildable config: {type(exc).__name__}: {exc}"
                ledger["trials"].append(
                    {
                        "number": number,
                        "source": "enqueued"
                        if number < len(settings.starting_configs)
                        else "sampler",
                        "point": point,
                        "config": config,
                        "parameters": parameters,
                        "state": "failed" if error else "running",
                        "fold_scores": {},
                        "rung_scores": {},
                        "value": None,
                        "error": error,
                    }
                )
                write_json_atomic(ledger_path, ledger)
                if error:
                    _finish(study, trial, ledger["trials"][-1])
                    trial = None
                    continue
            record = ledger["trials"][-1]
            for fold in range(settings.folds):
                for dataset in settings.datasets:
                    if str(fold) in record["fold_scores"].get(dataset, {}):
                        continue
                    if max_fits is not None and fits >= max_fits:
                        return ledger
                    try:
                        score = float(fit(record["config"], dataset, fold))
                    except Exception as exc:  # recorded, never retried here (R-121 rule 1)
                        record.update(
                            state="failed",
                            error=f"{dataset} fold {fold}: {type(exc).__name__}: {exc}",
                        )
                        _finish(study, trial, record)
                        write_json_atomic(ledger_path, ledger)
                        break
                    record["fold_scores"].setdefault(dataset, {})[str(fold)] = score
                    ledger["fits_completed"] += 1
                    fits += 1
                    write_json_atomic(ledger_path, ledger)
                if record["state"] == "failed":
                    break
                rung = fold + 1
                if (
                    rung in settings.rungs
                    and str(rung) not in record["rung_scores"]
                    and _fold_done(record, settings, fold)
                ):
                    record["rung_scores"][str(rung)] = trial_score(record, settings, rung)
                    trial.report(record["rung_scores"][str(rung)], rung)
                    if rung == settings.folds:
                        record.update(state="completed", value=record["rung_scores"][str(rung)])
                    elif _should_prune(ledger, record, rung, settings):
                        record["state"] = "pruned"
                    write_json_atomic(ledger_path, ledger)
                    if record["state"] != "running":
                        _finish(study, trial, record)
                        break
            trial = None


def rerun_infrastructure_failure(
    settings: SearchSettings,
    space: UnitCubeSpace,
    ledger_path: Path,
    fit: Fit,
    number: int,
    reason: str,
) -> dict[str, Any]:
    """Rerun the missing fits of one failed trial with its configuration (R-121 rule 1).

    An infrastructure failure (out of memory, I/O, host loss) may be rerun with the same
    configuration and seed, with the reason recorded; it is not a substitution. Only the
    folds the trial lacks are fitted, and rungs and pruning follow the search rules. The
    trial keeps `sampler_state: failed`, so a resumed study replays as the sampler ran.
    A second failure leaves the trial failed with both errors recorded.
    """

    if not reason.strip():
        raise ValueError("an infrastructure rerun needs its reason")
    with _claimed(ledger_path.with_suffix(".lock")):
        ledger = load_or_create_ledger(ledger_path, settings, space)
        if not 0 <= number < len(ledger["trials"]) or ledger["trials"][number]["state"] != "failed":
            raise ValueError(f"trial {number} is not a failed trial of this ledger")
        record = ledger["trials"][number]
        record.setdefault("infrastructure_reruns", []).append({"error": record["error"], "reason": reason})
        record["sampler_state"] = "failed"
        write_json_atomic(ledger_path, ledger)
        state = "running"
        for fold in range(settings.folds):
            for dataset in settings.datasets:
                if str(fold) in record["fold_scores"].get(dataset, {}):
                    continue
                try:
                    score = float(fit(record["config"], dataset, fold))
                except Exception as exc:
                    record["error"] = f"{dataset} fold {fold}: {type(exc).__name__}: {exc}"
                    write_json_atomic(ledger_path, ledger)
                    return ledger
                record["fold_scores"].setdefault(dataset, {})[str(fold)] = score
                ledger["fits_completed"] += 1
                write_json_atomic(ledger_path, ledger)
            rung = fold + 1
            if rung in settings.rungs and _fold_done(record, settings, fold):
                if str(rung) not in record["rung_scores"]:
                    record["rung_scores"][str(rung)] = trial_score(record, settings, rung)
                if rung == settings.folds:
                    state = "completed"
                elif _should_prune(ledger, record, rung, settings):
                    state = "pruned"
                if state != "running":
                    break
        record.update(
            state=state,
            value=record["rung_scores"][str(settings.folds)] if state == "completed" else None,
            error=None,
        )
        write_json_atomic(ledger_path, ledger)
        return ledger


def select_lock(ledger: Mapping[str, Any], delta: float) -> dict[str, Any]:
    """Rule B of M-17 over completed trials."""

    completed = [item for item in ledger["trials"] if item["state"] == "completed"]
    if not completed:
        raise ValueError("no completed trial to lock")
    best = max(completed, key=lambda item: (item["value"], -item["number"]))
    eligible = [item for item in completed if item["value"] >= best["value"] - delta]
    lock = min(eligible, key=lambda item: (item["parameters"], item["number"]))
    ranked = sorted(completed, key=lambda item: (-item["value"], item["number"]))
    return {
        "trial": lock["number"],
        "config": lock["config"],
        "value": lock["value"],
        "parameters": lock["parameters"],
        "rank": ranked.index(lock) + 1,
        "best_trial": best["number"],
        "best_value": best["value"],
        "best_parameters": best["parameters"],
        "eligible_trials": sorted(item["number"] for item in eligible),
    }


def dataset_regret(
    ledger: Mapping[str, Any], settings: SearchSettings, trial_number: int
) -> dict[str, float]:
    """Best five-fold dataset score seen in the study minus the trial's, per dataset (M-18b)."""

    def score(item: Mapping[str, Any], dataset: str) -> float:
        return statistics.fmean(
            item["fold_scores"][dataset][str(fold)] for fold in range(settings.folds)
        )

    completed = [item for item in ledger["trials"] if item["state"] == "completed"]
    target = next(item for item in completed if item["number"] == trial_number)
    return {
        dataset: max(score(item, dataset) for item in completed) - score(target, dataset)
        for dataset in settings.datasets
    }
