"""PGCaps trio pilot v1 (configs/pgcaps_trio_pilot_v1.yaml; R-775, R-790, R-791).

The v5 PGCaps arms (PG2v5, PG2pv5, descriptive PG2v5m) and their reference PG1 on the shared trio's
inner folds, against W0 of pilot W, whose 75 fold jobs are reused after one of them is rerun on the
pilot's host and matched within 1e-12 (`check_anchor`). A fold job trains on four inner folds and
selects the epoch on the fifth (validation MCC at threshold 0.5, the engine's tie rule) with the G3
rules (50 epochs, patience 15), Adam 0.01 and batch 128. Every training window is shifted by a
fresh s in -10..+10 per epoch (N-padded, both classes), and the TSS term C7 (lambda 1, tau 0.1)
targets index 60 + s on positive rows. Rows come from the contract-v2 materialized training file;
no test row is read. `decide` applies the contract's labels; `diagnose` trains nothing and reads the
TSS estimate, the geometry and the shift test from each fold's best checkpoint on its validation rows.
"""

from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path
from typing import Any, Mapping

from .data.loading import sha256_file
from .final_fit_pilot import FOLDS, check_pilot_release
from .modeling_pilot_q import LOCK_KEYS, PilotQ, _load, fit_config, materialized_inputs, unit_key, with_anchor
from .modeling_pilot_u import read_rows
from .pgcaps_synthetic import TSS_TEMPERATURE, TSS_TOLERANCE, TSS_WEIGHT, mcc, tss_loss
from .state import write_json_atomic
from .stem_norm_pilot import COLLAPSE_MCC

CONTRACT_SHA256 = "0fb03d1f07385d22271392b2b67bc5706a5d7898ef846cdda16d5d242af35f28"  # R-791
ANCHOR_ARM = "W0"
ARMS = ("PG1", "PG2v5", "PG2pv5", "PG2v5m")
TESTED, DESCRIPTIVE = ("PG2v5", "PG2pv5"), ("PG2v5m",)
SEEDS = (42, 43, 44, 45, 46)
READ_DATASETS = ("cdbprom-chlamydophila-pneumoniae.orig-common-v1", "cnnprom-ecoli-sigma70.orig-common-v1")
ANCHOR_CHECK = {"dataset_id": READ_DATASETS[0], "seed": 42, "fold": 0}
UNPINNED_ON_HOST = ("synthetic_readout",)  # a record of R-773; checked where present, never read
TSS_INDEX, MAX_SHIFT, SHIFT_TEST = 60, 10, (-10, -5, 5, 10)
LENGTH, BATCH, LEARNING_RATE = 81, 128, 0.01
MAXIMUM_EPOCHS, PATIENCE = 50, 15
TIE = 1e-12
SATURATED = 0.95


# ---- contract and plan ----------------------------------------------------------------------------


