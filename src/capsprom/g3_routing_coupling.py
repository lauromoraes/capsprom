"""Routing coupling diagnostic of the E8 arm D checkpoints (configs/capsprom_g3_routing_coupling_diagnostic_v1.yaml, R-461).

Replays the dynamic routing of each fold-0 stage-3 checkpoint on its held-out training rows,
keeps the last coupling, and compares the dynamic output with the uniform one (coupling 1/2)
under the same weights. Inference only; no test file is read.
"""

from __future__ import annotations

import json
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml
from sklearn.metrics import matthews_corrcoef

from .data.loading import sha256_file
from .models.capsprom import CapsProm, CapsPromConfig, DynamicRoutingCapsules, require_original_stem_and_votes, squash
from .state import write_json_atomic


def primary_capsules(model: CapsProm, one_hot: torch.Tensor) -> torch.Tensor:
    """The digit-layer input of `CapsProm.forward`."""

    cfg = model.config
    require_original_stem_and_votes(cfg, "the routing coupling replay")
    features = torch.relu(model.convolution(model._channels_first(one_hot)))
    if cfg.stem_residual_blocks:
        features = model.stem_blocks(features.squeeze(2)).unsqueeze(2)
    primary = model.primary_convolution(features)
    primary = primary.reshape(
        primary.shape[0], cfg.primary_channels, cfg.primary_dim, cfg.primary_positions
    )
    return squash(
        primary.permute(0, 1, 3, 2).reshape(primary.shape[0], cfg.primary_capsules, cfg.primary_dim)
    )


def routing_trace(layer: DynamicRoutingCapsules, inputs: torch.Tensor) -> dict[str, torch.Tensor]:
    """Replay `DynamicRoutingCapsules.forward` (dynamic) and keep its last coupling and logits."""

    votes = torch.einsum("bid,ijdo->bijo", inputs, layer.weight)
    logits = inputs.new_zeros(inputs.shape[0], inputs.shape[1], layer.output_capsules)
    for iteration in range(layer.routing_iterations):
        coupling = logits.softmax(dim=2)
        dynamic = squash((coupling.unsqueeze(-1) * votes).sum(dim=1))
        if iteration + 1 < layer.routing_iterations:
            logits = logits + (votes * dynamic.unsqueeze(1)).sum(dim=-1)
    uniform = squash(votes.sum(dim=1) / layer.output_capsules)
    return {
        "coupling": coupling,
        "logits": logits,
        "votes": votes,
        "dynamic": dynamic,
        "uniform": uniform,
    }


def load_checkpoint(fold_dir: Path) -> tuple[CapsProm, dict[str, Any]]:
    state = json.loads((fold_dir / "state.json").read_text(encoding="utf-8"))
    capsule = {
        k: tuple(v) if isinstance(v, list) else v for k, v in state["contract"]["capsule"].items()
    }
    if capsule.get("routing_mode") != "dynamic":
        raise ValueError(f"{fold_dir} is not an arm D checkpoint")
    model = CapsProm(CapsPromConfig(**capsule))
    model.load_state_dict(
        torch.load(fold_dir / "best.pt", map_location="cpu", weights_only=False)["model_state"]
    )
    return model.eval(), state


def measure(
    model: CapsProm, one_hot: torch.Tensor, labels: Sequence[int], batch_size: int = 256
) -> dict[str, float]:
    dev, weights, entropy, gaps, vote_norms, cosines, ratios, dyn_pred, uni_pred = (
        [] for _ in range(9)
    )
    with torch.no_grad():
        for start in range(0, len(one_hot), batch_size):
            trace = routing_trace(
                model.digit_capsules, primary_capsules(model, one_hot[start : start + batch_size])
            )
            c = trace["coupling"][..., 1].clamp(1e-12, 1 - 1e-12)
            dev.append((c - 0.5).abs().flatten())
            norms = torch.linalg.vector_norm(trace["votes"], dim=-1)
            weights.append(norms.sum(dim=-1).flatten())
            vote_norms.append(norms.flatten())
            entropy.append((-(c * c.log() + (1 - c) * (1 - c).log()) / np.log(2)).flatten())
            gaps.append((trace["logits"][..., 0] - trace["logits"][..., 1]).abs().flatten())
            d, u = trace["dynamic"], trace["uniform"]
            cosines.append(torch.nn.functional.cosine_similarity(d, u, dim=-1).flatten())
            dn, un = torch.linalg.vector_norm(d, dim=-1), torch.linalg.vector_norm(u, dim=-1)
            ratios.append((dn / un.clamp_min(1e-12)).flatten())
            dyn_pred.append(dn.argmax(dim=1))
            uni_pred.append(un.argmax(dim=1))
    dev_, w = torch.cat(dev).numpy(), torch.cat(weights).numpy()
    dyn, uni = torch.cat(dyn_pred).numpy(), torch.cat(uni_pred).numpy()
    q = lambda x, p: float(np.quantile(x, p))  # noqa: E731
    gap, cos, ratio = torch.cat(gaps).numpy(), torch.cat(cosines).numpy(), torch.cat(ratios).numpy()
    return {
        "rows": len(labels),
        "mean_abs_c_minus_half": float(dev_.mean()),
        "p95_abs_c_minus_half": q(dev_, 0.95),
        "p99_abs_c_minus_half": q(dev_, 0.99),
        "max_abs_c_minus_half": float(dev_.max()),
        "vote_weighted_mean_abs_c_minus_half": float((dev_ * w).sum() / w.sum()),
        "fraction_above_0_05": float((dev_ > 0.05).mean()),
        "fraction_above_0_1": float((dev_ > 0.1).mean()),
        "mean_normalized_entropy": float(torch.cat(entropy).mean()),
        "median_logit_gap": q(gap, 0.5),
        "p95_logit_gap": q(gap, 0.95),
        "median_vote_norm": float(torch.cat(vote_norms).median()),
        "median_output_cosine": q(cos, 0.5),
        "p01_output_cosine": q(cos, 0.01),
        "median_norm_ratio": q(ratio, 0.5),
        "p01_norm_ratio": q(ratio, 0.01),
        "p99_norm_ratio": q(ratio, 0.99),
        "decision_agreement": float((dyn == uni).mean()),
        "mcc_dynamic": float(matthews_corrcoef(labels, dyn)),
        "mcc_uniform": float(matthews_corrcoef(labels, uni)),
    }


