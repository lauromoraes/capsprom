"""Confirmatory contrasts of evaluation protocol v6 on returned test reports.

Contract: configs/confirmatory_contrasts_v1.yaml. Each contrast pairs, per primary dataset and run
seed, the strategy-A test MCC of model A with that of model B (a deterministic model B, the
logistic regression of G0, is subtracted from every seed of A, protocol v6
`deterministic_baseline_pairing`). The dataset effect is the median over seeds, the cluster
effect the median over the cluster's datasets, and the two-sided Wilcoxon signed-rank test over
the clusters is read at the contrast's declared level (Holm or Bonferroni of its family, R-849,
R-850). Inference only on test scores already computed; nothing is selected from it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.common_training import materialized_dataset_id
from .data.loading import sha256_file
from .recon_global import check_release
from .statistical_comparison import (
    PairedSeedMcc,
    aggregate_dependency_clusters,
    aggregate_paired_seed_mcc,
    cluster_median_bootstrap_interval,
    summarize_cluster_effects,
)
from .state import write_json_atomic


def _load(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _pinned(root: Path, entry: Mapping[str, str]) -> Path:
    path = root / entry["path"]
    if sha256_file(path) != entry["sha256"]:
        raise ValueError(f"pinned input differs from the contract: {entry['path']}")
    return path


def _seeds(block: Mapping[str, Any]) -> dict[int, float]:
    return {int(seed): float(value["mcc"]) for seed, value in block["seeds"].items()}


def model_scores(contract: Mapping[str, Any], root: Path) -> dict[str, dict[str, dict[int, float]]]:
    """Strategy-A test MCC per model, dataset and seed, read from the pinned reports."""

    inputs = {name: json.loads(_pinned(root, entry).read_text(encoding="utf-8"))
              for name, entry in contract["inputs"].items()}  # fmt: skip
    scores: dict[str, dict[str, dict[int, float]]] = {}
    for model, rule in contract["models"].items():
        per_dataset: dict[str, dict[int, float]] = {}
        if rule["kind"] == "stochastic":
            for name in rule["reports"]:  # later reports override earlier ones (G1 table2 over usual)
                for dataset, entry in inputs[name]["datasets"].items():
                    per_dataset[dataset] = _seeds(entry["strategies"]["A"])
        elif rule["kind"] == "g0_best_member":
            test, grid = inputs[rule["test_report"]], inputs[rule["grid_report"]]
            for dataset, entry in test["datasets"].items():
                family = grid["locks"][dataset]["best_member"]
                per_dataset[dataset] = _seeds(entry["families"][family])
        else:
            raise ValueError(f"unknown model kind {rule['kind']!r}")
        scores[model] = per_dataset
    return scores


def dataset_clusters(contract: Mapping[str, Any], root: Path) -> tuple[dict[str, str], list[str]]:
    """Dependency cluster of each materialized dataset, and the primary datasets in contract order."""

    training = _load(_pinned(root, contract["inherits"]["training_contract"]))
    dependency = _load(_pinned(root, contract["inherits"]["dependency_manifest"]))
    by_id = {e["dataset_id"]: e["dependency_cluster_id"] for e in dependency["datasets"]}
    clusters, primary = {}, []
    for entry in training["data"]["established"]["datasets"]:
        dataset = materialized_dataset_id(training, entry)
        clusters[dataset] = by_id[entry["dataset_id"]]
        if entry["analysis_scope"] == "primary":
            primary.append(dataset)
    return clusters, primary


def contrast(name: str, spec: Mapping[str, Any], scores: Mapping[str, Mapping[str, Mapping[int, float]]],
             clusters: Mapping[str, str], primary: list[str], seeds: list[int],
             uncertainty: Mapping[str, Any]) -> dict[str, Any]:  # fmt: skip
    a, b = scores[spec["model_a"]], scores[spec["model_b"]]
    records = []
    for dataset in primary:
        a_seeds, b_seeds = a[dataset], b[dataset]
        if sorted(a_seeds) != sorted(seeds):
            raise ValueError(f"{spec['model_a']} lacks run seeds on {dataset}")
        single = len(b_seeds) == 1  # a deterministic model B, subtracted from every seed of A
        if not single and sorted(b_seeds) != sorted(seeds):
            raise ValueError(f"{spec['model_b']} lacks run seeds on {dataset}")
        for seed in seeds:
            b_mcc = next(iter(b_seeds.values())) if single else b_seeds[seed]
            records.append(PairedSeedMcc(dataset, clusters[dataset], seed, a_seeds[seed], b_mcc))
    datasets = aggregate_paired_seed_mcc(records, seeds)
    cluster_effects = aggregate_dependency_clusters(datasets)
    summary = summarize_cluster_effects(cluster_effects, int(uncertainty["minimum_clusters"]))
    interval = cluster_median_bootstrap_interval(
        cluster_effects, confidence=float(uncertainty["confidence"]),
        resamples=int(uncertainty["resamples"]), seed=int(uncertainty["seed"]))  # fmt: skip
    alpha = float(spec["alpha"])
    p = summary["wilcoxon_two_sided_p"]
    return {
        "experiment": spec["experiment"], "thesis_experiment": spec["thesis_experiment"],
        "family": spec["family"], "model_a": spec["model_a"], "model_b": spec["model_b"], "alpha": alpha,
        "summary": summary, "cluster_interval": interval["interval"],
        "rejected": bool(p is not None and p < alpha),
        "dataset_effects": {d.dataset_id: d.median_effect for d in datasets},
        "cluster_effects": {c.dependency_cluster_id: c.median_effect for c in cluster_effects},
    }  # fmt: skip


def run(contract_path: Path, root: Path, release: Path | None) -> dict[str, Any]:
    contract = _load(contract_path)
    digest = sha256_file(contract_path)
    gates = contract["execution_gates"]
    if not gates.get("confirmatory_ranking_enabled"):
        if release is None:
            raise ValueError("confirmatory_ranking_enabled is closed in the contract and no release was given")
        check_release(release, "contract_sha256", digest, "confirmatory_ranking_enabled")
    execution = _load(_pinned(root, contract["inherits"]["protocol_execution"]))
    if execution["execution_gates"].get("confirmatory_ranking_enabled") is not True:
        raise ValueError("the protocol execution successor keeps confirmatory ranking closed")
    scores = model_scores(contract, root)
    clusters, primary = dataset_clusters(contract, root)
    seeds = [int(seed) for seed in contract["seeds"]]
    report = {
        "contract_sha256": digest,
        "release_sha256": None if release is None else sha256_file(release),
        "selection_use": "forbidden",
        "primary_datasets": len(primary),
        "clusters": len({clusters[d] for d in primary}),
        "contrasts": {name: contrast(name, spec, scores, clusters, primary, seeds, contract["uncertainty"])
                      for name, spec in contract["contrasts"].items()},  # fmt: skip
    }
    write_json_atomic(root / contract["output"], report)
    return report
