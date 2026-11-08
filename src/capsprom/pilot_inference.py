"""Gated scoring of the pilot test panels and the summaries the contract names.

Panels are scored separately and never concatenated. Nothing here may feed back
into a contract, a control, or a model choice.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import statistics
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import yaml

from .canonical_neural import (
    _canonical_training_config,
    _find_final_job,
    _get_or_create_experiment,
    _get_or_create_mlflow_run,
    _mapping,
    _parent_tags,
)
from .data.loading import sha256_file
from .data.pilot_panels import genomic_control_id
from .eda.panel_analysis import coding_context, coding_masks
from .evaluation import calculate_metrics
from .neural_training import predict_capsprom_checkpoint, predict_cnnprom_checkpoint
from .pilot_classical import encode_features, open_gate, read_panel
from .state import write_json_atomic
from .statistical_comparison import paired_stratified_bootstrap_mcc
from .tracking import log_run_environment

PANEL_COLUMNS = ["record_id", "group", "negative_family", "label", "y_score", "y_pred"]
CAPSPROM = "capsprom_basic"
# Not a classical baseline, so it enters H1, H2, and H4 but never H3.
CNNPROM = "cnnprom_ecoli"


def mcc_at_balanced_prevalence(recall: float, specificity: float) -> float:
    """MCC of the same operating point on a panel with prevalence 0.5."""

    denominator = math.sqrt((1 + recall - specificity) * (1 + specificity - recall))
    return (recall + specificity - 1) / denominator if denominator else 0.0


def specificity_gap_samples(
    panels: Mapping[str, Mapping[str, np.ndarray]],
    groups: Sequence[str],
    correct: Mapping[int, Mapping[str, np.ndarray]],
    weights: np.ndarray,
) -> np.ndarray:
    """Bootstrap the seed-median native-minus-genomic specificity gap.

    `panels[panel]["groups"]` maps each negative to an index in `groups`, and
    `correct[seed][panel]` says if the model rejected it. Sharing `weights`
    between models keeps H2 and H3 differences on the same resamples.
    """

    samples = []
    for seed_correct in correct.values():
        rates = []
        for panel in ("native", "genomic_gc_matched"):
            index = panels[panel]["groups"]
            totals = np.bincount(index, minlength=len(groups)).astype(float)
            hits = np.bincount(index, weights=seed_correct[panel], minlength=len(groups))
            rates.append((weights @ hits) / (weights @ totals))
        samples.append(rates[0] - rates[1])
    return np.median(np.stack(samples), axis=0)


def _interval(values: np.ndarray, confidence: float) -> list[float]:
    alpha = 1.0 - confidence
    return [float(item) for item in np.quantile(values, [alpha / 2, 1 - alpha / 2])]


def summarize_panels(
    predictions: Mapping[tuple[str, str, int], Mapping[str, Sequence[Mapping[str, Any]]]],
    coding: Mapping[str, str],
    bootstrap: Mapping[str, Any],
    metric_names: Sequence[str],
    reference: str,
) -> dict[str, Any]:
    """Build every contract table from prediction rows keyed by condition, model, seed."""

    per_seed: list[dict[str, Any]] = []
    for (condition, model, seed), panels in predictions.items():
        row: dict[str, Any] = {"condition": condition, "model": model, "seed": seed}
        for panel, rows in panels.items():
            labels = [int(item["label"]) for item in rows]
            decided = [int(item["y_pred"]) for item in rows]
            metrics = calculate_metrics(metric_names, labels, decided, [float(item["y_score"]) for item in rows])
            row.update({f"{panel}.{name}": value for name, value in metrics.items()})
            row[f"{panel}.single_class_prediction"] = len(set(decided)) == 1
        recall = row["native.recall"]
        row["recall_difference_between_panels"] = recall - row["genomic_gc_matched.recall"]
        row["specificity_gap"] = row["native.specificity"] - row["genomic_gc_matched.specificity"]
        for panel in panels:
            row[f"{panel}.mcc_at_prevalence_0.5"] = mcc_at_balanced_prevalence(
                row[f"{panel}.recall"], row[f"{panel}.specificity"]
            )
        per_seed.append(row)

    pairs = sorted({(condition, model) for condition, model, _ in predictions})
    comparisons = []
    for condition, model in pairs:
        seeds = sorted(seed for c, m, seed in predictions if (c, m) == (condition, model))
        if model == reference:
            continue
        reference_seed = next(seed for c, m, seed in predictions if (c, m) == (condition, reference))
        for panel in ("native", "genomic_gc_matched"):
            rows = predictions[(condition, model, seeds[0])][panel]
            effect = paired_stratified_bootstrap_mcc(
                [int(item["label"]) for item in rows],
                {s: [int(i["y_pred"]) for i in predictions[(condition, model, s)][panel]] for s in seeds},
                {s: [int(i["y_pred"]) for i in predictions[(condition, reference, reference_seed)][panel]] for s in seeds},
                resamples=int(bootstrap["resamples"]),
                random_seed=int(bootstrap["seed"]),
                confidence_level=float(bootstrap["confidence_level"]),
                groups=[item["group"] for item in rows],
            )
            low, high = effect["bootstrap_interval"]
            comparisons.append(
                {
                    "condition": condition,
                    "model": model,
                    "panel": panel,
                    "median_paired_mcc_difference_vs_reference": effect["median_paired_seed_effect"],
                    "interval_low": low,
                    "interval_high": high,
                    "interval_excludes_zero": low > 0 or high < 0,
                }
            )

    return {
        "per_seed": per_seed,
        "reference_comparisons": comparisons,
        **_gaps(predictions, bootstrap, pairs),
        "coding_stratum": _coding_stratum(predictions, coding, pairs),
    }


def _gaps(predictions, bootstrap, pairs) -> dict[str, list[dict[str, Any]]]:
    """Specificity gaps for H1, and the contrasts of gaps for H2 and H3."""

    first = next(iter(predictions.values()))
    negatives = {
        panel: [row for row in rows if int(row["label"]) == 0] for panel, rows in first.items()
    }
    groups = sorted({row["group"] for rows in negatives.values() for row in rows})
    position = {group: index for index, group in enumerate(groups)}
    panels = {
        panel: {"groups": np.asarray([position[row["group"]] for row in rows])}
        for panel, rows in negatives.items()
    }
    rng = np.random.default_rng(int(bootstrap["seed"]))
    resamples = int(bootstrap["resamples"])
    weights = rng.multinomial(len(groups), np.full(len(groups), 1 / len(groups)), size=resamples).astype(float)
    confidence = float(bootstrap["confidence_level"])
    samples: dict[tuple[str, str], np.ndarray] = {}
    points: dict[tuple[str, str], float] = {}
    for condition, model in pairs:
        seeds = sorted(s for c, m, s in predictions if (c, m) == (condition, model))
        correct = {
            seed: {
                panel: np.asarray(
                    [int(row["y_pred"]) == 0 for row in predictions[(condition, model, seed)][panel] if int(row["label"]) == 0],
                    dtype=float,
                )
                for panel in panels
            }
            for seed in seeds
        }
        samples[(condition, model)] = specificity_gap_samples(panels, groups, correct, weights)
        points[(condition, model)] = statistics.median(
            float(values["native"].mean() - values["genomic_gc_matched"].mean())
            for values in correct.values()
        )
    gap_rows = [
        {
            "hypothesis": "H1",
            "contrast": f"{condition}/{model}",
            "seed_median": points[(condition, model)],
            "interval": _interval(samples[(condition, model)], confidence),
        }
        for condition, model in pairs
    ]
    # Positive H2 values favour the genomic condition; positive H3 and H4 values favour CapsProm.
    models = sorted({model for _, model in pairs})
    conditions = sorted({condition for condition, _ in pairs})
    contrasts = [
        ("H2", ("native", model), ("genomic_gc_matched", model), model)
        for model in models
    ] + [
        ("H3", (condition, model), (condition, CAPSPROM), f"{condition}/{model}")
        for condition in conditions
        for model in models
        if model not in {CAPSPROM, CNNPROM}
    ] + [
        ("H4", (condition, CNNPROM), (condition, CAPSPROM), f"{condition}/{CNNPROM}")
        for condition in conditions
    ]
    contrast_rows = [
        {
            "hypothesis": hypothesis,
            "contrast": name,
            "seed_median": points[a] - points[b],
            "interval": _interval(samples[a] - samples[b], confidence),
        }
        for hypothesis, a, b, name in contrasts
        if a in samples and b in samples
    ]
    return {"specificity_gaps": gap_rows + contrast_rows}


def _coding_stratum(predictions, coding, pairs) -> list[dict[str, Any]]:
    table = []
    for condition, model in pairs:
        by_context: dict[str, list[float]] = {}
        for (c, m, _), panels in predictions.items():
            if (c, m) != (condition, model):
                continue
            hits: dict[str, list[int]] = {}
            for row in panels["genomic_gc_matched"]:
                if int(row["label"]) == 0:
                    hits.setdefault(coding[row["record_id"]], []).append(int(row["y_pred"]) == 0)
            for context, values in hits.items():
                by_context.setdefault(context, []).append(sum(values) / len(values))
        table.extend(
            {
                "condition": condition,
                "model": model,
                "control_context": context,
                "seed_median_specificity": statistics.median(values),
            }
            for context, values in sorted(by_context.items())
        )
    return table


def control_contexts(config: Mapping[str, Any], root: Path) -> dict[str, str]:
    """Call each genomic control's coding context with the panel-analysis rule."""

    inputs = _mapping(config, "inputs")
    annotation = root / inputs["annotation_gff"]
    if sha256_file(annotation) != inputs["annotation_gff_sha256"]:
        raise ValueError("annotation hash changed")
    ledger = root / inputs["pair_ledger"]
    if sha256_file(ledger) != inputs["pair_ledger_sha256"]:
        raise ValueError("pair ledger hash changed")
    masks = coding_masks(annotation, inputs["contig"], int(inputs["contig_length"]))
    with ledger.open(encoding="utf-8", newline="") as handle:
        return {
            genomic_control_id(row["native_record_id"]): coding_context(
                masks,
                int(row["negative_start"]),
                int(row["negative_end"]),
                row["negative_strand"],
                float(inputs["coding_call_minimum_overlap"]),
            )
            for row in csv.DictReader(handle)
        }