def load_pilot(config_path: Path, root: Path) -> PilotQ:
    """Load the approved contract; check its hash, pins, arms, seeds and the G3 locks of its datasets."""

    sha = sha256_file(config_path)
    if sha != CONTRACT_SHA256:
        raise ValueError("the trio pilot contract differs from the approved one (R-791)")
    config = _load(config_path)
    inputs = config["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        path = root / inputs[key]
        if not path.exists() and key in UNPINNED_ON_HOST:
            continue
        if sha256_file(path) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    if list(config["design"]["arms"]) != [ANCHOR_ARM, *ARMS] or tuple(config["design"]["seeds"]) != SEEDS:
        raise ValueError("the contract's arms or seeds differ from the runner's")
    record = json.loads((root / inputs["g3_lock_record"]).read_text(encoding="utf-8"))
    if record["study_contract_sha256"] != inputs["g3_study_contract_sha256"]:
        raise ValueError("the lock record belongs to another G3 study contract")
    locks = {
        entry["dataset_id"]: {k: record["datasets"][entry["dataset_id"]]["config"][k] for k in LOCK_KEYS}
        for entry in config["design"]["datasets"]
    }
    anchor = {"plan_state": inputs["anchor_plan"], "plan_state_sha256": inputs["anchor_plan_sha256"], "arm": ANCHOR_ARM}
    return PilotQ(config_path, sha, {**config, "anchor": anchor}, locks, root / "outputs" / config_path.stem)


def gate(pilot: PilotQ, release_path: Path | None) -> str:
    """Every training step needs a release that opens this contract's training and nothing else."""

    if release_path is None:
        raise ValueError("the trio pilot is blocked by its contract and no release was given")
    return check_pilot_release(release_path, pilot.sha256)


def prepare(pilot: PilotQ, root: Path, output_dir: Path) -> dict[str, Any]:
    """A new plan: the contract, locks and materialized files, the PGCaps units, and W0's pinned units."""

    plan_path = output_dir / "plan_state.json"
    if plan_path.exists():
        raise FileExistsError(f"{plan_path} exists; a pilot plan is never rebuilt")
    files = materialized_inputs(pilot, root)
    datasets = [{"dataset_id": d, "lock": dict(pilot.locks[d]), "files": dict(files[d])} for d in pilot.locks]
    units = [
        {"key": unit_key(d["dataset_id"], arm, seed), "dataset_id": d["dataset_id"], "arm": arm, "seed": seed,
         "jobs": {f"fold{k}": {"status": "pending"} for k in FOLDS}}
        for d in datasets for arm in ARMS for seed in SEEDS
    ]  # fmt: skip
    plan = with_anchor({"config_sha256": pilot.sha256, "datasets": datasets, "units": units}, pilot, root)
    plan["anchor_check"] = {"status": "pending", **ANCHOR_CHECK}
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(plan_path, plan)
    return plan


def _plan(pilot: PilotQ, output_dir: Path) -> dict[str, Any]:
    plan = json.loads((output_dir / "plan_state.json").read_text(encoding="utf-8"))
    if plan["config_sha256"] != pilot.sha256:
        raise ValueError("pilot plan and config hashes differ")
    return plan


def check_anchor(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None,
                 device: str | None = None, fit_factory=None) -> dict[str, Any]:  # fmt: skip
    """Rerun one W0 fold job of pilot W on this host; it must match the pinned plan within 1e-12."""

    from .modeling_pilot_w import load_pilot as load_pilot_w, make_w_fit
    from .recon_global import config_key

    gate(pilot, release_path)
    plan = _plan(pilot, output_dir)
    anchor = json.loads((root / pilot.config["anchor"]["plan_state"]).read_text(encoding="utf-8"))
    pilot_w = load_pilot_w(root / pilot.config["inputs"]["anchor_contract"], root)
    dataset_id, seed, fold = ANCHOR_CHECK["dataset_id"], ANCHOR_CHECK["seed"], ANCHOR_CHECK["fold"]
    unit = next(u for u in anchor["units"] if (u["arm"], u["dataset_id"], u["seed"]) == (ANCHOR_ARM, dataset_id, seed))
    lock = next(d["lock"] for d in anchor["datasets"] if d["dataset_id"] == dataset_id)
    fit = (fit_factory or make_w_fit)(pilot_w, root, anchor, unit, output_dir / "anchor_check", device=device)
    config = fit_config(lock, ANCHOR_ARM, seed)
    fit(config, dataset_id, fold)
    job_dir = fit.output_dir / "jobs" / config_key(config) / dataset_id / f"fold-{fold}"
    result = json.loads((job_dir / "result.json").read_text(encoding="utf-8"))
    expected = unit["jobs"][f"fold{fold}"]
    passed = int(result["best_epoch"]) == int(expected["best_epoch"]) and abs(
        float(result["best_validation_mcc"]) - float(expected["best_validation_mcc"])
    ) <= TIE
    plan["anchor_check"] = {"status": "passed" if passed else "failed", **ANCHOR_CHECK,
                            "best_epoch": result["best_epoch"], "best_validation_mcc": result["best_validation_mcc"],
                            "expected_best_epoch": expected["best_epoch"],
                            "expected_best_validation_mcc": expected["best_validation_mcc"]}  # fmt: skip
    write_json_atomic(output_dir / "plan_state.json", plan)
    if not passed:
        raise RuntimeError("W0 does not reproduce on this host; the run stops (contract anchor_equivalence)")
    return plan["anchor_check"]


# ---- training -------------------------------------------------------------------------------------


def build_model(arm: str):
    """PG1 is the R-644 model; the v5 arms are the v4 models, C7 being a loss term."""

    from .models.pgcaps import build_arm
    from .models.pgcaps_v4 import build_arm_v4

    if arm == "PG1":
        return build_arm("PG1")
    if arm not in ARMS:
        raise ValueError(f"unknown trio arm {arm}")
    return build_arm_v4(arm.replace("v5", "v4"))


def shift_windows(x, shifts):
    """Move each window's content by s positions ([B, 4, L]; s > 0 moves it right); vacated
    positions are N (all-zero channels)."""

    import torch

    length = x.shape[-1]
    index = torch.arange(length, device=x.device) - shifts.to(x.device)[:, None]
    valid = (index >= 0) & (index < length)
    gathered = x.gather(2, index.clamp(0, length - 1)[:, None, :].expand(-1, x.shape[1], -1))
    return gathered * valid[:, None, :].to(x.dtype)


def _promoter_hook(model, captured: dict):
    """The C4 output with its graph; the squash of it has the promoter lengths C7 reads."""

    return model.promoter_scale.register_forward_hook(lambda m, i, out: captured.update(normalised=out))


def _scores(model, x, *, captured: dict | None = None):
    """Logits in batches (evaluation mode), and the promoter lengths when a hook fills `captured`."""

    import torch

    from .models import pgcaps

    logits, lengths = [], []
    with torch.no_grad():
        for start in range(0, len(x), BATCH):
            logits.append(model(x[start : start + BATCH]))
            if captured is not None:
                lengths.append(pgcaps.squash(captured["normalised"]).norm(dim=-1))
    return torch.cat(logits), (torch.cat(lengths) if lengths else None)


def train_job(arm: str, seed: int, rows: list[tuple[str, int, int]], fold: int, job_dir: Path, *,
              device: str = "cpu", maximum_epochs: int = MAXIMUM_EPOCHS, patience: int = PATIENCE,
              tags: Mapping[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """One fold job; writes best.pt and result.json atomically and returns the result."""

    import torch
    from torch import nn

    from .models import pgcaps
    from .models.spacing_caps import one_hot

    train = [(x, y) for x, y, f in rows if f != fold]
    valid = [(x, y) for x, y, f in rows if f == fold]
    x = one_hot([s for s, _ in train]).to(device)
    y = torch.tensor([v for _, v in train], dtype=torch.float32, device=device)
    xv = one_hot([s for s, _ in valid]).to(device)
    yv = torch.tensor([v for _, v in valid], dtype=torch.float32, device=device)
    labels_v = yv.long().cpu().numpy()
    torch.manual_seed(seed)
    model = build_model(arm).to(device)
    torch.manual_seed(seed)
    optimizer, bce = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE), nn.BCEWithLogitsLoss()
    shift_draws = torch.Generator().manual_seed(seed)
    c7 = arm != "PG1"
    captured: dict = {}
    hook = _promoter_hook(model, captured) if c7 else None
    if device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()
    job_dir.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, Any]] = []
    best = {"epoch": 0, "mcc": -1.0, "loss": float("inf")}
    stale = 0
    for epoch in range(1, maximum_epochs + 1):
        started = time.perf_counter()
        order = torch.randperm(len(y))
        shifts = torch.randint(-MAX_SHIFT, MAX_SHIFT + 1, (len(y),), generator=shift_draws)
        model.train()
        sums = [0.0, 0.0, 0.0]
        for start in range(0, len(y), BATCH):
            batch = order[start : start + BATCH]
            moved = shifts[batch].to(device)
            optimizer.zero_grad()
            class_loss = bce(model(shift_windows(x[batch.to(device)], moved)), y[batch.to(device)])
            value = class_loss
            if c7:
                lengths = pgcaps.squash(captured["normalised"]).norm(dim=-1)
                term = tss_loss(lengths, TSS_INDEX + moved, y[batch.to(device)] > 0.5, TSS_TEMPERATURE)
                value = class_loss + TSS_WEIGHT * term
                sums[2] += term.item() * len(batch)
            value.backward()
            optimizer.step()
            sums[0] += value.item() * len(batch)
            sums[1] += class_loss.item() * len(batch)
        model.eval()
        logits, _ = _scores(model, xv)
        validation_loss = float(bce(logits, yv))
        validation_mcc = mcc(labels_v, (logits > 0).long().cpu().numpy())
        row = {"epoch": epoch, "training_loss": sums[0] / len(y), "training_bce": sums[1] / len(y),
               "validation_loss": validation_loss, "validation_mcc": validation_mcc,
               "seconds": time.perf_counter() - started}  # fmt: skip
        if c7:
            row["training_tss_loss"] = sums[2] / len(y)
        history.append(row)
        if validation_mcc > best["mcc"] or (validation_mcc == best["mcc"] and validation_loss < best["loss"]):
            best = {"epoch": epoch, "mcc": validation_mcc, "loss": validation_loss}
            stale = 0
            temporary = job_dir / "best.pt.tmp"
            torch.save({"model_state": model.state_dict(), "epoch": epoch}, temporary)
            os.replace(temporary, job_dir / "best.pt")
        else:
            stale += 1
        if stale >= patience:
            break
    if hook is not None:
        hook.remove()
    result = {
        "arm": arm, "seed": seed, "fold": fold, "best_epoch": best["epoch"], "best_validation_mcc": best["mcc"],
        "best_validation_loss": best["loss"], "epochs_completed": len(history), "history": history,
        "trainable_parameters": sum(p.numel() for p in model.parameters() if p.requires_grad),
        "seconds_per_epoch": statistics.fmean(h["seconds"] for h in history),
        "peak_gpu_memory_bytes": torch.cuda.max_memory_allocated() if device.startswith("cuda") else None,
        "training_rows": len(train), "validation_rows": len(valid),
        "settings": {"learning_rate": LEARNING_RATE, "batch": BATCH, "maximum_epochs": maximum_epochs,
                     "patience": patience, "max_shift": MAX_SHIFT, "tss_index": TSS_INDEX,
                     "tss_weight": TSS_WEIGHT if c7 else None, "tss_temperature": TSS_TEMPERATURE if c7 else None},
        **dict(tags or {}),
    }  # fmt: skip
    write_json_atomic(job_dir / "result.json", result)
    return result