def reading(
    contract: Mapping[str, Any], results: Mapping[str, Mapping[str, Any]], scopes: Mapping[str, str]
) -> dict[str, Any]:
    """The contract's fixed reading over the primary checkpoints, plus the sensitivity ones apart."""

    out: dict[str, Any] = {}
    for scope in ("primary", "sensitivity"):
        rows = [r for r in results.values() if scopes[r["dataset"]] == scope]
        if not rows:
            continue
        med = {
            k: statistics.median(r[k] for r in rows)
            for k in rows[0]
            if isinstance(rows[0][k], float)
        }
        med["checkpoints"] = len(rows)
        med["max_abs_mcc_reproduction_error"] = max(abs(r["mcc_dynamic_minus_plan"]) for r in rows)
        out[scope] = med
    p = out.get("primary")
    if p and p["checkpoints"] == 30 * len(contract["design"]["seeds"]):
        mean, agree = p["mean_abs_c_minus_half"], p["decision_agreement"]
        out["label"] = (
            "rejected"
            if agree < 0.99
            else "confirmed"
            if mean <= 0.01
            else "routing_moves_without_effect"
        )
    return out


def run(root: Path, contract_path: Path, d_root: Path | None = None) -> dict[str, Any]:
    from .canonical_neural import _read_fold_assignments
    from .config import DataConfig
    from .data.loading import read_dataset
    from .g3_routing_ablation import _reference_fold, load_ablation
    from .neural_training import encode_one_hot
    from .recon_global import materialized_files

    contract = yaml.safe_load(contract_path.read_text(encoding="utf-8"))
    gates = contract["execution_gates"]
    if not (gates["owner_contract_approval"] and gates["inference_enabled"]):
        raise ValueError("the diagnostic contract is not approved for inference")
    inputs = contract["inputs"]
    ablation_path = root / inputs["ablation_contract"]
    if sha256_file(ablation_path) != inputs["ablation_contract_sha256"]:
        raise ValueError("the ablation contract differs from the pinned hash")
    ablation = load_ablation(ablation_path, root, check_ledgers=False)
    d_root = d_root or Path(inputs["d_run_root"])
    out_root = root / contract["design"]["output_root"]
    results_path = out_root / "results.json"
    results = json.loads(results_path.read_text(encoding="utf-8")) if results_path.exists() else {}
    fold = int(contract["design"]["fold"])
    training = ablation.stage.study.training_contract
    for dataset in ablation.scopes:
        files = materialized_files(training, root, dataset)
        split = None
        for seed in contract["design"]["seeds"]:
            key = f"{dataset}|{seed}|{fold}"
            if key in results:
                continue
            reference = _reference_fold(ablation.reference_plan, dataset, int(seed), fold)
            matches = [p for p in (d_root / "epochs" / f"seed-{seed}" / "jobs").glob(f"*/{dataset}/fold-{fold}")
                       if (p / "best.pt").is_file() and sha256_file(p / "best.pt") == reference["checkpoint_sha256"]]  # fmt: skip
            if len(matches) != 1:
                raise ValueError(f"no single arm D checkpoint matches the plan state for {key}")
            model, state = load_checkpoint(matches[0])
            if state["contract"]["selection_manifest_sha256"] != files["fold_manifest_sha256"]:
                raise ValueError(f"the fold manifest of {dataset} differs from the checkpoint's")
            if split is None:
                path = root / files["train_path"]
                config = DataConfig(train_csv=path, test_csv=path, sequence_column="sequence", label_column="label",
                                    sequence_length=81, alphabet=("A", "C", "G", "T"), max_train_samples=None,
                                    max_test_samples=None, random_seed=int(seed))  # fmt: skip
                split = read_dataset(path, config, max_samples=None)
                folds = _read_fold_assignments(root / files["fold_manifest"])
                held = [i for i, row in enumerate(split.row_ids) if folds[row] == fold]
                one_hot = encode_one_hot([split.sequences[i] for i in held], 81)
                labels = [int(split.labels[i]) for i in held]
            row = measure(model, one_hot, labels)
            row.update(dataset=dataset, seed=int(seed), fold=fold, checkpoint_sha256=reference["checkpoint_sha256"],
                       train_sha256=files["train_sha256"], fold_manifest_sha256=files["fold_manifest_sha256"],
                       routing=[model.config.routing_iterations, model.config.routing_gradient_mode],
                       primary_capsules=model.config.primary_capsules,
                       mcc_dynamic_minus_plan=row["mcc_dynamic"] - float(reference["best_validation_mcc"]))  # fmt: skip
            results[key] = row
            write_json_atomic(results_path, results)
    summary = {"contract_sha256": sha256_file(contract_path), "test_partitions_read": False,
               "reading": reading(contract, results, ablation.scopes)}  # fmt: skip
    write_json_atomic(out_root / "summary.json", summary)
    return summary