def run_panel_inference(
    config_path: Path, output_dir: Path, *, release_path: Path | None = None
) -> dict[str, Any]:
    """Score every frozen final fit on both panels; persisted rows are reused on resume."""

    config_path = config_path.resolve()
    output_dir = output_dir.resolve()
    root = config_path.parent.parent
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    contract_sha256 = sha256_file(config_path)
    release_sha256 = open_gate(raw, contract_sha256, "test_evaluation_enabled", release_path)
    inputs = _mapping(raw, "inputs")
    panels: dict[str, list[dict[str, str]]] = {}
    panel_hashes: dict[str, str] = {}
    for panel, spec in _mapping(inputs, "panels").items():
        path = root / spec["path"]
        panel_hashes[panel] = sha256_file(path)
        if panel_hashes[panel] != spec["sha256"]:
            raise ValueError(f"{panel} test panel hash changed")
        panels[panel] = read_panel(path)

    predictions: dict[tuple[str, str, int], dict[str, list[dict[str, Any]]]] = {}
    for condition, model, seed, score in _frozen_models(raw, root):
        rows_by_panel = {}
        for panel, rows in panels.items():
            path = output_dir / "predictions" / condition / model / f"seed-{seed}" / f"{panel}.csv"
            if not path.is_file():
                scores, decided = score([row["sequence"] for row in rows])
                _write_rows(
                    path,
                    (
                        {**{key: row[key] for key in PANEL_COLUMNS[:3]}, "label": row["label"], "y_score": f"{float(s):.17g}", "y_pred": int(d)}
                        for row, s, d in zip(rows, scores, decided, strict=True)
                    ),
                )
            rows_by_panel[panel] = read_panel(path)
        predictions[(condition, model, seed)] = rows_by_panel

    summary = summarize_panels(
        predictions,
        control_contexts(raw, root),
        _mapping(raw, "bootstrap"),
        raw["metrics"],
        str(raw["reference_model"]),
    )
    summary["contract_sha256"] = contract_sha256
    summary["release_sha256"] = release_sha256
    summary["panel_sha256"] = panel_hashes
    report = output_dir / "comparison_report.json"
    write_json_atomic(report, summary)
    _log_summary(raw, contract_sha256, summary, report, output_dir, root)
    return {"models": len(predictions), "comparison_report": str(report)}