def job_dir(output_dir: Path, unit: Mapping[str, Any], fold: int) -> Path:
    return output_dir / "units" / unit["key"] / f"fold-{fold}"


def run_queue(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None,
              limit: int | None = None, device: str | None = None) -> list[str]:  # fmt: skip
    """Run pending PGCaps units in plan order after the W0 check passed; plan rewritten after each job."""

    release_sha256 = gate(pilot, release_path)
    plan = _plan(pilot, output_dir)
    if plan["anchor_check"]["status"] != "passed":
        raise ValueError("the W0 equivalence check has not passed on this host")
    device = device or str(pilot.config["design"]["host"]["device"])
    rows: dict[str, list] = {}
    pending = [u for u in plan["units"] if u["arm"] in ARMS and any(j["status"] != "completed" for j in u["jobs"].values())]
    for unit in pending[:limit]:
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        if dataset["dataset_id"] not in rows:
            rows = {dataset["dataset_id"]: read_rows(root, dataset["files"])}  # one dataset in memory
        for fold in FOLDS:
            job = unit["jobs"][f"fold{fold}"]
            if job["status"] == "completed":
                continue
            result = train_job(unit["arm"], int(unit["seed"]), rows[dataset["dataset_id"]], fold,
                               job_dir(output_dir, unit, fold), device=device,
                               tags={"pilot_config_sha256": pilot.sha256, "release_sha256": release_sha256,
                                     "dataset_id": unit["dataset_id"]})  # fmt: skip
            job.update(status="completed", best_epoch=result["best_epoch"],
                       best_validation_mcc=result["best_validation_mcc"],
                       epochs_completed=result["epochs_completed"])  # fmt: skip
            write_json_atomic(output_dir / "plan_state.json", plan)
    return [u["key"] for u in pending[:limit]]


