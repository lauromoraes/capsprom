"""Descriptive cost axes of the five models from locked contracts and plan states; no run, no test data.

Three hardware-independent axes per dataset and model: trainable parameters (counted on the built
model), epochs and optimizer updates (from the plan states), and multiply-accumulate operations
per example (capsprom.efficiency_axes, where the counting convention is fixed). The efficiency
family of evaluation protocol v6 (timed runs, peak memory, threads) is not measured here and is
not replaced: this is a descriptive reading beside it. It tests nothing and selects nothing.

Usage: read_efficiency_axes.py INPUTS OUTPUT, run from the repository root. INPUTS holds
  g3/plan_state.json and g3/final/<dataset>/seed-<seed>/state.json   tuned CapsProm
  g2a/plan_state.json                                                matched CNN
  g1/<usual|table2_ecoli|table2_bacillus>/plan_state.json            CNNProm (final stage)
  g0/plan.json                                                       classical baselines
"""

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import yaml

from capsprom.confirmatory_contrasts import dataset_clusters
from capsprom.efficiency_axes import capsprom_macs, layered_cnn_macs
from capsprom.features.builder import build_feature_set_from_mapping, encode_sequences_as_vectors
from capsprom.models.capsprom import CapsProm, CapsPromConfig
from capsprom.models.cnnprom import CnnPromLayered, CnnPromLayeredConfig
from capsprom.models.matched_cnn import matched_cnn

G1_CONTRACTS = {arm: f"configs/g1_local_cnnprom_{arm}_v1.yaml" for arm in ("usual", "table2_ecoli", "table2_bacillus")}
# As in the result tables: each CNNProm collection is read with its published row, the rest with the usual one.
G1_ARM = {"cnnprom-ecoli-sigma70.orig-common-v1": "table2_ecoli", "cnnprom-bacillus-subtilis.orig-common-v1": "table2_bacillus"}


def count(model) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def schedule(plan: dict, batch_size: dict[str, int]) -> dict[str, dict]:
    """Per dataset: final-fit epochs and updates over seeds, inner-fold epochs over seeds and folds."""

    final, folds = defaultdict(list), defaultdict(list)
    for job in plan["jobs"]:
        dataset = job.get("dataset") or job["dataset_id"]
        if job["stage"] == "final_fit":
            if job["status"] != "completed_final_fit_training":
                raise ValueError(f"final fit not completed: {dataset} seed {job['seed']}")
            # the last batch is kept (drop_last=False in neural_training._shuffled_batches)
            updates = job["selected_epoch"] * math.ceil(job["training_rows"] / batch_size[dataset])
            final[dataset].append((job["selected_epoch"], updates, job["training_rows"]))
        elif job["stage"] == "inner_fold":
            if job["status"] != "completed":
                raise ValueError(f"inner fold not completed: {dataset} seed {job['seed']} fold {job['fold']}")
            folds[dataset].append((job["best_epoch"], job["epochs_completed"]))
    result = {}
    for dataset, fits in final.items():
        rows = {f[2] for f in fits}
        if len(fits) != 10 or len(folds[dataset]) != 50 or len(rows) != 1:
            raise ValueError(f"{dataset}: expected 10 final fits and 50 fold fits on one training set")
        result[dataset] = {
            "training_rows": rows.pop(),
            "batch_size": batch_size[dataset],
            "final_fit_epochs_median": statistics.median(f[0] for f in fits),
            "final_fit_updates_median": statistics.median(f[1] for f in fits),
            "final_fit_epochs_by_seed": sorted(f[0] for f in fits),
            "inner_fold_best_epoch_median": statistics.median(f[0] for f in folds[dataset]),
            "inner_fold_epochs_run_median": statistics.median(f[1] for f in folds[dataset]),
            "inner_fold_epochs_run_total": sum(f[1] for f in folds[dataset]),
        }
    return result


def summary(rows: dict[str, dict], keys: tuple[str, ...], chosen: list[str]) -> dict:
    out = {"datasets": len(chosen)}
    for key in keys:
        values = [rows[d][key] for d in chosen if rows[d].get(key) is not None]
        if values:
            out[key] = {"min": min(values), "median": statistics.median(values), "max": max(values)}
    return out