def _frozen_models(raw: Mapping[str, Any], root: Path) -> Iterable[tuple[str, str, int, Any]]:
    """Yield a scorer per final fit after verifying the persisted hashes."""

    import joblib

    inputs = _mapping(raw, "inputs")
    neural = [(condition, spec, CAPSPROM) for condition, spec in _mapping(inputs, "capsprom").items()]
    neural += [(condition, spec, CNNPROM) for condition, spec in inputs.get("cnnprom", {}).items()]
    for condition, spec, model in neural:
        contract_path = root / spec["contract"]
        contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
        output = root / spec["output_dir"]
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        if plan["protocol_sha256"] != sha256_file(contract_path):
            raise ValueError(f"{model} plan and contract hashes differ")
        dataset_id = plan["datasets"][0]["dataset_id"]
        for seed in contract["replication"]["seeds"]:
            job = _find_final_job(plan, dataset_id, int(seed))
            if job["status"] != "completed_final_fit_training":
                raise ValueError(f"{condition} seed {seed} has no frozen final fit")
            config = _canonical_training_config(
                contract, int(seed), output / "jobs" / dataset_id / f"seed-{seed}" / "final-fit"
            )
            if sha256_file(config.checkpoint_path) != job["checkpoint_sha256"]:
                raise ValueError("persisted final checkpoint hash changed")

            def score(sequences, config=config, model=model):
                if model == CNNPROM:
                    scores, decided = predict_cnnprom_checkpoint(sequences, config)
                    return scores.tolist(), decided.tolist()
                result = predict_capsprom_checkpoint(sequences, config)
                return result.positive_scores.tolist(), result.predictions.tolist()

            yield condition, model, int(seed), score

    classical = _mapping(inputs, "classical")
    contract_path = root / classical["contract"]
    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    output = root / classical["output_dir"]
    plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    if plan["protocol_sha256"] != sha256_file(contract_path):
        raise ValueError("classical plan and contract hashes differ")
    for job in plan["jobs"]:
        if job["stage"] != "final_fit":
            continue
        if job["status"] != "completed":
            raise ValueError(f"{job['condition']} {job['model']} has no frozen final fit")
        path = output / "jobs" / job["condition"] / job["model"] / f"seed-{job['seed']}" / "model.joblib"
        if sha256_file(path) != job["model_sha256"]:
            raise ValueError("persisted classical model hash changed")

        def score(sequences, path=path, model=job["model"]):
            scores = joblib.load(path).predict_proba(encode_features(contract, model, sequences))[:, 1]
            return scores.tolist(), (scores >= 0.5).astype(int).tolist()

        yield job["condition"], job["model"], job["seed"], score