def timing_probe(pilot: PilotQ, root: Path, output_dir: Path, *, release_path: Path | None, epochs: int = 2,
                 device: str | None = None) -> dict[str, Any]:  # fmt: skip
    """PG2v5, seed 42, fold 0 for a few epochs per dataset, outside the plan; seconds per epoch only."""

    gate(pilot, release_path)
    files = materialized_inputs(pilot, root)
    device = device or str(pilot.config["design"]["host"]["device"])
    report = {}
    for dataset_id in pilot.locks:
        result = train_job("PG2v5", SEEDS[0], read_rows(root, files[dataset_id]), 0,
                           output_dir / "timing_probe" / dataset_id, device=device, maximum_epochs=epochs)  # fmt: skip
        report[dataset_id] = {key: result[key] for key in ("seconds_per_epoch", "peak_gpu_memory_bytes",
                                                           "training_rows", "trainable_parameters")}  # fmt: skip
        report[dataset_id]["estimated_hours_for_100_fits_at_50_epochs"] = result["seconds_per_epoch"] * 50 * 100 / 3600
    write_json_atomic(output_dir / "timing_probe" / "timing.json", report)
    return report


# ---- decision -------------------------------------------------------------------------------------


def label(values: Mapping[str, float | None], delta: float) -> str | None:
    """'beats the lock' at >= +delta on every read dataset, 'reaches the lock' at >= -delta, else below."""

    if not values or None in values.values():
        return None
    if all(v >= delta - TIE for v in values.values()):
        return "beats the lock"
    return "reaches the lock" if all(v >= -delta - TIE for v in values.values()) else "below the lock"


