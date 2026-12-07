"""Runner of the PGCaps synthetic stage, v1 (configs/pgcaps_synthetic_stage_v1.yaml; R-665 to
R-667) to v5 (configs/pgcaps_synthetic_stage_v5.yaml; R-753 to R-757, a TSS term in the loss).

`prepare` writes the plan; `run` trains the pending (arm, seed) fits in worker processes, one
thread each, and the parent rewrites plan_state.json atomically after each fit; `readout`
reduces the fit files to medians, paired differences and the gate. Synthetic data only: no
project dataset, partition, or RegulonDB-derived row is read. v2 trains its two arms and takes
PG1 from the v1 fits after rerunning PG1 seed 0 and matching it within 1e-12.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np
import yaml

from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic

CONTRACT = Path("configs/pgcaps_synthetic_stage_v1.yaml")
CONTRACT_SHA256 = "80854507bc5b473328c3c5b9e56d31a7c8c420bd647211b33f29d6b796a65e6f"  # R-667
ARMS = ("PG1", "PG2", "PG2p")
STAGES = {
    "v1": {"contract": CONTRACT, "sha256": CONTRACT_SHA256, "tested": ("PG2", "PG2p")},
    "v2": {
        "contract": Path("configs/pgcaps_synthetic_stage_v2.yaml"),
        "sha256": "4475b206eb33dfd7fa0417814f9f4bc23717591df57c2782f1741e4035a42277",  # R-705
        "tested": ("PG2v2", "PG2pv2"),
        "v1_counterpart": {"PG2v2": "PG2", "PG2pv2": "PG2p"},
    },
    "v3": {
        "contract": Path("configs/pgcaps_synthetic_stage_v3.yaml"),
        "sha256": "27ef4f28f2b676b0fcceade40d9c373de7c96b687f8303c9820aad720c0c2007",  # R-717
        "tested": ("PG2v3", "PG2pv3"),
        "descriptive": ("PG2v3m",),  # without C10, not gated (owner answer, R-716)
        "v1_counterpart": {"PG2v3": "PG2", "PG2pv3": "PG2p"},
    },
    "v4": {
        "contract": Path("configs/pgcaps_synthetic_stage_v4.yaml"),
        "sha256": "47f93c517c72bccc3d099f54a1b5d008d75e63f390457ddf074765ade0f988a8",  # R-725
        "tested": ("PG2v4", "PG2pv4"),
        "descriptive": ("PG2v4m",),  # C6 without C10, not gated (owner answer, R-724)
        "v1_counterpart": {"PG2v4": "PG2", "PG2pv4": "PG2p"},
    },
    "v5": {
        "contract": Path("configs/pgcaps_synthetic_stage_v5.yaml"),
        "sha256": "88bbe5a72a055324c7840c2496da2f22b403c3b2b2d58de4210cbfebd2020039",  # R-757
        "tested": ("PG2v5", "PG2pv5"),
        "descriptive": ("PG2v5m",),  # C7 on the arm without C10, not gated (owner answer, R-755)
        "v1_counterpart": {"PG2v5": "PG2", "PG2pv5": "PG2p"},
    },
}
TSS_WEIGHT, TSS_TEMPERATURE = 1.0, 0.1  # C7 of v5 (R-755)
V1_READOUT_SHA256 = "908863022a32c979ff32267dcd7fe65bd731e1936bae651e12a0d1e8364fd394"  # R-690
EQUIVALENCE_KEYS = ("accuracy", "mcc", "row_distance")
SEEDS = tuple(range(10))
EPOCHS, BATCH, LEARNING_RATE = 60, 128, 0.01
TRAIN, VALIDATION = (3000, 1), (1000, 2)  # (rows, generator seed)
COLLAPSE_ACCURACY, COLLAPSE_ROW_DISTANCE = 0.55, 0.1
TSS_TOLERANCE = 2
GATE = {
    "max_collapses": 1,
    "min_mcc_gain": 0.01,
    "ceiling": 0.97,
    "ceiling_floor": -0.01,
    "min_tss_share": 0.80,
}
BOUND_TOLERANCE = 1e-12


def load_contract(stage: str = "v1") -> dict[str, Any]:
    path, expected = STAGES[stage]["contract"], STAGES[stage]["sha256"]
    digest = sha256_file(path)
    if digest != expected:
        raise ValueError(f"{path} has SHA-256 {digest}, not the approved {expected}")
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    if contract["gates"]["design_approval"]["status"] != "open":
        raise ValueError("the design gate is closed")
    return contract


def fit_path(root: Path, arm: str, seed: int) -> Path:
    return root / "fits" / f"{arm}_seed{seed}.json"


def prepare(root: Path, code_commit: str | None = None, stage: str = "v1") -> dict[str, Any]:
    """Write the plan; on a host that got the code by `git archive`, pass the archived commit."""
    load_contract(stage)
    # v2 and v3 reuse the v1 PG1 fits
    arms = ARMS if stage == "v1" else STAGES[stage]["tested"] + STAGES[stage].get("descriptive", ())
    if code_commit is None:
        try:
            code_commit = subprocess.run(
                ["git", "rev-parse", "HEAD"], capture_output=True, text=True
            ).stdout.strip()
        except OSError:
            code_commit = ""
    plan = {
        "stage": stage,
        "contract": str(STAGES[stage]["contract"]),
        "contract_sha256": STAGES[stage]["sha256"],
        "code_commit": code_commit or "unknown",
        "units": {f"{arm}_seed{seed}": "pending" for arm in arms for seed in SEEDS},
    }
    path = root / "plan_state.json"
    if path.exists():
        raise FileExistsError(f"{path} exists; resume with run")
    write_json_atomic(path, plan)
    return plan


def mcc(labels: np.ndarray, predictions: np.ndarray) -> float:
    tp = float(np.sum((predictions == 1) & (labels == 1)))
    tn = float(np.sum((predictions == 0) & (labels == 0)))
    fp = float(np.sum((predictions == 1) & (labels == 0)))
    fn = float(np.sum((predictions == 0) & (labels == 1)))
    denominator = np.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return 0.0 if denominator == 0 else (tp * tn - fp * fn) / denominator


def _evaluate(model, x, labels: np.ndarray, records: dict[str, np.ndarray]) -> dict[str, Any]:
    import torch

    captured, head = {}, getattr(model, "head", None)  # PG2v3m has no class head
    hook = head and head.register_forward_hook(
        lambda module, inputs, output: captured.update(
            lengths=output.norm(dim=-1), head_inputs=inputs[0].norm(dim=-1)
        )
    )
    with torch.no_grad():
        logits = model(x).numpy()
    if hook:
        hook.remove()
    else:
        captured["head_inputs"] = model.last_lengths
    predictions = (logits > 0).astype(int)
    result = {
        "accuracy": float((predictions == labels).mean()),
        "mcc": mcc(labels, predictions),
        "row_distance": None,
        "class_saturation": None,
    }
    if head:
        weights = head.last_weights[:, 1]
        result["row_distance"] = 0.5 * (weights - weights.mean(0)).abs().sum(-1).mean().item()
        result["class_saturation"] = float((captured["lengths"] > 0.95).float().mean())
    if getattr(model, "last_scale", None) is not None:  # C4 of v3
        levels = torch.tensor([0.05, 0.5, 0.95])
        raw = model.last_raw_norm.flatten()
        result["promoter_scale"] = model.last_scale.item()
        result["raw_norm_quantiles"] = torch.quantile(raw, levels).tolist()
        result["normalised_norm_quantiles"] = torch.quantile(
            raw / model.last_scale, levels
        ).tolist()
    if getattr(model, "promoter_scale", None) is not None:  # v4: C4 batch value, C6 agreement
        result["promoter_batch_scale"] = model.promoter_scale.last_batch_scale.item()
        result["agreement_share"] = model.last_agreement
    if getattr(model, "class_scale", None) is not None:  # C5 of v4
        levels, scale = torch.tensor([0.05, 0.5, 0.95]), model.class_scale
        raw = scale.last_raw_norm.flatten()
        result["class_scale"] = scale.last_scale.item()
        result["class_batch_scale"] = scale.last_batch_scale.item()
        result["class_raw_norm_quantiles"] = torch.quantile(raw, levels).tolist()
        result["class_normalised_norm_quantiles"] = torch.quantile(
            raw / scale.last_scale, levels
        ).tolist()
    kind = records["kind"]
    one_box = kind == "one_box"
    decoy_positive = (labels == 1) & (records["decoy_start"] >= 0)
    result["one_box_rejection"] = float((logits[one_box] < 0).mean())
    result["decoy_positive_acceptance"] = float((logits[decoy_positive] > 0).mean())
    if getattr(model, "last_tss", None) is not None:
        hit = (labels == 1) & (predictions == 1)
        error = np.abs(model.last_tss.numpy()[hit] - records["tss"][hit])
        result["tss_share_within"] = float((error <= TSS_TOLERANCE).mean()) if hit.any() else 0.0
        result["tss_median_abs_error"] = float(np.median(error)) if hit.any() else None
        decoy_hit = hit & (records["decoy_start"] >= 0)
        decoy_error = np.abs(model.last_tss.numpy()[decoy_hit] - records["tss"][decoy_hit])
        result["tss_share_within_decoy_rows"] = (
            float((decoy_error <= TSS_TOLERANCE).mean()) if decoy_hit.any() else 0.0
        )
        result["promoter_saturation"] = float((captured["head_inputs"] > 0.95).float().mean())
        signed = model.last_tss.numpy()[hit] - records["tss"][hit]
        result["tss_signed_error"] = _signed_summary(signed, records["spacer"][hit])
        result["delta"] = model.delta.detach().tolist()
        result["sigma"] = model.sigma().detach().tolist()
    if getattr(model, "last_presence", None) is not None:
        presence = model.last_presence
        result["presence_above_095"] = float((presence > 0.95).float().mean())
        result["presence_below_005"] = float((presence < 0.05).float().mean())
    return result


def _signed_summary(signed: np.ndarray, spacers: np.ndarray) -> dict[str, Any]:
    """Median signed TSS error, the share within 2 nt of that median, and the median by spacer."""
    summary: dict[str, Any] = {"rows": int(len(signed))}
    if len(signed):
        shift = float(np.median(signed))
        summary |= {
            "median": shift,
            "quantiles_5_25_75_95": np.percentile(signed, [5, 25, 75, 95]).tolist(),
            "share_within_2_of_median": float((np.abs(signed - shift) <= TSS_TOLERANCE).mean()),
            "median_by_spacer": {
                str(s): float(np.median(signed[spacers == s]))
                for s in sorted(set(spacers.tolist()))
            },
        }
    return summary


def tss_loss(lengths, tss, positive, temperature: float = TSS_TEMPERATURE):
    """C7 of v5: cross-entropy of softmax_t(|v_t| / tau) at the TSS, mean over positive rows."""
    import torch

    if not positive.any():
        return lengths.sum() * 0.0
    return torch.nn.functional.cross_entropy(lengths[positive] / temperature, tss[positive])


def train_fit(
    arm: str,
    seed: int,
    epochs: int = EPOCHS,
    sets: tuple = (TRAIN, VALIDATION),
    observe=None,
    tss_weight: float | None = None,
) -> dict[str, Any]:
    """One fit with the R-644 loop: seed, build, seed, Adam, fixed epochs; epoch `epochs` is read.

    v5 arms (C7) add `tss_weight` (default TSS_WEIGHT) times the TSS term on the positive
    training rows; the model is the v4 one. `tss_weight=0` gives the v4 fit of the same arm.
    """
    import torch
    from torch import nn

    from capsprom.models import pgcaps
    from capsprom.models.pgcaps import build_arm, sigma70_tss_set
    from capsprom.models.pgcaps_v2 import build_arm_v2
    from capsprom.models.pgcaps_v3 import build_arm_v3
    from capsprom.models.pgcaps_v4 import build_arm_v4
    from capsprom.models.spacing_caps import one_hot

    torch.set_num_threads(1)
    (train_rows, train_seed), (valid_rows, valid_seed) = sets
    train_sequences, train_labels, train_records = sigma70_tss_set(train_rows, seed=train_seed)
    valid_sequences, valid_labels, valid_records = sigma70_tss_set(valid_rows, seed=valid_seed)
    x, y = one_hot(train_sequences), torch.tensor(train_labels, dtype=torch.float32)
    xv = one_hot(valid_sequences)
    tss = torch.tensor(train_records["tss"])
    weight = None
    if arm.endswith(("v5", "v5m")):  # C7 on the v4 model
        weight = TSS_WEIGHT if tss_weight is None else tss_weight
    elif tss_weight is not None:
        raise ValueError("tss_weight is a v5 setting")
    name = arm.replace("v5", "v4")
    torch.manual_seed(seed)
    if name.endswith(("v4", "v4m")):
        model = build_arm_v4(name)
    elif name.endswith(("v3", "v3m")):
        model = build_arm_v3(name)
    else:
        model = build_arm_v2(name) if name.endswith("v2") else build_arm(name)
    torch.manual_seed(seed)
    optimizer, loss = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE), nn.BCEWithLogitsLoss()
    captured = {}
    if weight is not None:  # the C4 output with its graph; |squash| of it is the promoter length
        model.promoter_scale.register_forward_hook(
            lambda module, inputs, output: captured.update(normalised=output)
        )
    if observe:  # diagnostics only (R-710 D0); fits never pass it
        observe(model, 0)
    trace = []
    for epoch in range(1, epochs + 1):
        order, total, parts = torch.randperm(len(y)), 0.0, [0.0, 0.0]
        model.train()
        for start in range(0, len(y), BATCH):
            batch = order[start : start + BATCH]
            optimizer.zero_grad()
            value = loss(model(x[batch]), y[batch])
            if weight is not None:
                lengths = pgcaps.squash(captured["normalised"]).norm(dim=-1)
                term = tss_loss(lengths, tss[batch], y[batch] > 0.5)
                parts[0] += value.item() * len(batch)
                parts[1] += term.item() * len(batch)
                value = value + weight * term
            value.backward()
            optimizer.step()
            total += value.item() * len(batch)
        model.eval()
        evaluation = _evaluate(model, xv, valid_labels, valid_records)
        row = {"epoch": epoch, "loss": total / len(y), "accuracy": evaluation["accuracy"]}
        row["class_saturation"] = evaluation["class_saturation"]
        if weight is not None:
            row["bce"], row["tss_loss"] = parts[0] / len(y), parts[1] / len(y)
        for key in ("delta", "sigma", "promoter_saturation", "promoter_scale",
                    "raw_norm_quantiles", "normalised_norm_quantiles", "promoter_batch_scale",
                    "agreement_share", "class_scale", "class_batch_scale",
                    "class_raw_norm_quantiles", "class_normalised_norm_quantiles"):  # fmt: skip
            if key in evaluation:
                row[key] = evaluation[key]
        trace.append(row)
        if observe:
            observe(model, epoch)
    final = evaluation
    fixed_map = final["row_distance"] is None or final["row_distance"] < COLLAPSE_ROW_DISTANCE
    final["collapsed"] = bool(final["accuracy"] <= COLLAPSE_ACCURACY and fixed_map)
    final["first_epoch_above_08"] = next(
        (row["epoch"] for row in trace if row["accuracy"] > 0.8), None
    )
    result = {"arm": arm, "seed": seed, "epochs": epochs, "final": final, "trace": trace}
    if weight is not None:
        result["tss_weight"], result["tss_temperature"] = weight, TSS_TEMPERATURE
    return result


def _norm_snapshot(model, x) -> dict[str, list[float]]:
    """Quantiles (5, 50, 95) of the pre-squash promoter norm, promoter length and class lengths."""
    import torch

    from capsprom.models import pgcaps

    levels, captured = torch.tensor([0.05, 0.5, 0.95]), {}
    original, state = pgcaps.squash, torch.get_rng_state()

    def recording_squash(vectors, *args, **kwargs):  # pgcaps.squash is only the promoter squash
        captured["pre_squash"] = vectors.norm(dim=-1)
        return original(vectors, *args, **kwargs)

    hook = model.head.register_forward_hook(
        lambda module, inputs, output: captured.update(
            promoter=inputs[0].norm(dim=-1), classes=output.norm(dim=-1)
        )
    )
    pgcaps.squash = recording_squash
    try:
        model.eval()
        with torch.no_grad():
            model(x)
    finally:
        pgcaps.squash = original
        hook.remove()
        torch.set_rng_state(state)
    return {
        key: torch.quantile(value.flatten(), levels).tolist() for key, value in captured.items()
    }


def norm_diagnostic(arm: str = "PG2v2", seed: int = 0, epochs: int = 10,
                    sets: tuple = (TRAIN, VALIDATION), at: tuple = (0, 1, 10)) -> dict[str, Any]:  # fmt: skip
    """Diagnostic D0 of the v3 draft (R-710): norms at epochs `at`, gradient norms in epoch 1."""
    from capsprom.models.pgcaps import sigma70_tss_set
    from capsprom.models.spacing_caps import one_hot

    xv = one_hot(sigma70_tss_set(sets[1][0], seed=sets[1][1])[0])
    first_epoch_steps = math.ceil(sets[0][0] / BATCH)
    snapshots, gradients = {}, {"delta_unit": [], "sigma_unit": []}

    def observe(model, epoch):
        if epoch == 0:
            for name, values in gradients.items():
                getattr(model, name).register_hook(
                    lambda grad, values=values: values.append(grad.norm().item())
                    if len(values) < first_epoch_steps else None
                )  # fmt: skip
        if epoch in at:
            snapshots[str(epoch)] = _norm_snapshot(model, xv)

    fit = train_fit(arm, seed, epochs, sets, observe=observe)
    return {"arm": arm, "seed": seed, "epochs": epochs, "snapshots": snapshots,
            "epoch1_gradient_norm": gradients, "trace": fit["trace"]}  # fmt: skip


def tss_offsets(arm: str = "PG2v4", seed: int = 0, epochs: int = EPOCHS,
                sets: tuple = (TRAIN, VALIDATION), init_delta: list[float] | None = None,
                shifts: tuple = ()) -> dict[str, Any]:  # fmt: skip
    """Signed TSS error (argmax_t minus true TSS) on accepted validation positives (R-741).

    `init_delta` (nt) replaces the delta start; `shifts` (nt) adds each to every delta after the
    last epoch and records the validation loss and median signed error, to test shift invariance.
    """
    import torch

    from capsprom.models.pgcaps import sigma70_tss_set
    from capsprom.models.spacing_caps import one_hot

    sequences, labels, records = sigma70_tss_set(sets[1][0], seed=sets[1][1])
    xv, rows, shifted = one_hot(sequences), [], {}
    positive = labels == 1

    def observe(model, epoch):
        if epoch == 0 and init_delta is not None:
            with torch.no_grad():
                model.delta_unit.copy_(torch.tensor(init_delta) / 40.0)
        if epoch == epochs:
            model.eval()
            with torch.no_grad():
                accepted = model(xv).numpy() > 0
            hit = (labels == 1) & accepted
            predicted = model.last_tss.numpy()
            rows.extend(
                {"spacer": int(records["spacer"][i]), "tss": int(records["tss"][i]),
                 "predicted": int(predicted[i]), "decoy": bool(records["decoy_start"][i] >= 0)}
                for i in np.flatnonzero(hit)
            )  # fmt: skip
            start = model.delta_unit.detach().clone() if shifts else None
            for k in shifts:
                with torch.no_grad():
                    model.delta_unit.copy_(start + k / 40.0)
                    logits = model(xv)
                    value = torch.nn.functional.binary_cross_entropy_with_logits(
                        logits, torch.tensor(labels, dtype=torch.float32)
                    )
                error = model.last_tss.numpy()[positive] - records["tss"][positive]
                shifted[str(k)] = {
                    "loss": value.item(),
                    "median_signed_error": float(np.median(error)),
                }
            if shifts:
                with torch.no_grad():
                    model.delta_unit.copy_(start)

    fit = train_fit(arm, seed, epochs, sets, observe=observe)
    signed = np.array([row["predicted"] - row["tss"] for row in rows])
    summary = _signed_summary(signed, np.array([row["spacer"] for row in rows]))
    if len(signed):
        summary["counts"] = {str(v): int(c) for v, c in zip(*np.unique(signed, return_counts=True))}
    return {"arm": arm, "seed": seed, "epochs": epochs, "final": fit["final"],
            "signed_error": summary, "shift_test": shifted, "init_delta": init_delta, "rows": rows}  # fmt: skip


def _fit_job(arm: str, seed: int, root: str, stage: str = "v1") -> str:
    result = train_fit(arm, seed)
    result["contract_sha256"] = STAGES[stage]["sha256"]
    write_json_atomic(fit_path(Path(root), arm, seed), result)
    return f"{arm}_seed{seed}"


def v1_run_folder(v1_root: Path | None) -> Path:
    """The returned v1 run (readout.json and fits/), checked against the readout of R-690."""
    if v1_root is None:
        raise ValueError("v2 needs the v1 run folder (readout.json and fits/)")
    if sha256_file(v1_root / "readout.json") != V1_READOUT_SHA256:
        raise ValueError(f"{v1_root} is not the v1 run of R-690")
    return v1_root


def reuse_pg1(root: Path, v1_root: Path, rerun=None) -> dict[str, Any]:
    """Rerun PG1 seed 0, match the v1 fit within 1e-12, then copy the ten v1 PG1 fits."""
    fresh = (rerun or train_fit)("PG1", 0)["final"]
    reference = json.loads(fit_path(v1_root, "PG1", 0).read_text(encoding="utf-8"))["final"]
    gaps = {key: abs(fresh[key] - reference[key]) for key in EQUIVALENCE_KEYS}
    if any(gap > BOUND_TOLERANCE for gap in gaps.values()):
        raise ValueError(f"PG1 seed 0 does not reproduce the v1 fit: {gaps}")
    for seed in SEEDS:
        target = fit_path(root, "PG1", seed)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fit_path(v1_root, "PG1", seed), target)
    return {"rerun_seed": 0, "gaps": gaps, "copied": len(SEEDS)}


def run(root: Path, workers: int, release: Path | None, stage: str = "v1",
        v1_root: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """Train the pending fits; the contract keeps training closed, so a release must open it."""
    from capsprom.recon_global import check_release

    load_contract(stage)
    sha = STAGES[stage]["sha256"]
    if release is None:
        raise ValueError("training is closed in the contract and no release was given")
    release_sha256 = check_release(release, "contract_sha256", sha, "training_enabled")
    state_path = root / "plan_state.json"
    plan = json.loads(state_path.read_text(encoding="utf-8"))
    if plan["contract_sha256"] != sha:
        raise ValueError("the plan was prepared under another contract")
    if plan.setdefault("release_sha256", release_sha256) != release_sha256:
        raise ValueError("the plan was started under another release")
    if stage != "v1" and "pg1_reuse" not in plan:
        plan["pg1_reuse"] = reuse_pg1(root, v1_run_folder(v1_root))
        write_json_atomic(state_path, plan)
    for unit in plan["units"]:  # a fit file written before an interruption counts as done
        arm, seed = unit.rsplit("_seed", 1)
        if fit_path(root, arm, int(seed)).exists():
            plan["units"][unit] = "done"
    pending = [
        unit.rsplit("_seed", 1) for unit, status in plan["units"].items() if status != "done"
    ]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_fit_job, arm, int(seed), str(root), stage) for arm, seed in pending]
        for future in as_completed(futures):
            plan["units"][future.result()] = "done"
            write_json_atomic(state_path, plan)
    write_json_atomic(state_path, plan)
    return plan


def gate(
    fits: dict[str, dict[int, dict[str, Any]]], tested: tuple[str, ...] = ("PG2", "PG2p")
) -> dict[str, Any]:
    """Apply the contract gate to the tested arms; `fits[arm][seed]` is a fit's `final` block."""
    reference = fits["PG1"]
    ceiling = median(fit["mcc"] for fit in reference.values()) >= GATE["ceiling"] - BOUND_TOLERANCE
    report = {
        "pg1_median_mcc": median(fit["mcc"] for fit in reference.values()),
        "pg1_at_ceiling": ceiling,
    }
    for arm in tested:
        runs = fits[arm]
        collapses = sum(fit["collapsed"] for fit in runs.values())
        gain = median(runs[s]["mcc"] - reference[s]["mcc"] for s in runs)
        bound = GATE["ceiling_floor"] if ceiling else GATE["min_mcc_gain"]
        shares = [fit["tss_share_within"] for fit in runs.values() if not fit["collapsed"]]
        tss = median(shares) if shares else 0.0
        checks = {
            "G1_no_collapse": collapses <= GATE["max_collapses"],
            "G2_spacing": gain >= bound - BOUND_TOLERANCE,
            "G3_tss": tss >= GATE["min_tss_share"] - BOUND_TOLERANCE,
        }
        report[arm] = {"collapses": collapses, "median_mcc_gain_vs_pg1": gain, "g2_bound": bound,
                       "median_tss_share": tss, **checks, "pass": all(checks.values())}  # fmt: skip
    return report


