"""Positional-feature pilot for the classical baselines (PF, stage 1 on the recon pilot trio).

Contract `configs/positional_classical_features_pilot_v1.yaml`; design in
`specs/positional_classical_features_pilot_proposal.md`.

- **grid** (gate `trio_grid_enabled`): the G0 grid of logistic regression and XGBoost for every
  feature arm, on the five inner folds of every dataset under `orig-common-v1` and `recon`.
  The ledger is rewritten atomically after each fold fit. A model trained on `orig-common-v1`
  without fold k also scores fold k of `recon` (reading P4).
- **report**: the predeclared readings of a complete ledger. The configuration read on fold k
  is the best one on the other four folds. Nothing is read unless the arm with the G0 features
  reproduces the G0 ledgers exactly.

Only training files and fold manifests are opened, each checked by hash. Test files never are.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from .data.loading import sha256_file
from .g0_grid import (
    FAMILIES,
    SELECTION_SEED,
    GridConfig,
    _environment,
    _load,
    _log,
    _threads,
    _timed_fit,
    decide,
    grid_configurations,
    make_estimator,
)
from .state import write_json_atomic

ORIG, RECON = "orig-common-v1", "recon"
GATE = "trio_grid_enabled"
FOLDS = range(5)


@dataclass(frozen=True)
class Panel:
    sequences: tuple[str, ...]
    labels: np.ndarray
    folds: np.ndarray


@dataclass(frozen=True)
class Pilot:
    contract_sha256: str
    datasets: Mapping[str, Mapping[str, Mapping[str, str]]]  # dataset -> condition -> files and hashes
    arms: Mapping[str, Mapping[str, Any]]  # arm -> features block of the contract
    reference_arm: str
    contrasts: tuple[tuple[str, str, str], ...]  # reading, arm, baseline arm
    delta: float
    minimum_gap: float
    configs: tuple[GridConfig, ...]
    fixed: Mapping[str, Mapping[str, Any]]
    output_root: Path
    root: Path
    rule: str = "trio"  # "trio" (stage 1) or "clusters" (stage 2)
    clusters: Mapping[str, str] = field(default_factory=dict)  # dataset -> dependency cluster
    scopes: Mapping[str, str] = field(default_factory=dict)  # dataset -> primary or sensitivity
    uncertainty: Mapping[str, Any] = field(default_factory=dict)  # the cluster bootstrap settings
    sequence_length: int = 81
    tracking_uri: str | None = None
    experiment_name: str = "positional-classical-features-pilot-v1"
    _cache: dict = field(default_factory=dict, compare=False, repr=False)

    @property
    def ledger_path(self) -> Path:
        return self.output_root / "grid" / "ledger.json"


def load_pilot(contract_path: Path, root: Path, *, output_root: Path | None = None,
               tracking_uri: str | None = None) -> Pilot:  # fmt: skip
    """Load the contract and check its pins; each data file is checked when it is read."""

    contract = _load(contract_path)
    records = {}
    for name, pin in contract["inherits"].items():
        if sha256_file(root / pin["path"]) != pin["sha256"]:
            raise ValueError(f"inherited file hash differs from the pilot contract: {pin['path']}")
    for condition, spec in contract["conditions"].items():
        records[condition] = json.loads(
            (root / contract["inherits"][spec["materialization_record"]]["path"]).read_text(encoding="utf-8")
        )["datasets"]
    datasets: dict[str, dict[str, dict[str, str]]] = {}
    for entry in contract["datasets"]:
        datasets[entry["name"]] = {}
        for condition, spec in contract["conditions"].items():
            identity = entry["identities"][condition]
            record = records[condition][identity]
            folder = f"{spec['materialized_root']}/{identity}"
            datasets[entry["name"]][condition] = {
                "identity": identity,
                "train_path": f"{folder}/{record['train']['file']}",
                "train_sha256": record["train"]["sha256"],
                "fold_manifest": f"{folder}/{record['fold_manifest']['file']}",
                "fold_manifest_sha256": record["fold_manifest"]["sha256"],
            }
    models, readings, execution = contract["models"], contract["readings"], contract["execution"]
    return Pilot(
        contract_sha256=sha256_file(contract_path),
        datasets=datasets,
        arms={name: arm["features"] for name, arm in contract["arms"].items()},
        reference_arm=readings["reference_arm"],
        contrasts=tuple((c["reading"], c["arm"], c["baseline"]) for c in readings["contrasts"]),
        delta=float(readings["delta"]),
        minimum_gap=float(readings["minimum_gap"]),
        configs=tuple(grid_configurations(models)),
        fixed={family: dict(models[family]["fixed"]) for family in FAMILIES},
        output_root=output_root or Path(execution["output_root"]),
        root=root,
        rule="clusters" if readings.get("rule") == "clusters" else "trio",  # v1 states its rule in prose
        clusters={e["name"]: e["cluster"] for e in contract["datasets"] if "cluster" in e},
        scopes={e["name"]: e.get("scope", "primary") for e in contract["datasets"]},
        uncertainty=dict(readings.get("uncertainty", {})),
        tracking_uri=tracking_uri or execution["tracking_uri"],
        experiment_name=contract["study"]["name"],
    )


def gate(contract_path: Path, release_path: Path | None) -> str | None:
    """None if the contract opens the grid; else the hash of a release that opens it alone."""

    from .recon_global import _gate

    contract = _load(contract_path)
    key = contract["execution"].get("gate", GATE)
    return _gate(contract, key, release_path, "pilot_contract_sha256", sha256_file(contract_path))


def _panel(pilot: Pilot, dataset: str, condition: str) -> Panel:
    """Sequences, labels, and folds in the row order of the G0 grid; files checked by hash first."""

    key = ("panel", dataset, condition)
    if key in pilot._cache:
        return pilot._cache[key]
    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset

    files = pilot.datasets[dataset][condition]
    for path, digest in (("train_path", "train_sha256"), ("fold_manifest", "fold_manifest_sha256")):
        if sha256_file(pilot.root / files[path]) != files[digest]:
            raise ValueError(f"{files[path]} differs from its materialization record")
    train = pilot.root / files["train_path"]
    config = DataConfig(train_csv=train, test_csv=train, sequence_column="sequence", label_column="label",
                        sequence_length=pilot.sequence_length, alphabet=("A", "C", "G", "T"),
                        max_train_samples=None, max_test_samples=None, random_seed=SELECTION_SEED)  # fmt: skip
    split = read_dataset(train, config, max_samples=None)
    assignments = _read_fold_assignments(pilot.root / files["fold_manifest"])
    pilot._cache[key] = Panel(
        tuple(split.sequences),
        np.asarray(split.labels),
        np.asarray([assignments[row_id] for row_id in split.row_ids]),
    )
    return pilot._cache[key]


def _features(pilot: Pilot, dataset: str, condition: str, arm: str) -> np.ndarray:
    key = ("features", dataset, condition, arm)
    if key not in pilot._cache:
        from .features import build_feature_set, feature_spec_from_mapping
        from .runner import encode_sequences_batched

        builder = build_feature_set(feature_spec_from_mapping(pilot.arms[arm]))
        pilot._cache[key] = encode_sequences_batched(_panel(pilot, dataset, condition).sequences, builder)
    return pilot._cache[key]


def shared_rows(orig: Panel, recon: Panel) -> np.ndarray:
    """Mask of the `orig-common-v1` rows kept for P4: every negative and the `recon` positives.

    Raises unless each `recon` positive keeps its `orig-common-v1` fold and no `recon` sequence
    of fold k occurs among the `orig-common-v1` rows of another fold (the training rows of P4).
    """

    fold_of: dict[str, set[int]] = {}
    for sequence, fold in zip(orig.sequences, orig.folds):
        fold_of.setdefault(sequence, set()).add(int(fold))
    positive_fold = {s: int(f) for s, y, f in zip(orig.sequences, orig.labels, orig.folds) if y == 1}
    recon_positives = set()
    for sequence, label, fold in zip(recon.sequences, recon.labels, recon.folds):
        if label == 1:
            recon_positives.add(sequence)
            if positive_fold.get(sequence) != int(fold):
                raise ValueError("a recon positive is missing from orig-common-v1 or sits in another fold")
        if fold_of.get(sequence, {int(fold)}) != {int(fold)}:
            raise ValueError("a recon sequence occurs in an orig-common-v1 training row of P4")
    return np.asarray([y == 0 or s in recon_positives for s, y in zip(orig.sequences, orig.labels)])


def _auroc(labels: np.ndarray, scores: np.ndarray) -> float:
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(labels, scores))


def _new_ledger(pilot: Pilot, release_sha256: str | None) -> dict[str, Any]:
    trials = [{"dataset": d, "condition": c, "arm": a, "config": g.key, "family": g.family,
               "params": dict(g.params), "index": g.index, "folds": {}, "status": "pending"}
              for d, conditions in pilot.datasets.items() for c in conditions for a in pilot.arms
              for g in pilot.configs]  # fmt: skip
    return {
        "contract_sha256": pilot.contract_sha256,
        "release_sha256": release_sha256,
        "selection_seed": SELECTION_SEED,
        "datasets": pilot.datasets,
        "test_partitions_read": False,
        "fits_completed": 0,
        "trials": trials,
    }


def read_ledger(pilot: Pilot) -> dict[str, Any]:
    ledger = json.loads(pilot.ledger_path.read_text(encoding="utf-8"))
    if ledger["contract_sha256"] != pilot.contract_sha256:
        raise ValueError(f"{pilot.ledger_path} belongs to another pilot contract")
    return ledger


def run_grid(pilot: Pilot, *, release_sha256: str | None = None, max_fits: int | None = None) -> dict[str, Any]:
    """Run the pending fold fits in ledger order; stop after `max_fits` fits or on a failure."""

    from sklearn.metrics import matthews_corrcoef

    if pilot.ledger_path.exists():
        ledger = read_ledger(pilot)
    else:
        ledger = _new_ledger(pilot, release_sha256)
        write_json_atomic(pilot.ledger_path, ledger)
    by_key = {c.key: c for c in pilot.configs}
    shared = {}
    for d in pilot.datasets:  # the P4 separation of every dataset is checked before the first fit
        shared[d] = shared_rows(_panel(pilot, d, ORIG), _panel(pilot, d, RECON))
        pilot._cache.clear()  # the encoded arms of 36 datasets do not fit in memory at once
    done, loaded = 0, None
    for trial in ledger["trials"]:
        if trial["status"] == "completed":
            continue
        dataset, condition, arm = trial["dataset"], trial["condition"], trial["arm"]
        if dataset != loaded:
            pilot._cache.clear()
            loaded = dataset
        panel, x = _panel(pilot, dataset, condition), _features(pilot, dataset, condition, arm)
        config = by_key[trial["config"]]
        for fold in FOLDS:
            if str(fold) in trial["folds"]:
                continue
            if max_fits is not None and done >= max_fits:
                return ledger
            held = panel.folds == fold
            estimator = make_estimator(config.family, config.params, pilot.fixed[config.family], SELECTION_SEED)
            try:
                cost = _timed_fit(estimator, x[~held], panel.labels[~held])
                scores = estimator.predict_proba(x[held])[:, 1]
                result = {"mcc": float(matthews_corrcoef(panel.labels[held], decide(scores))),
                          "auroc": _auroc(panel.labels[held], scores)}  # fmt: skip
                if condition == ORIG:
                    keep = shared[dataset][held]
                    other = _panel(pilot, dataset, RECON)
                    rows = other.folds == fold
                    moved = estimator.predict_proba(_features(pilot, dataset, RECON, arm)[rows])[:, 1]
                    result["auroc_shared"] = _auroc(panel.labels[held][keep], scores[keep])
                    result["auroc_recon"] = _auroc(other.labels[rows], moved)
            except Exception as error:
                trial["status"], trial["error"] = "failed", repr(error)
                write_json_atomic(pilot.ledger_path, ledger)
                raise
            trial["folds"][str(fold)] = {
                **result, "threads": _threads(config.family, pilot.fixed[config.family]), **cost,
            }  # fmt: skip
            ledger["fits_completed"] += 1
            done += 1
            if len(trial["folds"]) == len(FOLDS):
                trial.pop("error", None)
                trial["status"] = "completed"
                trial["environment"] = _environment()
                trial["run_id"] = _log_trial(pilot, trial, release_sha256)
            write_json_atomic(pilot.ledger_path, ledger)
    return ledger


def _log_trial(pilot: Pilot, trial: Mapping[str, Any], release_sha256: str | None) -> str | None:
    names = ("dataset", "condition", "arm", "family")
    params = {**{n: trial[n] for n in names}, **trial["params"], "seed": SELECTION_SEED,
              "contract_sha256": pilot.contract_sha256, "release_sha256": release_sha256,
              "train_sha256": pilot.datasets[trial["dataset"]][trial["condition"]]["train_sha256"],
              **trial["environment"]}  # fmt: skip
    metrics = {f"{name}_fold_{k}": value for k, fold in trial["folds"].items()
               for name, value in fold.items() if name != "threads"}  # fmt: skip
    key = "--".join([*(trial[n] for n in names[:3]), trial["config"]])
    return _log(pilot, key, "grid_trial", params, metrics)  # type: ignore[arg-type]  # reads only the tracking fields


def check_reference(pilot: Pilot, ledger: Mapping[str, Any], references: Mapping[str, Mapping[str, Any]]) -> int:
    """The G0-feature arm on `orig-common-v1` must reproduce the G0 fold MCCs exactly.

    `references` maps each family to its G0 ledger. Returns the number of trials compared.
    A grid wider than the G0 one holds configurations the G0 grid never ran: those are skipped,
    and every G0 trial of this pilot's own datasets must still be matched, so a wider grid cannot
    pass the check by reproducing less of it. Skipping is only safe while the reference itself is
    whole: a dataset or a family missing from it would otherwise shrink the obligation in silence.
    """

    def key(dataset: str, trial: Mapping[str, Any]) -> tuple:
        return dataset, trial["family"], json.dumps(trial["params"], sort_keys=True)

    identities = {files[ORIG]["identity"] for files in pilot.datasets.values()}
    known = {key(t["dataset"], t): t for family, reference in references.items()
             for t in reference["trials"] if t["family"] == family and t["dataset"] in identities}  # fmt: skip
    covered: dict[tuple[str, str], set[str]] = {}
    for dataset, family, params in known:
        covered.setdefault((dataset, family), set()).add(params)
    families = {c.family for c in pilot.configs}
    if set(covered) != {(d, f) for d in identities for f in families}:
        raise ValueError("the pinned G0 ledgers do not cover every dataset and family of this pilot")
    for family in families:  # the same configurations for every dataset, or the obligation is uneven
        per_dataset = {frozenset(c) for (_, f), c in covered.items() if f == family}
        if len(per_dataset) != 1:
            raise ValueError(f"the pinned G0 ledgers cover {family} unevenly across this pilot's datasets")
    matched = set()
    for trial in ledger["trials"]:
        if trial["arm"] != pilot.reference_arm or trial["condition"] != ORIG:
            continue
        identity = key(pilot.datasets[trial["dataset"]][ORIG]["identity"], trial)
        match = known.get(identity)
        if match is None:  # a configuration outside the G0 grid; the reading uses it, the check cannot
            continue
        mine = {k: v["mcc"] for k, v in trial["folds"].items()}
        if mine != {k: v["mcc"] for k, v in match["folds"].items()}:
            raise ValueError(f"{trial['dataset']} {trial['config']} does not reproduce the G0 fold MCCs")
        matched.add(identity)
    if len(matched) != len(known):
        raise ValueError(f"the grid covers {len(matched)} of the {len(known)} G0 reference trials")
    return len(matched)


def cross_fitted(trials: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Per fold, the scores of the configuration with the best mean MCC on the other four folds.

    An exact tie goes to the cheaper configuration, then to the grid order.
    """

    picked = []
    for fold in FOLDS:
        def rank(trial: Mapping[str, Any]) -> tuple:
            others = [trial["folds"][str(k)]["mcc"] for k in FOLDS if k != fold]
            config = GridConfig(trial["family"], trial["params"], trial["index"])
            return -float(np.mean(others)), config.cost(), config.index

        best = min(trials, key=rank)
        picked.append({"config": best["config"], **best["folds"][str(fold)]})
    return picked