def decide(plan: Mapping[str, Any], config: Mapping[str, Any], output_dir: Path | None = None) -> dict[str, Any]:
    """The contract's labels on completed units, with collapses and (PGCaps arms) late starts."""

    from .dropout_pilot import curve_facts

    delta = float(config["decision"]["delta_mcc"])
    datasets = [d["dataset_id"] for d in plan["datasets"]]
    means: dict[tuple[str, str], dict[int, float]] = {}
    collapses: dict[str, dict[str, int]] = {}
    late: dict[str, int] = {}
    for unit in plan["units"]:
        jobs = unit["jobs"].values()
        if any(j["status"] != "completed" for j in jobs):
            continue
        arm, dataset = unit["arm"], unit["dataset_id"]
        means.setdefault((dataset, arm), {})[int(unit["seed"])] = statistics.fmean(
            float(j["best_validation_mcc"]) for j in jobs)  # fmt: skip
        counts = collapses.setdefault(arm, {})
        counts[dataset] = counts.get(dataset, 0) + sum(float(j["best_validation_mcc"]) < COLLAPSE_MCC for j in jobs)
        if output_dir is not None and arm in ARMS:
            for fold in FOLDS:
                path = job_dir(output_dir, unit, fold) / "result.json"
                if path.exists():
                    history = json.loads(path.read_text(encoding="utf-8"))["history"]
                    late[f"{arm}/{dataset}"] = late.get(f"{arm}/{dataset}", 0) + int(curve_facts(history)["late_start"])

    def paired(dataset: str, a: str, b: str) -> float | None:
        cells = means.get((dataset, a), {}), means.get((dataset, b), {})
        seeds = sorted(set(cells[0]) & set(cells[1]))
        return statistics.median(cells[0][s] - cells[1][s] for s in seeds) if seeds else None

    readings = {f"{arm}_vs_W0": (arm, ANCHOR_ARM) for arm in ARMS}
    readings["pose_agreement_adds"] = ("PG2v5", "PG1")
    differences = {name: {d: paired(d, a, b) for d in datasets} for name, (a, b) in readings.items()}
    labels: dict[str, str | None] = {}
    for name, (a, b) in readings.items():
        labels[name] = label({d: differences[name][d] for d in READ_DATASETS}, delta)
        if b == ANCHOR_ARM and labels[name] is not None and any(
            collapses.get(a, {}).get(d, 0) > collapses.get(ANCHOR_ARM, {}).get(d, 0) for d in datasets
        ):
            labels[name] = "below the lock"  # the collapse guard
    tested = [labels[f"{arm}_vs_W0"] for arm in TESTED]
    return {
        "delta_mcc": delta,
        "read_datasets": list(READ_DATASETS),
        "median_differences": differences,
        "labels": labels,
        "descriptive_readings": [f"{arm}_vs_W0" for arm in (*DESCRIPTIVE, "PG1")],
        "supports_next_stage": None if None in tested else any(v != "below the lock" for v in tested),
        "collapses": collapses,
        "late_starts": late if output_dir is not None else None,
        "anchor_check": plan.get("anchor_check"),
    }


