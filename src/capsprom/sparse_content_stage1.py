"""SparseCapsProm content-pooling stage 1: synthetic screen (proposal section 9a; R-618, R-619).

Three synthetic conditions on 81-nt windows, no project data:

- `fixed`: positives carry TATAAT at a fixed start; controls carry none (the control condition).
- `shift_decoy`: positives carry TATAAT at a random start plus three decoys (TATAAT with two
  bases changed); controls carry four decoys. Both classes hold four motif-like instances.
- `two_motif`: positives carry TTGACA and TATAAT at independent random starts; controls carry
  one of the two.

The background never holds a full motif outside the planted ones. Each fit trains on the
train set, selects its epoch on the validation set (accuracy), and reports on a separate
readout set: accuracy, MCC, and the pooling diagnostics of section 9a (row and class distance,
localization on the planted motifs, shift consistency, support size, gains).
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml

from capsprom.models.capsprom import CapsPromConfig, margin_loss
from capsprom.models.capsprom_efficient import EfficientCapsProm
from capsprom.models.content_pool import ContentCapsProm, MaxPoolCnn
from capsprom.neural_training import encode_one_hot
from capsprom.state import write_json_atomic

LENGTH = 81
MINUS_35, MINUS_10 = "TTGACA", "TATAAT"
MOTIF_LENGTH = 6
FIXED_START = 49  # a -10 box start for a TSS near position 61 of a -60/+20 window
DECOYS = 4
DECOY_CHANGES = 2
CONDITIONS = ("fixed", "shift_decoy", "two_motif")
SPLITS = ("train", "valid", "readout")
ALPHABET = np.array(list("ACGT"))


def _decoy(rng: np.random.Generator, motif: str) -> str:
    chars = list(motif)
    for position in rng.choice(MOTIF_LENGTH, size=DECOY_CHANGES, replace=False):
        chars[position] = str(rng.choice([b for b in "ACGT" if b != motif[position]]))
    return "".join(chars)


def _starts(rng: np.random.Generator, count: int) -> list[int]:
    while True:  # non-overlapping instances
        starts = sorted(int(s) for s in rng.integers(0, LENGTH - MOTIF_LENGTH + 1, size=count))
        if all(b - a >= MOTIF_LENGTH for a, b in zip(starts, starts[1:], strict=False)):
            return [int(s) for s in rng.permutation(starts)]


def _row(rng: np.random.Generator, condition: str, label: int) -> tuple[str, list[int]]:
    """One window and the starts of its planted full motifs."""

    while True:
        chars = list(rng.choice(ALPHABET, size=LENGTH))
        if condition == "fixed":
            planted = [(FIXED_START, MINUS_10)] if label else []
            true = [FIXED_START] if label else []
        elif condition == "shift_decoy":
            starts = _starts(rng, DECOYS)
            motifs = [MINUS_10] * label + [_decoy(rng, MINUS_10) for _ in range(DECOYS - label)]
            planted = list(zip(starts, motifs, strict=True))
            true = starts[:label]
        elif condition == "two_motif":
            starts = _starts(rng, 2)
            motifs = [MINUS_35, MINUS_10] if label else [str(rng.choice([MINUS_35, MINUS_10]))]
            planted = list(zip(starts, motifs, strict=False))
            true = starts[: len(motifs)] if label else []
        else:
            raise ValueError(f"unknown condition {condition!r}")
        for start, motif in planted:
            chars[start : start + MOTIF_LENGTH] = list(motif)
        sequence = "".join(chars)
        full = sum(
            sequence.count(m) for m in (MINUS_35, MINUS_10)
        )  # str.count finds non-overlapping hits
        if full == sum(m in (MINUS_35, MINUS_10) for _, m in planted):
            return sequence, true


def synthetic_set(condition: str, n: int, seed: int) -> dict[str, Any]:
    """Balanced rows (label = row index mod 2), deterministic in (condition, n, seed)."""

    rng = np.random.default_rng(seed)
    rows = [_row(rng, condition, i % 2) for i in range(n)]
    return {
        "sequences": [s for s, _ in rows],
        "labels": np.arange(n) % 2,
        "true_starts": [t for _, t in rows],
    }


def shift_sequences(
    sequences: list[str], shift: int, seed: int, probabilities: list[float] | None = None
) -> list[str]:
    """Move each window by `shift` nt (positive: right) and fill the vacated edge with random bases
    (uniform, or drawn with the A, C, G, T `probabilities`)."""

    rng = np.random.default_rng(seed)
    out = []
    for sequence in sequences:
        fill = "".join(rng.choice(ALPHABET, size=abs(shift), p=probabilities))
        out.append(fill + sequence[:-shift] if shift > 0 else sequence[-shift:] + fill)
    return out


def total_variation(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    return 0.5 * np.abs(p - q).sum(axis=-1)


def _normalize(m: np.ndarray) -> np.ndarray:
    total = m.sum(axis=-1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(total > 0, m / total, np.nan)


def shift_consistency(m0: np.ndarray, m1: np.ndarray, shift: int) -> np.ndarray:
    """Per row: D_stay / (D_stay + D_follow) on the positions both maps cover; NaN where undefined.

    m0 = maps of the rows, m1 = maps of the shifted rows, both [rows, channels, positions].
    0 for a map that stays put (a fixed mask), 1 for a map that moves with the sequence.
    """

    positions = m0.shape[-1]
    lo, hi = (
        max(shift, 0),
        positions + min(shift, 0),
    )  # positions q of m1 with q - shift inside the window
    shifted = _normalize(m1[..., lo:hi].reshape(len(m1), -1))
    follow = total_variation(
        shifted, _normalize(m0[..., lo - shift : hi - shift].reshape(len(m0), -1))
    )
    stay = total_variation(shifted, _normalize(m0[..., lo:hi].reshape(len(m0), -1)))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(stay + follow > 0, stay / (stay + follow), np.nan)


def covering_positions(start: int, capsule: CapsPromConfig, positions: int) -> list[int]:
    """Primary positions whose receptive field holds the whole motif starting at `start`."""

    field = capsule.convolution_kernel + (capsule.primary_kernel - 1)  # stride of the stem is 1
    return [p for p in range(positions) if p * capsule.primary_stride <= start
            and p * capsule.primary_stride + field >= start + MOTIF_LENGTH]  # fmt: skip


def build_model(arm: Mapping[str, Any], capsule: CapsPromConfig) -> torch.nn.Module:
    kind = arm["kind"]
    if kind == "efficient":
        return EfficientCapsProm(arm["model"], capsule)
    if kind == "content":
        return ContentCapsProm(
            capsule, **{k: v for k, v in arm.items() if k not in ("kind", "levers", "role")}
        )
    if kind == "cnn":
        return MaxPoolCnn(capsule)
    raise ValueError(f"unknown arm kind {kind!r}")


def _predict(model: torch.nn.Module, x: torch.Tensor, batch: int, record: bool = False):
    layer = getattr(model, "digit_capsules", None)
    if record and layer is not None:
        layer.record_weights = True
    scores, maps = [], []
    with torch.no_grad():
        for s in range(0, len(x), batch):
            scores.append(model(x[s : s + batch]).scores.cpu())
            if record and layer is not None:
                maps.append(layer.last_weights.cpu())
    if layer is not None:
        layer.record_weights, layer.last_weights = False, None
    return torch.cat(scores), (torch.cat(maps).numpy() if maps else None)


def mcc(labels: np.ndarray, predicted: np.ndarray) -> float:
    tp = float(((predicted == 1) & (labels == 1)).sum())
    tn = float(((predicted == 0) & (labels == 0)).sum())
    fp = float(((predicted == 1) & (labels == 0)).sum())
    fn = float(((predicted == 0) & (labels == 1)).sum())
    denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return (tp * tn - fp * fn) / denominator if denominator else 0.0


def _nanmedian(values: np.ndarray) -> float | None:
    values = values[np.isfinite(values)]
    return float(np.median(values)) if len(values) else None


def diagnostics(model, capsule: CapsPromConfig, readout: Mapping[str, Any], x: torch.Tensor, device, batch: int,
                shifts: list[int], shift_rows: int, seed: int) -> dict[str, Any]:  # fmt: skip
    labels = readout["labels"]
    scores, maps = _predict(model, x, batch, record=True)
    predicted = scores.argmax(dim=1).numpy()
    record: dict[str, Any] = {
        "readout_accuracy": float((predicted == labels).mean()),
        "readout_mcc": mcc(labels, predicted),
    }
    if maps is None:
        return record
    channels = capsule.primary_channels
    positions = maps.shape[-1] // channels
    mean_map = maps.mean(axis=0)
    record["row_distance_median"] = float(
        np.median(total_variation(maps, mean_map[None]).mean(axis=1))
    )
    record["row_distance_p90"] = float(
        np.quantile(total_variation(maps, mean_map[None]).mean(axis=1), 0.9)
    )
    record["class_distance"] = float(
        total_variation(maps[labels == 1].mean(0), maps[labels == 0].mean(0)).mean()
    )
    support = (maps[:, 1] > 0).sum(axis=-1)
    record["support_median"] = float(np.median(support))
    mass, chance = [], []
    for row in np.flatnonzero(labels == 1):
        covered = sorted(
            {
                p
                for start in readout["true_starts"][row]
                for p in covering_positions(start, capsule, positions)
            }
        )
        if covered:
            mass.append(float(maps[row, 1].reshape(channels, positions)[:, covered].sum()))
            chance.append(len(covered) / positions)
    record["localization_mass"] = float(np.mean(mass)) if mass else None
    record["localization_chance"] = float(np.mean(chance)) if chance else None
    subset = list(range(min(shift_rows, len(labels))))
    base = maps[subset].reshape(len(subset), maps.shape[1], channels, positions)
    indices = []
    for k, shift in enumerate(shifts):
        moved = encode_one_hot(
            shift_sequences([readout["sequences"][i] for i in subset], shift, seed + k), LENGTH
        )
        _, shifted = _predict(model, moved.to(device), batch, record=True)
        shifted = shifted.reshape(base.shape)
        for j in range(base.shape[1]):
            indices.append(shift_consistency(base[:, j], shifted[:, j], shift))
    record["shift_consistency_median"] = _nanmedian(np.concatenate(indices))
    layer = model.digit_capsules
    record["gain"] = (
        [float(g) for g in layer.log_gain.detach().exp()]
        if getattr(layer, "log_gain", None) is not None
        else None
    )
    temperature = getattr(layer, "log_temperature", None)
    record["temperature"] = (
        [float(t) for t in temperature.detach().exp()] if temperature is not None else None
    )
    return record


def fit_unit(
    contract: Mapping[str, Any], unit: Mapping[str, Any], data: Mapping[str, Any], device: str
) -> dict[str, Any]:
    design = contract["design"]
    training = design["training"]
    capsule = CapsPromConfig(**design["capsule"], decoder_mode="disabled")
    arm = design["arms"][unit["arm"]]
    torch.manual_seed(unit["seed"])
    np.random.seed(unit["seed"])
    model = build_model(arm, capsule).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=training["learning_rate"])
    train, valid, readout = (data[unit["condition"]][s] for s in SPLITS)
    size = unit["train_size"]
    x = encode_one_hot(train["sequences"][:size], LENGTH).to(device)
    y = torch.as_tensor(train["labels"][:size], device=device)
    xv = encode_one_hot(valid["sequences"], LENGTH).to(device)
    generator = torch.Generator().manual_seed(unit["seed"])
    batch, best, best_epoch, best_state, history = training["batch_size"], -1.0, 0, None, []
    started = time.time()
    for epoch in range(1, training["max_epochs"] + 1):
        model.train()
        order = torch.randperm(size, generator=generator)
        for s in range(0, size, batch):
            index = order[s : s + batch].to(device)
            optimizer.zero_grad()
            loss = margin_loss(y[index], model(x[index]).scores)
            if not torch.isfinite(loss):
                raise FloatingPointError(f"non-finite loss at epoch {epoch}")
            loss.backward()
            optimizer.step()
        model.eval()
        accuracy = float((_predict(model, xv, 512)[0].argmax(1).numpy() == valid["labels"]).mean())
        history.append(round(accuracy, 4))
        if accuracy > best:
            best, best_epoch, best_state = accuracy, epoch, copy.deepcopy(model.state_dict())
        elif epoch - best_epoch >= training["patience"]:
            break
    model.load_state_dict(best_state)
    model.eval()
    xr = encode_one_hot(readout["sequences"], LENGTH).to(device)
    diag = design["diagnostics"]
    record = {**unit, "best_epoch": best_epoch, "epochs_run": len(history), "valid_accuracy": best,
              "valid_history": history, "parameters": sum(p.numel() for p in model.parameters())}  # fmt: skip
    record.update(diagnostics(model, capsule, readout, xr, device, 512, diag["shifts"], diag["shift_rows"],
                              diag["shift_seed"]))  # fmt: skip
    record["seconds"] = round(time.time() - started, 1)
    return record


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_contract(path: Path) -> dict[str, Any]:
    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    design = contract["design"]
    if set(design["conditions"]) != set(CONDITIONS):
        raise ValueError("the contract conditions differ from the module's")
    for arm in design["arms"].values():
        build_model(
            arm, CapsPromConfig(**design["capsule"], decoder_mode="disabled")
        )  # fails early on a bad arm
    return contract


def units(contract: Mapping[str, Any]) -> list[dict[str, Any]]:
    design = contract["design"]
    return [{"unit": f"{c}--{a}--n{n}--s{s}", "condition": c, "arm": a, "train_size": n, "seed": s}
            for c in design["conditions"] for n in design["train_sizes"] for s in design["seeds"]
            for a in design["arms"]]  # fmt: skip


def make_data(contract: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    design = contract["design"]
    sizes = {
        "train": max(design["train_sizes"]),
        "valid": design["valid_size"],
        "readout": design["readout_size"],
    }
    seeds = design["data_seeds"]
    return {
        c: {s: synthetic_set(c, sizes[s], seeds[c][s]) for s in SPLITS}
        for c in design["conditions"]
    }


def run(config: Path, output: Path, device: str, limit: int | None = None) -> dict[str, Any]:
    contract = load_contract(config)
    if (
        contract["contract"]["status"] != "authorized"
        or not contract["contract"]["training_enabled"]
    ):
        raise PermissionError("stage 1 training is not authorized by its contract")
    state_path = output / "state.json"
    digest = sha256(config)
    state = (
        json.loads(state_path.read_text())
        if state_path.exists()
        else {"contract_sha256": digest, "completed": {}}
    )
    if state["contract_sha256"] != digest:
        raise ValueError("the state belongs to another contract version")
    data = make_data(contract)
    todo = [u for u in units(contract) if u["unit"] not in state["completed"]]
    for unit in todo[:limit]:
        record = fit_unit(contract, unit, data, device)
        state["completed"][unit["unit"]] = record
        write_json_atomic(state_path, state)
        print(
            json.dumps(
                {k: record[k] for k in ("unit", "valid_accuracy", "readout_accuracy", "seconds")}
            ),
            flush=True,
        )
    return state