def main(inputs: Path, output: Path) -> None:
    contrasts = yaml.safe_load(Path("configs/confirmatory_contrasts_v2.yaml").read_text(encoding="utf-8"))
    _, primary = dataset_clusters(contrasts, Path.cwd())

    # Tuned CapsProm: the locked capsule block is the same in every seed of a dataset.
    capsule, batch = {}, {}
    for directory in sorted(p for p in (inputs / "g3/final").iterdir() if p.is_dir()):
        contracts = [load(p)["contract"] for p in sorted(directory.glob("seed-*/state.json"))]
        blocks = {json.dumps(c["capsule"], sort_keys=True) for c in contracts}
        sizes = {c["batch_size"] for c in contracts}
        if len(contracts) != 10 or len(blocks) != 1 or len(sizes) != 1:
            raise ValueError(f"{directory.name}: expected 10 seeds with one capsule block and one batch size")
        block = contracts[0]["capsule"]
        capsule[directory.name] = CapsPromConfig(**{**block, "decoder_hidden": tuple(block["decoder_hidden"])})
        batch[directory.name] = sizes.pop()
    if len(capsule) != 36 or not set(primary) <= set(capsule):
        raise ValueError("expected the 36 locked datasets, the primary ones among them")

    g3_schedule = schedule(load(inputs / "g3/plan_state.json"), batch)
    g2a_schedule = schedule(load(inputs / "g2a/plan_state.json"), batch)  # G2a trains with the settings of its G3 pair
    g1_layers, g1_schedule = {}, {}
    for arm, path in G1_CONTRACTS.items():
        contract = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        architecture = contract["model"]["architecture"]
        plan = load(inputs / f"g1/{arm}/plan_state.json")
        datasets = [d["dataset_id"] for d in plan["datasets"]]
        arm_schedule = schedule(plan, dict.fromkeys(datasets, contract["training"]["batch_size"]))
        for dataset in datasets:
            if G1_ARM.get(dataset, "usual") == arm:
                g1_layers[dataset] = CnnPromLayeredConfig(layers=tuple(tuple(layer) for layer in architecture["layers"]),
                                                          dense_units=architecture["dense_units"])
                g1_schedule[dataset] = arm_schedule[dataset]

    g0_contract = yaml.safe_load(Path("configs/g0_local_grid_v2.yaml").read_text(encoding="utf-8"))
    features = len(encode_sequences_as_vectors(["ACGT" * 20 + "A"], build_feature_set_from_mapping(g0_contract["features"]))[0])
    locks = load(inputs / "g0/plan.json")["locks"]

    models = {name: {} for name in ("CapsProm", "Matched CNN", "CNNProm", "LR", "XGB")}
    for dataset, config in capsule.items():
        macs = capsprom_macs(config)
        parameters = count(CapsProm(config))
        head = config.primary_capsules * config.output_capsules * config.primary_dim * config.output_dim
        head += config.output_capsules * config.output_dim if config.class_bias == "learned" else 0
        models["CapsProm"][dataset] = {
            "parameters": parameters, "macs": macs["total"], "macs_by_part": macs,
            "routing_share_of_macs": macs["routing"] / macs["total"],
            "capsule_head_share_of_macs": (macs["votes"] + macs["routing"]) / macs["total"],
            "capsule_head_share_of_parameters": head / parameters, **g3_schedule[dataset]}
        pair = matched_cnn(config)
        pair_macs = layered_cnn_macs(pair.config)
        models["Matched CNN"][dataset] = {
            "parameters": pair.parameters, "macs": pair_macs["total"], "macs_by_part": pair_macs,
            "dense_units": pair.config.dense_units, "parameter_difference_from_capsprom": pair.relative_difference,
            "mac_difference_from_capsprom": pair_macs["total"] / macs["total"] - 1.0, **g2a_schedule[dataset]}
        cnn_macs = layered_cnn_macs(g1_layers[dataset])
        models["CNNProm"][dataset] = {
            "parameters": count(CnnPromLayered(g1_layers[dataset])), "macs": cnn_macs["total"], "macs_by_part": cnn_macs,
            "arm": G1_ARM.get(dataset, "usual"), **g1_schedule[dataset]}
        lock = locks[dataset]["families"]
        # one weight per feature and an intercept; a tree ensemble has no MAC in this convention
        models["LR"][dataset] = {"parameters": features + 1, "macs": features, "locked": lock["logistic_regression"]["params"]}
        trees = lock["xgboost"]["params"]
        models["XGB"][dataset] = {"parameters": None, "macs": None, "locked": trees,
                                  "split_nodes_upper_bound": trees["n_estimators"] * (2 ** trees["max_depth"] - 1)}

    keys = ("parameters", "macs", "final_fit_epochs_median", "final_fit_updates_median", "inner_fold_best_epoch_median",
            "inner_fold_epochs_run_median", "routing_share_of_macs", "capsule_head_share_of_macs",
            "capsule_head_share_of_parameters", "parameter_difference_from_capsprom", "mac_difference_from_capsprom",
            "dense_units", "split_nodes_upper_bound")
    scopes = {"primary": sorted(primary), "sensitivity": sorted(set(capsule) - set(primary)), "all": sorted(capsule)}
    result = {
        "inference": "descriptive; no p-value, outside every Holm family",
        "selection_use": "forbidden",
        "protocol_note": "the efficiency family of evaluation protocol v6 (timed runs, peak memory, threads) was not measured; "
                         "these axes are read beside it and do not replace it",
        "convention": "see capsprom.efficiency_axes: forward pass of one example, weights times activations; "
                      "biases, activations, pooling, squash and softmax not counted; decoder disabled in every lock",
        "updates": "final fit only: selected epochs x ceil(training rows / batch size), last batch kept; "
                   "the inner folds record epochs and not their training-row counts",
        "classical": f"logistic regression: {features} features and an intercept; XGBoost: locked trees and depth, "
                     "no parameter or MAC count in this convention",
        "summary": {name: {scope: summary(rows, keys, chosen) for scope, chosen in scopes.items()} for name, rows in models.items()},
        "models": models,
    }
    output.write_text(json.dumps(result, indent=1), encoding="utf-8")
    for name, scoped in result["summary"].items():
        print(name, {k: v for k, v in scoped["all"].items() if k in ("parameters", "macs", "final_fit_epochs_median")})


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
