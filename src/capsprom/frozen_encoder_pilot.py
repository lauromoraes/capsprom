"""Frozen-encoder capsule head pilot (configs/frozen_encoder_capsule_head_pilot_v1.yaml; R-807, R-808).

`extract` embeds the training rows (folds 0 to 4) of each trio identity with the frozen DNABERT-6 of
the register (revision and file hashes checked first) into one cache file per dataset. `run` trains
the 27 fits of the plan on those caches: training folds 1 to 4, fold 0 for the epoch (best validation
MCC at threshold 0.5, lower validation loss on a tie), at most 50 epochs, patience 15 that only counts
once the best MCC reaches 0.05 (F3), Adam 0.002, batch 32. Only the head trains. Both steps need an
authorized release. `decide` applies R3, R1 and R4 and reports R2; `diagnose` reads the capsule
geometry of each capsule_head best checkpoint. No test row is read or embedded.
"""

from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path
from typing import Any, Mapping

import yaml

from .data.loading import sha256_file
from .final_fit_pilot import check_pilot_release
from .models.frozen_encoder_heads import ARMS, TOKENS, HIDDEN, build_head, loss, predict
from .pgcaps_synthetic import mcc
from .state import write_json_atomic

CONTRACT_SHA256 = "930d4c907ad1eec33ea15f44883b43f2ab005e829592673b44adc442061ac45b"  # R-808
ENCODER = "zhihan1996/DNA_bert_6"
REVISION = "c56e67ea5827e0ddc67ef059addcf71569b1216e"
WEIGHT_FILES = {  # docs/external_resource_leakage_finding.md, section 6.1
    "pytorch_model.bin": "e1688c3a3f881daff02a42b487e04612c4ec9ef33f1f02fa5f4e67d7b9865ca9",
    "config.json": "4263c6ae1df85a5d119bad7636a0a7701c17ad2bdd110a3bbbc801a5c5e6bd88",
    "vocab.txt": "d8f61c247fc10f9b8c7f6baf4d31876f30076d4aaf9f31ff47b9e68badd62e61",
    "tokenizer_config.json": "ec70da9a619641c3b56e62cb949b8a07f2fdafdb8389b2c72649fb235a5580b3",
    "special_tokens_map.json": "303df45a03609e4ead04bc3dc1536d0ab19b5358db685b6f3da123d05ec200e3",
}
UNPINNED_ON_HOST = ("comparator_readout",)  # under outputs/remote_snapshots; checked where present
SEEDS = (42, 43, 44)
VALIDATION_FOLD = 0
LEARNING_RATE, BATCH, MAXIMUM_EPOCHS, PATIENCE, FLOOR = 0.002, 32, 50, 15, 0.05
DELTA, COLLAPSE_MCC, SATURATED, DIAGNOSTIC_ROWS = 0.01, 0.05, 0.95, 256
EXTRACTION_BATCH = 256


# ---- contract, gate, plan -------------------------------------------------------------------------


def load_pilot(path: Path, root: Path) -> dict[str, Any]:
    """The approved contract, its pins, and the runner's fixed design."""

    if sha256_file(path) != CONTRACT_SHA256:
        raise ValueError("the pilot contract differs from the approved one (R-808)")
    pilot = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = pilot["inputs"]
    for key in [k for k in inputs if f"{k}_sha256" in inputs]:
        pinned = root / str(inputs[key]).split(",")[0]
        if not pinned.exists() and key in UNPINNED_ON_HOST:
            continue
        if sha256_file(pinned) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the pilot contract: {inputs[key]}")
    design, encoder = pilot["design"], pilot["encoder"]
    if tuple(pilot["arms"]) != ARMS or tuple(design["seeds"]) != SEEDS or design["validation_fold"] != VALIDATION_FOLD:
        raise ValueError("the contract's arms, seeds or fold differ from the runner's")
    if (encoder["model"], encoder["revision"]) != (ENCODER, REVISION):
        raise ValueError("the contract's encoder differs from the runner's")
    pilot["_sha256"] = CONTRACT_SHA256
    pilot["_training"] = yaml.safe_load((root / inputs["training_contract"]).read_text(encoding="utf-8"))
    return pilot