def pilot_rule(gains: list[float], delta: float) -> bool:
    """At least +delta on two of the three datasets and below -delta on none."""

    return sum(g >= delta for g in gains) >= 2 and min(gains) >= -delta


def cluster_rule(pilot: Pilot, gains: Mapping[str, float]) -> dict[str, Any]:
    """Stage 2: the median gain per dependency cluster, then over the clusters of the primary datasets.

    An arm helps when that median is at least delta and the 95 per cent cluster bootstrap
    interval excludes zero. The sensitivity datasets never enter a cluster median.
    """

    from .statistical_comparison import ClusterPairedEffect, cluster_median_bootstrap_interval

    by_cluster: dict[str, list[tuple[str, float]]] = {}
    for dataset, gain in gains.items():
        if pilot.scopes.get(dataset, "primary") == "primary":
            by_cluster.setdefault(pilot.clusters[dataset], []).append((dataset, gain))
    settings = pilot.uncertainty
    if len(by_cluster) < int(settings.get("minimum_clusters", 10)):
        raise ValueError("fewer dependency clusters than the contract's minimum")
    effects = [
        ClusterPairedEffect(cluster, tuple(sorted(items)), statistics.median(g for _, g in items))
        for cluster, items in sorted(by_cluster.items())
    ]
    summary = cluster_median_bootstrap_interval(
        effects, confidence=float(settings.get("confidence", 0.95)),
        resamples=int(settings.get("resamples", 10_000)), seed=int(settings.get("seed", 20260715)),
    )  # fmt: skip
    sensitivity = [g for d, g in gains.items() if pilot.scopes.get(d) == "sensitivity"]
    return {
        "helps": summary["median_effect"] >= pilot.delta and summary["interval"][0] > 0.0,
        **summary,
        "cluster_medians": {e.dependency_cluster_id: e.median_effect for e in effects},
        "sensitivity_median": statistics.median(sensitivity) if sensitivity else None,
    }