# ---- diagnostics ----------------------------------------------------------------------------------


def _median(values) -> float | None:
    values = [float(v) for v in values if v == v]
    return statistics.median(values) if values else None


def tss_summary(estimates, target: int) -> dict[str, Any]:
    signed = [int(e) - target for e in estimates]
    if not signed:
        return {"rows": 0, "share_within_2": None, "signed_median": None}
    return {"rows": len(signed), "share_within_2": sum(abs(s) <= TSS_TOLERANCE for s in signed) / len(signed),
            "signed_median": statistics.median(signed)}  # fmt: skip


def pgcaps_job_diagnostics(model, valid: list[tuple[str, int]], device: str = "cpu",
                           shifts: tuple[int, ...] = SHIFT_TEST) -> dict[str, Any]:  # fmt: skip
    """At the best epoch, on validation rows: MCC, TSS estimate, geometry, saturation, BCE and L_tss,
    and the shift test."""

    import torch

    from .models.spacing_caps import one_hot

    x = one_hot([s for s, _ in valid]).to(device)
    labels = torch.tensor([v for _, v in valid], device=device)
    c7 = hasattr(model, "promoter_scale")
    captured: dict = {}
    hooks = [_promoter_hook(model, captured)] if c7 else []
    head_lengths: list = []
    if getattr(model, "head", None) is not None:
        hooks.append(model.head.register_forward_hook(lambda m, i, out: head_lengths.append(out.norm(dim=-1))))
    model.eval()
    out: dict[str, Any] = {"rows": len(valid)}
    for shift in (0, *shifts):
        moved = torch.full((len(x),), shift, dtype=torch.long, device=device)
        head_lengths.clear()
        logits, lengths = _scores(model, shift_windows(x, moved), captured=captured if c7 else None)
        predictions = (logits > 0).long()
        entry: dict[str, Any] = {"validation_mcc": mcc(labels.cpu().numpy(), predictions.cpu().numpy())}
        if c7:
            accepted = (labels == 1) & (predictions == 1)
            entry["tss"] = tss_summary(lengths.argmax(dim=1)[accepted].tolist(), TSS_INDEX + shift)
        if shift == 0:
            out.update(entry)
            out["validation_bce"] = float(torch.nn.functional.binary_cross_entropy_with_logits(logits, labels.float()))
            if c7:
                positive = labels == 1
                out["validation_tss_loss"] = float(tss_loss(lengths, torch.full_like(labels, TSS_INDEX), positive))
                out["promoter_saturation"] = float((lengths > SATURATED).float().mean())
                out["delta"] = model.delta.detach().cpu().tolist()
                out["sigma"] = model.sigma().detach().cpu().tolist()
                out["agreement_share_last_batch"] = model.last_agreement
            if head_lengths:
                out["class_saturation"] = float((torch.cat(head_lengths) > SATURATED).float().mean())
        else:
            out.setdefault("shift_test", {})[str(shift)] = entry
    for hook in hooks:
        hook.remove()
    return out