def gate(pilot: Mapping[str, Any], release_path: Path | None) -> str:
    if release_path is None:
        raise ValueError("the pilot is blocked by its contract and no release was given")
    return check_pilot_release(release_path, pilot["_sha256"])


def datasets(pilot: Mapping[str, Any]) -> list[str]:
    return [d["dataset_id"] for d in pilot["design"]["datasets"]]


def units(pilot: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Stage order: linear_probe first, then cnn_head and capsule_head paired by (dataset, seed)."""

    first = [("linear_probe", d, s) for d in datasets(pilot) for s in SEEDS]
    pairs = [(arm, d, s) for d in datasets(pilot) for s in SEEDS for arm in ("cnn_head", "capsule_head")]
    return [{"key": f"{arm}/{d}/seed-{s}", "arm": arm, "dataset_id": d, "seed": s, "status": "pending"}
            for arm, d, s in first + pairs]  # fmt: skip


def plan(pilot: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    """The plan of this run folder, created once; it never changes contract."""

    path = output_dir / "plan_state.json"
    if not path.exists():
        write_json_atomic(path, {"config_sha256": pilot["_sha256"], "units": units(pilot)})
    state = json.loads(path.read_text(encoding="utf-8"))
    if state["config_sha256"] != pilot["_sha256"]:
        raise ValueError("pilot plan and contract hashes differ")
    return state


# ---- extraction -----------------------------------------------------------------------------------


def check_weights(folder: Path) -> dict[str, str]:
    """The five encoder files must match the register; their hashes go into the manifest."""

    found = {name: sha256_file(folder / name) for name in WEIGHT_FILES}
    if found != WEIGHT_FILES:
        raise ValueError(f"encoder files differ from the register: {sorted(k for k in found if found[k] != WEIGHT_FILES[k])}")
    return found


def cache_paths(output_dir: Path, dataset_id: str) -> tuple[Path, Path]:
    folder = output_dir / "embeddings" / dataset_id
    return folder / "embeddings.npy", folder / "manifest.json"


def _save_array(path: Path, array) -> str:
    import numpy as np

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp.npy")
    np.save(temporary, array)
    os.replace(temporary, path)
    return sha256_file(path)


def extract(pilot: Mapping[str, Any], root: Path, output_dir: Path, *, release_path: Path | None,
            device: str = "cuda", load_encoder=None) -> dict[str, Any]:  # fmt: skip
    """One cache per dataset, skipped when its manifest matches; stops on any check that fails."""

    import numpy as np

    from .features.dna_bert import token_embeddings
    from .modeling_pilot_u import read_rows
    from .recon_global import materialized_files

    release_sha256 = gate(pilot, release_path)
    tokenizer = model = weights = None
    report = {}
    for dataset_id in datasets(pilot):
        files = materialized_files(pilot["_training"], root, dataset_id)
        array_path, manifest_path = cache_paths(output_dir, dataset_id)
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest["files"] == files and manifest["embeddings_sha256"] == sha256_file(array_path):
                report[dataset_id] = "kept"
                continue
        if model is None:
            tokenizer, model, folder = (load_encoder or _load_encoder)(device)
            weights = check_weights(folder)
        rows = read_rows(root, files)
        sequences = [x for x, _, _ in rows]
        first = sequences[:EXTRACTION_BATCH]
        once = token_embeddings(first, tokenizer, model, device=device)
        if not np.array_equal(once, token_embeddings(first, tokenizer, model, device=device)):
            raise RuntimeError("two passes over the first batch differ")
        embeddings = token_embeddings(sequences, tokenizer, model, batch_size=EXTRACTION_BATCH, device=device)
        if embeddings.shape != (len(rows), TOKENS, HIDDEN) or not np.isfinite(embeddings).all():
            raise RuntimeError(f"embeddings of {dataset_id} are not finite [{len(rows)}, {TOKENS}, {HIDDEN}]")
        digest = _save_array(array_path, embeddings)
        write_json_atomic(manifest_path, {
            "dataset_id": dataset_id, "files": files, "rows": len(rows),
            "labels": [y for _, y, _ in rows], "folds": [f for _, _, f in rows],
            "embeddings_sha256": digest, "shape": list(embeddings.shape), "dtype": "float32",
            "encoder": ENCODER, "revision": REVISION, "weight_files_sha256": weights,
            "pilot_config_sha256": pilot["_sha256"], "release_sha256": release_sha256,
        })  # fmt: skip
        report[dataset_id] = "extracted"
    return report


def _load_encoder(device: str):
    from huggingface_hub import snapshot_download
    from transformers import AutoModel, AutoTokenizer

    folder = Path(snapshot_download(ENCODER, revision=REVISION, local_files_only=True))
    tokenizer = AutoTokenizer.from_pretrained(folder)
    model = AutoModel.from_pretrained(folder).to(device).eval()
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    return tokenizer, model, folder


def load_cache(output_dir: Path, dataset_id: str):
    """The cache (memory-mapped), its labels and its folds; the cache hash is checked first."""

    import numpy as np

    array_path, manifest_path = cache_paths(output_dir, dataset_id)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if sha256_file(array_path) != manifest["embeddings_sha256"]:
        raise ValueError(f"embedding cache of {dataset_id} changed")
    return np.load(array_path, mmap_mode="r"), np.asarray(manifest["labels"]), np.asarray(manifest["folds"]), manifest


# ---- training -------------------------------------------------------------------------------------


def _evaluate(arm: str, model, embeddings, rows, labels, device: str) -> tuple[float, float]:
    """Validation MCC and mean loss, in batches, evaluation mode."""

    import numpy as np
    import torch

    model.eval()
    predictions, total = [], 0.0
    with torch.no_grad():
        for start in range(0, len(rows), 256):
            index = rows[start : start + 256]
            x = torch.from_numpy(np.ascontiguousarray(embeddings[index])).to(device)
            y = torch.from_numpy(labels[index]).to(device)
            output = model(x)
            total += float(loss(arm, output, y)) * len(index)
            predictions.append(predict(arm, output).cpu().numpy())
    return mcc(labels[rows], np.concatenate(predictions)), total / len(rows)


def train_job(arm: str, seed: int, embeddings, labels, folds, job_dir: Path, *, device: str = "cpu",
              maximum_epochs: int = MAXIMUM_EPOCHS, patience: int = PATIENCE,
              tags: Mapping[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """One fit; writes best.pt and result.json atomically and returns the result."""

    import numpy as np
    import torch

    train = np.flatnonzero(folds != VALIDATION_FOLD)
    valid = np.flatnonzero(folds == VALIDATION_FOLD)
    model = build_head(arm, seed).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    order_draws = torch.Generator().manual_seed(seed)
    job_dir.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, Any]] = []
    best = {"epoch": 0, "mcc": -1.0, "loss": float("inf")}
    stale = 0
    for epoch in range(1, maximum_epochs + 1):
        started = time.perf_counter()
        model.train()
        order = train[torch.randperm(len(train), generator=order_draws).numpy()]
        total = 0.0
        for start in range(0, len(order), BATCH):
            index = np.sort(order[start : start + BATCH])  # sorted reads from the memory map
            x = torch.from_numpy(np.ascontiguousarray(embeddings[index])).to(device)
            y = torch.from_numpy(labels[index]).to(device)
            optimizer.zero_grad()
            value = loss(arm, model(x), y)
            value.backward()
            optimizer.step()
            total += value.item() * len(index)
        validation_mcc, validation_loss = _evaluate(arm, model, embeddings, valid, labels, device)
        history.append({"epoch": epoch, "training_loss": total / len(train), "validation_loss": validation_loss,
                        "validation_mcc": validation_mcc, "seconds": time.perf_counter() - started})  # fmt: skip
        if validation_mcc > best["mcc"] or (validation_mcc == best["mcc"] and validation_loss < best["loss"]):
            best = {"epoch": epoch, "mcc": validation_mcc, "loss": validation_loss}
            stale = 0
            temporary = job_dir / "best.pt.tmp"
            torch.save({"model_state": model.state_dict(), "epoch": epoch}, temporary)
            os.replace(temporary, job_dir / "best.pt")
        elif best["mcc"] >= FLOOR:  # F3: patience only counts once the best MCC reaches the floor
            stale += 1
        if stale >= patience:
            break
    result = {
        "arm": arm, "seed": seed, "best_epoch": best["epoch"], "best_validation_mcc": best["mcc"],
        "best_validation_loss": best["loss"], "epochs_completed": len(history), "history": history,
        "trainable_parameters": sum(p.numel() for p in model.parameters() if p.requires_grad),
        "seconds_per_epoch": statistics.fmean(h["seconds"] for h in history),
        "training_rows": int(len(train)), "validation_rows": int(len(valid)),
        "settings": {"learning_rate": LEARNING_RATE, "batch": BATCH, "maximum_epochs": maximum_epochs,
                     "patience": patience, "patience_floor_mcc": FLOOR},
        **dict(tags or {}),
    }  # fmt: skip
    write_json_atomic(job_dir / "result.json", result)
    return result


def job_dir(output_dir: Path, unit: Mapping[str, Any]) -> Path:
    return output_dir / "fits" / unit["arm"] / unit["dataset_id"] / f"seed-{unit['seed']}"


def run(pilot: Mapping[str, Any], output_dir: Path, *, release_path: Path | None, device: str = "cuda",
        limit: int | None = None) -> list[str]:  # fmt: skip
    """Pending fits in plan order; the plan is rewritten after each fit; ended fits never rerun."""

    release_sha256 = gate(pilot, release_path)
    state = plan(pilot, output_dir)
    pending = [u for u in state["units"] if u["status"] == "pending"][:limit]
    cache: dict[str, Any] = {}
    for unit in pending:
        if unit["dataset_id"] not in cache:
            cache = {unit["dataset_id"]: load_cache(output_dir, unit["dataset_id"])}  # one dataset in memory
        embeddings, labels, folds, manifest = cache[unit["dataset_id"]]
        try:
            result = train_job(unit["arm"], int(unit["seed"]), embeddings, labels, folds, job_dir(output_dir, unit),
                               device=device, tags={"pilot_config_sha256": pilot["_sha256"],
                                                    "release_sha256": release_sha256, "dataset_id": unit["dataset_id"],
                                                    "embeddings_sha256": manifest["embeddings_sha256"]})  # fmt: skip
        except Exception as error:  # a failed fit is recorded and never rerun
            unit.update(status="failed", error=repr(error))
            write_json_atomic(output_dir / "plan_state.json", state)
            raise
        unit.update(status="completed", best_epoch=result["best_epoch"],
                    best_validation_mcc=result["best_validation_mcc"], epochs_completed=result["epochs_completed"])  # fmt: skip
        write_json_atomic(output_dir / "plan_state.json", state)
    return [u["key"] for u in pending]


# ---- readout --------------------------------------------------------------------------------------


def seed_means(state: Mapping[str, Any]) -> tuple[dict[tuple[str, str], float | None], dict[tuple[str, str], int]]:
    """Per (arm, dataset), the mean over the three seeds (None unless all completed), and collapses."""

    scores: dict[tuple[str, str], list[float | None]] = {}
    collapses: dict[tuple[str, str], int] = {}
    for unit in state["units"]:
        cell = (unit["arm"], unit["dataset_id"])
        value = unit.get("best_validation_mcc") if unit["status"] == "completed" else None
        scores.setdefault(cell, []).append(value)
        collapses[cell] = collapses.get(cell, 0) + int(value is not None and value < COLLAPSE_MCC)
    means = {cell: None if None in v else statistics.fmean(v) for cell, v in scores.items()}
    return means, collapses


def decide(state: Mapping[str, Any], comparator: Mapping[tuple[int, str, str], float] | None = None) -> dict[str, Any]:
    """R3 (floor) first, then R1 under the pilot rule; R4 and R2 descriptive."""

    means, collapses = seed_means(state)
    names = sorted({d for _, d in means})
    if any(v is None for v in means.values()):
        return {"decision": "incomplete", "seed_means": _flat(means)}
    beats_probe = {arm: sum(means[(arm, d)] > means[("linear_probe", d)] for d in names) for arm in ARMS[1:]}
    r3 = any(count >= 2 for count in beats_probe.values())
    difference = {d: means[("capsule_head", d)] - means[("cnn_head", d)] for d in names}
    more_collapses = sum(collapses[("capsule_head", d)] for d in names) > sum(collapses[("cnn_head", d)] for d in names)
    adds = sum(v >= DELTA for v in difference.values()) >= 2 and all(v >= -DELTA for v in difference.values())
    r1 = "capsules add something" if adds and not more_collapses else "capsules add nothing"
    result = {
        "seed_means": _flat(means), "collapses": _flat(collapses),
        "r3_floor": {"heads_beating_probe_on_datasets": beats_probe, "passes": r3},
        "r1_capsule_minus_cnn": difference, "r1": r1 if r3 else "reported, not read (R3 failed)",
        "r4_collapses": _flat(collapses),
    }  # fmt: skip
    if comparator:
        result["r2_capsule_minus_b0"] = {
            base: {d: statistics.fmean(_score(state, "capsule_head", d, s) - comparator[(s, base, d)] for s in SEEDS)
                   for d in names}
            for base in sorted({b for _, b, _ in comparator})
        }  # fmt: skip
    return result


def _score(state: Mapping[str, Any], arm: str, dataset_id: str, seed: int) -> float:
    unit = next(u for u in state["units"] if (u["arm"], u["dataset_id"], u["seed"]) == (arm, dataset_id, seed))
    return float(unit["best_validation_mcc"])


def _flat(values: Mapping[tuple[str, str], Any]) -> dict[str, Any]:
    return {f"{arm}/{dataset}": value for (arm, dataset), value in sorted(values.items())}


def comparator_scores(snapshot_root: Path) -> dict[tuple[int, str, str], float]:
    """b0 of the primary-scale pilot per (seed, base, dataset), from its returned plans; descriptive."""

    from .weight_decay_pilot import plan_path

    scores = {}
    for seed in SEEDS:
        for job in json.loads(plan_path(snapshot_root, seed, "b0").read_text(encoding="utf-8"))["jobs"]:
            if job["status"] == "completed":
                scores[(seed, job["point_id"], job["dataset_id"])] = float(job["best_validation_mcc"])
    return scores


def read(pilot: Mapping[str, Any], output_dir: Path, comparator_root: Path | None = None) -> dict[str, Any]:
    state = plan(pilot, output_dir)
    result = decide(state, comparator_scores(comparator_root) if comparator_root else None)
    return {**result, "contract_sha256": pilot["_sha256"]}


# ---- diagnostics ----------------------------------------------------------------------------------


def diagnostic_rows(folds) -> Any:
    """256 fold-0 rows fixed by seed 0."""

    import numpy as np

    valid = np.flatnonzero(folds == VALIDATION_FOLD)
    return np.sort(np.random.default_rng(0).choice(valid, size=min(DIAGNOSTIC_ROWS, len(valid)), replace=False))


def capsule_geometry(model, tokens) -> dict[str, float]:
    """Median primary pre-squash norm and the share of class capsules longer than 0.95."""

    import torch

    model.eval()
    with torch.no_grad():
        norms = torch.linalg.vector_norm(model.primary(tokens), dim=-1)
        lengths = model(tokens)
    return {"primary_presquash_norm_median": float(norms.median()),
            "class_saturated_share": float((lengths > SATURATED).float().mean())}  # fmt: skip


def diagnose(pilot: Mapping[str, Any], output_dir: Path) -> dict[str, Any]:
    """Every completed capsule_head fit's best checkpoint, on CPU; trains nothing."""

    import numpy as np
    import torch

    state = plan(pilot, output_dir)
    report = {}
    for dataset_id in datasets(pilot):
        embeddings, _, folds, _ = load_cache(output_dir, dataset_id)
        tokens = torch.from_numpy(np.ascontiguousarray(embeddings[diagnostic_rows(folds)]))
        for unit in state["units"]:
            if (unit["arm"], unit["dataset_id"], unit["status"]) != ("capsule_head", dataset_id, "completed"):
                continue
            model = build_head("capsule_head", int(unit["seed"]))
            model.load_state_dict(torch.load(job_dir(output_dir, unit) / "best.pt", map_location="cpu")["model_state"])
            report[unit["key"]] = capsule_geometry(model, tokens)
    write_json_atomic(output_dir / "diagnostics.json", report)
    return report