def _write_rows(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, PANEL_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def _log_summary(
    raw: Mapping[str, Any],
    contract_sha256: str,
    summary: Mapping[str, Any],
    report: Path,
    output_dir: Path,
    root: Path,
) -> None:
    import mlflow
    from mlflow import MlflowClient

    tracking = _mapping(raw, "tracking")
    mlflow.set_tracking_uri(str(tracking["tracking_uri"]))
    client = MlflowClient()
    experiment_id = _get_or_create_experiment(
        client, str(tracking["experiment_name"]), tracking.get("artifact_location")
    )
    parent = _get_or_create_mlflow_run(
        client,
        experiment_id,
        run_name=f"{raw['protocol']['name']}-parent",
        identity_tag="capsprom.protocol_sha256",
        identity_value=contract_sha256,
        extra_tags={"capsprom.run_role": "parent", **_parent_tags(raw)},
    )
    log_run_environment(client, parent, "cpu")
    for row in summary["per_seed"]:
        key = f"{row['condition']}--{row['model']}--seed-{row['seed']}--panel-inference"
        run_id = _get_or_create_mlflow_run(
            client,
            experiment_id,
            run_name=key,
            identity_tag="capsprom.job_key",
            identity_value=key,
            extra_tags={"capsprom.run_role": "panel_inference", "mlflow.parentRunId": parent},
        )
        for name, value in row.items():
            if isinstance(value, float):
                client.log_metric(run_id, name, value)
        client.log_artifacts(
            run_id,
            str(output_dir / "predictions" / row["condition"] / row["model"] / f"seed-{row['seed']}"),
            "test_predictions",
        )
        client.set_terminated(run_id, status="FINISHED")
    client.log_artifact(parent, str(report), "reports")
    for path in raw["required_artifacts"]:
        client.log_artifact(parent, str(root / path), "provenance")
    client.set_terminated(parent, status="FINISHED")