def w0_job_diagnostics(model, model_name: str, valid: list[tuple[str, int]], device: str = "cpu",
                       shifts: tuple[int, ...] = SHIFT_TEST) -> dict[str, Any]:  # fmt: skip
    """The shift test for a W0 checkpoint (validation MCC only; W0 has no TSS estimate)."""

    import torch

    from .neural_training import MODEL_ADAPTERS, encode_one_hot

    x = encode_one_hot([s for s, _ in valid], LENGTH).transpose(1, 2).to(device)  # [B, 4, L] to shift
    labels = [v for _, v in valid]
    adapter = MODEL_ADAPTERS[model_name]
    model.eval()
    out: dict[str, Any] = {"rows": len(valid), "shift_test": {}}
    for shift in (0, *shifts):
        moved = shift_windows(x, torch.full((len(x),), shift, dtype=torch.long)).transpose(1, 2)
        with torch.no_grad():
            decided = torch.cat([adapter.decide(model(moved[s : s + BATCH])) for s in range(0, len(moved), BATCH)])
        value = mcc(torch.tensor(labels).numpy(), decided.long().cpu().numpy())
        if shift == 0:
            out["validation_mcc"] = value
        else:
            out["shift_test"][str(shift)] = {"validation_mcc": value}
    return out


def _w0_models(root: Path, pilot: PilotQ, anchor_output: Path, unit: Mapping[str, Any], plan: Mapping[str, Any]):
    """Each fold's best W0 checkpoint from pilot W's run folder, rebuilt as pilot W's diagnose does."""

    import torch

    from .canonical_neural import _canonical_training_config
    from .modeling_pilot_u import _job_dir
    from .modeling_pilot_w import load_pilot as load_pilot_w, make_w_fit
    from .neural_training import build_neural_model
    from .recon_global import model_contract

    pilot_w = load_pilot_w(root / pilot.config["inputs"]["anchor_contract"], root)
    fit = make_w_fit(pilot_w, root, plan, unit, anchor_output, device="cpu")
    lock = next(d["lock"] for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
    config = fit_config(lock, ANCHOR_ARM, int(unit["seed"]))
    for fold in FOLDS:
        settings = fit.adjust(_canonical_training_config(model_contract(fit.model, config, fit.training), fit.seed,
                                                         _job_dir(anchor_output, plan, unit, fold)))  # fmt: skip
        if not Path(settings.checkpoint_path).exists():
            yield fold, None, settings.model_name
            continue
        model = build_neural_model(settings)
        model.load_state_dict(torch.load(settings.checkpoint_path, map_location="cpu", weights_only=False)["model_state"])
        yield fold, model, settings.model_name


def diagnose(pilot: PilotQ, root: Path, output_dir: Path, *, device: str = "cpu",
             anchor_output: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """Per completed unit and fold, from the best checkpoint on that fold's validation rows only; W0
    when pilot W's run folder (`anchor_output`) holds its checkpoints."""

    import torch

    plan = _plan(pilot, output_dir)
    report: dict[str, Any] = {}
    rows: dict[str, list] = {}
    for unit in plan["units"]:
        if any(j["status"] != "completed" for j in unit["jobs"].values()):
            continue
        if unit["arm"] == ANCHOR_ARM and anchor_output is None:
            continue
        dataset = next(d for d in plan["datasets"] if d["dataset_id"] == unit["dataset_id"])
        if dataset["dataset_id"] not in rows:
            rows = {dataset["dataset_id"]: read_rows(root, dataset["files"])}
        data = rows[dataset["dataset_id"]]
        folds = {}
        if unit["arm"] == ANCHOR_ARM:
            for fold, model, name in _w0_models(root, pilot, anchor_output, unit, plan):
                valid = [(x, y) for x, y, f in data if f == fold]
                folds[str(fold)] = None if model is None else w0_job_diagnostics(model, name, valid)
        else:
            for fold in FOLDS:
                model = build_model(unit["arm"])
                state = torch.load(job_dir(output_dir, unit, fold) / "best.pt", map_location="cpu", weights_only=False)
                model.load_state_dict(state["model_state"])
                valid = [(x, y) for x, y, f in data if f == fold]
                folds[str(fold)] = pgcaps_job_diagnostics(model.to(device), valid, device)
        report[unit["key"]] = folds
    write_json_atomic(output_dir / "diagnostics.json", report)
    return report