def _read_fits(root: Path, arms: tuple[str, ...], sha: dict[str, str]) -> dict[str, dict]:
    fits = {arm: {} for arm in arms}
    for arm in arms:
        for seed in SEEDS:
            path = fit_path(root, arm, seed)
            if not path.exists():
                raise FileNotFoundError(f"{path} is missing; the readout needs every fit")
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["contract_sha256"] != sha[arm]:
                raise ValueError(f"{path} was run under another contract")
            fits[arm][seed] = record["final"]
    return fits


def readout(root: Path, stage: str = "v1", v1_root: Path | None = None) -> dict[str, Any]:
    tested, descriptive = STAGES[stage]["tested"], STAGES[stage].get("descriptive", ())
    arms = ("PG1", *tested, *descriptive)
    sha = {arm: STAGES[stage]["sha256"] for arm in tested + descriptive} | {"PG1": CONTRACT_SHA256}
    fits = _read_fits(root, arms, sha)
    keys = ("accuracy", "mcc", "one_box_rejection", "decoy_positive_acceptance", "class_saturation")
    summary = {
        arm: {
            key: median(values)
            if (values := [f[key] for f in fits[arm].values() if f[key] is not None])
            else None
            for key in keys
        }  # fmt: skip
        for arm in arms
    }
    for arm in arms:
        epochs = [
            fit["first_epoch_above_08"] for fit in fits[arm].values() if fit["first_epoch_above_08"]
        ]
        summary[arm]["median_first_epoch_above_08"] = median(epochs) if epochs else None
        summary[arm]["collapses"] = sum(fit["collapsed"] for fit in fits[arm].values())
    length, presence = tested
    presence_vs_length = {
        key: median(fits[presence][s][key] - fits[length][s][key] for s in SEEDS)
        for key in ("mcc", "tss_share_within", "accuracy")
    }
    result = {"contract_sha256": STAGES[stage]["sha256"], "summary": summary,
              f"{presence.lower()}_minus_{length.lower()}": presence_vs_length,
              "gate": gate(fits, tested)}  # fmt: skip
    if descriptive:  # the gate quantities, read and not gated; MCC minus the first tested arm
        result["descriptive"] = {
            arm: gate(fits, (arm,))[arm]
            | {f"mcc_minus_{tested[0].lower()}": {
                str(s): fits[arm][s]["mcc"] - fits[tested[0]][s]["mcc"] for s in SEEDS}}
            for arm in descriptive
        }  # fmt: skip
    if stage != "v1":  # descriptive, per seed, against the v1 arms (contract readout)
        counterpart = STAGES[stage]["v1_counterpart"]
        old = _read_fits(v1_run_folder(v1_root), tuple(counterpart.values()),
                         dict.fromkeys(counterpart.values(), CONTRACT_SHA256))  # fmt: skip
        result["versus_v1"] = {
            arm: {
                str(s): {
                    "mcc": fits[arm][s]["mcc"] - old[counterpart[arm]][s]["mcc"],
                    "tss_share_within": fits[arm][s]["tss_share_within"]
                    - old[counterpart[arm]][s]["tss_share_within"],
                    "collapsed_v1_v2": [
                        old[counterpart[arm]][s]["collapsed"],
                        fits[arm][s]["collapsed"],
                    ],
                }
                for s in SEEDS
            }
            for arm in tested
        }
    write_json_atomic(root / "readout.json", result)
    return result