def network_scores(plan: Mapping[str, Any]) -> dict[str, float]:
    """Per identity, the median over seeds of the mean best validation MCC over the five folds."""

    scores: dict[str, dict[int, list[float]]] = {}
    for job in plan["jobs"]:
        if job["stage"] != "inner_fold":
            continue
        if job["status"] != "completed":
            raise ValueError("the network plan holds an unfinished inner-fold job")
        identity = job.get("dataset") or job["dataset_id"]
        scores.setdefault(identity, {}).setdefault(job["seed"], []).append(job["best_validation_mcc"])
    if any(len(folds) != len(FOLDS) for seeds in scores.values() for folds in seeds.values()):
        raise ValueError("the network plan does not hold five folds per seed")
    return {i: statistics.median(float(np.mean(f)) for f in seeds.values()) for i, seeds in scores.items()}


def read_inputs(contract_path: Path, root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """The G0 ledger of each family and the network plans of P5, each checked by hash."""

    inputs = _load(contract_path)["report_inputs"]
    loaded: dict[str, dict[str, Any]] = {}
    for kind in ("g0_ledgers", "networks"):
        loaded[kind] = {}
        for name, pin in inputs[kind].items():
            if sha256_file(root / pin["path"]) != pin["sha256"]:
                raise ValueError(f"report input differs from its pinned hash: {pin['path']}")
            loaded[kind][name] = json.loads((root / pin["path"]).read_text(encoding="utf-8"))
    return loaded["g0_ledgers"], loaded["networks"]


def report(pilot: Pilot, references: Mapping[str, Mapping[str, Any]],
           networks: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:  # fmt: skip
    """The predeclared readings P1 to P5 of a complete grid."""

    ledger = read_ledger(pilot)
    if any(t["status"] != "completed" for t in ledger["trials"]):
        raise ValueError("the grid is not complete")
    compared = check_reference(pilot, ledger, references)
    groups: dict[tuple, list[Mapping[str, Any]]] = {}
    for trial in ledger["trials"]:
        groups.setdefault((trial["family"], trial["condition"], trial["arm"], trial["dataset"]), []).append(trial)
    folds = {key: cross_fitted(trials) for key, trials in groups.items()}

    def mean(key: tuple, name: str) -> float:
        return float(np.mean([f[name] for f in folds[key]]))

    contrasts = []
    for family in FAMILIES:
        for reading, arm, base in pilot.contrasts:
            for condition in (RECON, ORIG):
                per_dataset = {}
                for d in pilot.datasets:
                    high, low = (family, condition, arm, d), (family, condition, base, d)
                    per_dataset[d] = {
                        "mcc_gain": mean(high, "mcc") - mean(low, "mcc"),
                        "mcc_gain_per_fold": [a["mcc"] - b["mcc"] for a, b in zip(folds[high], folds[low])],
                        "auroc_gain": mean(high, "auroc") - mean(low, "auroc"),
                    }
                gains = {d: v["mcc_gain"] for d, v in per_dataset.items()}
                if pilot.rule == "clusters":
                    verdict = cluster_rule(pilot, gains)
                else:
                    verdict = {"helps": pilot_rule(list(gains.values()), pilot.delta)}
                contrasts.append({"reading": reading, "family": family, "condition": condition, "arm": arm,
                                  "baseline": base, **verdict, "rule": pilot.rule,
                                  "datasets": per_dataset})  # fmt: skip
    measured = {name: network_scores(plan) for name, plan in networks.items()}
    transfer, gap = [], []
    for family in FAMILIES:
        for d, conditions in pilot.datasets.items():
            base = mean((family, ORIG, pilot.reference_arm, d), "mcc")
            for arm in pilot.arms:
                key = (family, ORIG, arm, d)
                shared, moved = mean(key, "auroc_shared"), mean(key, "auroc_recon")
                transfer.append({"family": family, "dataset": d, "arm": arm, "auroc_shared": shared,
                                 "auroc_recon": moved, "drop": shared - moved})  # fmt: skip
                if arm == pilot.reference_arm:
                    continue
                for name, scores in measured.items():
                    network = scores[conditions[ORIG]["identity"]]
                    width = network - base
                    share = None if width < pilot.minimum_gap else (mean(key, "mcc") - base) / width
                    gap.append({"family": family, "dataset": d, "arm": arm, "network": name,
                                "network_mcc": network, "gap": width, "share": share})  # fmt: skip
    return {
        "contract_sha256": pilot.contract_sha256,
        "ledger_sha256": sha256_file(pilot.ledger_path),
        "test_partitions_read": False,
        "reference_trials_reproduced": compared,
        "units": {d: {"cluster": pilot.clusters[d], "scope": pilot.scopes[d]} for d in pilot.clusters},
        "scores": [{"family": f, "condition": c, "arm": a, "dataset": d, "mcc": mean((f, c, a, d), "mcc"),
                    "auroc": mean((f, c, a, d), "auroc"), "folds": picked}
                   for (f, c, a, d), picked in folds.items()],
        "contrasts": contrasts,
        "transfer": transfer,
        "gap_share": gap,
        "wall_seconds": sum(f["wall_seconds"] for t in ledger["trials"] for f in t["folds"].values()),
        "cpu_seconds": sum(f["cpu_seconds"] for t in ledger["trials"] for f in t["folds"].values()),
    }  # fmt: skip
