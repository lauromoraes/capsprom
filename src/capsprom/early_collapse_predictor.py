"""Early collapse predictor (configs/early_collapse_predictor_v1.yaml, R-951): can the history up
to epoch 3 tell whether a CapsProm fit will collapse?

`develop` reads the development runs, checks each digest, builds the features, chooses a candidate
by leave-one-run-out cross-validation and freezes it in a record. `read_held_out` refuses to run
unless that record is committed, then computes the held-out features once and applies readings R1
to R4. Returned histories are read only; no fit is trained and no test partition is read.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
import subprocess
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .data.loading import sha256_file
from .state import write_json_atomic

FLOOR = 0.05  # collapse: best validation MCC stays below it
LATE_AFTER = 15  # late start: first epoch at FLOOR after this one
EARLY_EPOCHS = 5  # R3, as in capsprom.dynamic_dimension_pilot
FALSE_FLAG_RATE = 0.02
WITHIN = 0.05  # recall slack of the choice rule
PINS = ("held_out_contract", "collapse_inventory")
RECORD = Path("manifests/provenance/early_collapse_predictor_v1/predictor.json")
OUTPUT = Path("outputs/early_collapse_predictor_v1")
# the feature list of the contract, in its order, with the direction fixed there
FEATURES: tuple[tuple[str, str], ...] = (
    ("best_mcc", "low"),
    ("longest_class_capsule", "high"),
    ("class_capsule_gap", "low"),
    ("margin", "low"),
    ("majority_share", "high"),
    ("training_loss_fall", "low"),
)
KEY_FIELDS = (
    "training_loss",
    "validation_loss",
    "validation_mcc",
    "validation_capsule_0_norm_mean",
    "validation_capsule_1_norm_mean",
    "validation_correct_minus_incorrect_mean",
    "validation_true_negative",
    "validation_false_positive",
    "validation_false_negative",
    "validation_true_positive",
)
ARM = re.compile(r"--i\d+-o\d+-(f1|nf1)-r\d+--")


def load(path: Path, root: Path) -> dict[str, Any]:
    """The contract with its pinned files checked."""

    contract = yaml.safe_load(path.read_text(encoding="utf-8"))
    inputs = contract["inputs"]
    for key in PINS:
        if sha256_file(root / inputs[key]) != inputs[f"{key}_sha256"]:
            raise ValueError(f"pinned file hash differs from the contract: {inputs[key]}")
    contract["_sha256"] = contract_digest(contract)
    return contract


def contract_digest(contract: Mapping[str, Any]) -> str:
    """The contract without its gates: opening a gate must not invalidate the frozen record."""

    body = {k: v for k, v in contract.items() if k not in ("execution_gates", "_sha256")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()


def gate(contract: Mapping[str, Any], name: str) -> None:
    if not contract["execution_gates"].get(name):
        raise ValueError(f"{name} is closed in the contract; the owner opens it")


def resolve(entry: Mapping[str, Any], roots: Mapping[str, Path], root: Path) -> Path:
    """Where this run's state files are on this machine; a remote root must be given with --root."""

    if entry["run"] in roots:
        return Path(roots[entry["run"]])
    if ":" in str(entry["root"]):
        raise ValueError(
            f"{entry['run']} lives on {entry['root']}; pass --root {entry['run']}=PATH"
        )
    return root / str(entry["root"])


def states(folder: Path) -> list[tuple[str, bytes]]:
    """Every fit state under `folder`, by path: a history with the validation MCC and the capsules."""

    found = []
    for path in folder.rglob("state.json"):
        raw = path.read_bytes()
        try:
            history = json.loads(raw).get("history")
        except json.JSONDecodeError:
            continue
        if history and {"validation_mcc", "validation_capsule_0_norm_mean"} <= set(history[0]):
            found.append((path.relative_to(folder).as_posix(), raw))
    return sorted(found)


def digest(found: Iterable[tuple[str, bytes]]) -> str:
    lines = "".join(f"{hashlib.sha256(raw).hexdigest()}  {name}\n" for name, raw in found)
    return hashlib.sha256(lines.encode()).hexdigest()


def label(history: Sequence[Mapping[str, Any]]) -> str:
    reached = [h["epoch"] for h in history if (h["validation_mcc"] or 0.0) >= FLOOR]
    if not reached:
        return "collapse"
    return "late_start" if min(reached) > LATE_AFTER else "learned"


def key(history: Sequence[Mapping[str, Any]]) -> str:
    """The duplicate key: the epoch 1 to 3 values the contract lists."""

    values = [[h.get(f) for f in KEY_FIELDS] for h in history[:3]]
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def features(history: Sequence[Mapping[str, Any]], epoch: int) -> dict[str, float]:
    """The six features of the contract at the decision epoch (1-based)."""

    upto, now = history[:epoch], history[epoch - 1]
    rows = (
        now["validation_true_negative"]
        + now["validation_false_positive"]
        + now["validation_false_negative"]
        + now["validation_true_positive"]
    )
    positive = now["validation_true_positive"] + now["validation_false_positive"]
    first_loss = history[0]["training_loss"]
    return {
        "best_mcc": max(h["validation_mcc"] or 0.0 for h in upto),
        "longest_class_capsule": max(
            now["validation_capsule_0_norm_mean"], now["validation_capsule_1_norm_mean"]
        ),
        "class_capsule_gap": abs(
            now["validation_capsule_0_norm_mean"] - now["validation_capsule_1_norm_mean"]
        ),
        "margin": now["validation_correct_minus_incorrect_mean"],
        "majority_share": max(positive, rows - positive) / rows,
        "training_loss_fall": 0.0 if epoch == 1 else 1.0 - now["training_loss"] / first_loss,
    }


def early_saturated(history: Sequence[Mapping[str, Any]]) -> float | None:
    """R3: the mean over the first epochs of the larger class-capsule saturated share."""

    shares = [
        max(v for k, v in h.items() if k.endswith("_saturated_share"))
        for h in history[:EARLY_EPOCHS]
        if any(k.endswith("_saturated_share") for k in h)
    ]
    return statistics.fmean(shares) if shares else None


def collect(
    entries: Sequence[Mapping[str, Any]],
    roots: Mapping[str, Path],
    root: Path,
    *,
    seen: set[str] | None = None,
    epochs: Sequence[int] = (1, 2, 3),
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The fits of these runs, digest-checked, labelled and without the duplicates of `seen`."""

    fits: list[dict[str, Any]] = []
    seen = set() if seen is None else seen
    report = {"runs": {}, "duplicates_dropped": 0}
    for entry in entries:
        folder = resolve(entry, roots, root)
        found = states(folder)
        if digest(found) != entry["states_sha256"]:
            raise ValueError(f"the state files of {entry['run']} differ from the contract digest")
        kept = 0
        for name, raw in found:
            history = sorted(json.loads(raw)["history"], key=lambda h: h["epoch"])
            if len(history) < max(epochs):
                continue
            fit_key = key(history)
            if fit_key in seen:
                report["duplicates_dropped"] += 1
                continue
            seen.add(fit_key)
            arm = ARM.search(name)
            fits.append(
                {
                    "run": entry["run"],
                    "path": name,
                    "cell": next((c for c in name.split("/") if ARM.search(c)), entry["run"]),
                    "f1": None if arm is None else arm.group(1) == "f1",
                    "label": label(history),
                    "early_saturated": early_saturated(history),
                    "features": {t: features(history, t) for t in epochs},
                }
            )
            kept += 1
        report["runs"][entry["run"]] = {"fits": kept, "found": len(found)}
    return fits, report


# ---- candidates ---------------------------------------------------------------------------------


def oriented(fit: Mapping[str, Any], name: str, direction: str, epoch: int) -> float:
    """The feature as a risk score: higher means likelier to collapse."""

    value = fit["features"][epoch][name]
    return value if direction == "high" else -value


def cut_for(scores: Sequence[float], collapsed: Sequence[bool]) -> float:
    """The loosest cut flagging at most 2 % of the non-collapsed fits; ties are flagged together."""

    clean = [s for s, c in zip(scores, collapsed) if not c]
    allowed = math.floor(FALSE_FLAG_RATE * len(clean))
    flagged = 0
    for value in sorted(set(clean), reverse=True):
        flagged += clean.count(value)
        if flagged > allowed:  # the cut must leave this score, and its ties, unflagged
            above = [s for s in scores if s > value]
            return min(above) if above else math.inf
    return -math.inf


def standardize(rows: Sequence[Mapping[str, float]], epoch: int) -> tuple[list[float], list[float]]:
    columns = [[r["features"][epoch][name] for r in rows] for name, _ in FEATURES]
    means = [statistics.fmean(c) for c in columns]
    sds = [statistics.pstdev(c) or 1.0 for c in columns]
    return means, sds


def matrix(
    rows: Sequence[Mapping[str, Any]], epoch: int, means: Sequence[float], sds: Sequence[float]
) -> list[list[float]]:
    return [
        [(r["features"][epoch][name] - m) / s for (name, _), m, s in zip(FEATURES, means, sds)]
        for r in rows
    ]


def logistic(fit_rows: Sequence[Mapping[str, Any]], epoch: int) -> dict[str, Any]:
    """The L2 logistic regression of the contract, fitted on `fit_rows`."""

    from sklearn.linear_model import LogisticRegression

    means, sds = standardize(fit_rows, epoch)
    targets = [r["label"] == "collapse" for r in fit_rows]
    model = LogisticRegression(C=1.0, max_iter=1000, solver="lbfgs")
    model.fit(matrix(fit_rows, epoch, means, sds), targets)
    return {
        "means": means,
        "sds": sds,
        "coefficients": [float(c) for c in model.coef_[0]],
        "intercept": float(model.intercept_[0]),
    }


def logistic_scores(
    rows: Sequence[Mapping[str, Any]], epoch: int, model: Mapping[str, Any]
) -> list[float]:
    return [
        model["intercept"] + sum(c * x for c, x in zip(model["coefficients"], row))
        for row in matrix(rows, epoch, model["means"], model["sds"])
    ]


def scores_of(
    candidate: str,
    rows: Sequence[Mapping[str, Any]],
    epoch: int,
    model: Mapping[str, Any] | None,
) -> list[float]:
    if candidate == "logistic":
        assert model is not None
        return logistic_scores(rows, epoch, model)
    direction = dict(FEATURES)[candidate]
    return [oriented(r, candidate, direction, epoch) for r in rows]


def shares(rows: Sequence[Mapping[str, Any]], flags: Sequence[bool]) -> dict[str, Any]:
    """Recall over the collapses and the flagged share of the other fits, with Wilson intervals."""

    groups = {
        "collapse": [f for r, f in zip(rows, flags) if r["label"] == "collapse"],
        "late_start": [f for r, f in zip(rows, flags) if r["label"] == "late_start"],
        "learned": [f for r, f in zip(rows, flags) if r["label"] == "learned"],
    }
    not_collapsed = groups["late_start"] + groups["learned"]
    out = {
        name: {"flagged": sum(g), "of": len(g), "share": (sum(g) / len(g) if g else None),
               "interval": wilson(sum(g), len(g))}
        for name, g in groups.items()
    }  # fmt: skip
    out["false_flags"] = {
        "flagged": sum(not_collapsed),
        "of": len(not_collapsed),
        "share": sum(not_collapsed) / len(not_collapsed) if not_collapsed else None,
        "interval": wilson(sum(not_collapsed), len(not_collapsed)),
    }
    return out


def wilson(hits: int, total: int, z: float = 1.96) -> list[float] | None:
    if not total:
        return None
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def cross_validate(fits: Sequence[Mapping[str, Any]], epoch: int) -> dict[str, Any]:
    """Leave one run out: the cut, and the logistic, refitted in each fitting part."""

    runs = sorted({f["run"] for f in fits})
    out: dict[str, Any] = {}
    for candidate in [name for name, _ in FEATURES] + ["logistic"]:
        flags = {}
        for held in runs:
            fit_rows = [f for f in fits if f["run"] != held]
            rows = [f for f in fits if f["run"] == held]
            model = logistic(fit_rows, epoch) if candidate == "logistic" else None
            collapsed = [r["label"] == "collapse" for r in fit_rows]
            cut = cut_for(scores_of(candidate, fit_rows, epoch, model), collapsed)
            for row, score in zip(rows, scores_of(candidate, rows, epoch, model)):
                flags[row["path"], row["run"]] = score >= cut
        ordered = [flags[f["path"], f["run"]] for f in fits]
        out[candidate] = {
            "out_of_fold": shares(fits, ordered),
            "per_run": {
                run: shares(
                    [f for f in fits if f["run"] == run],
                    [g for f, g in zip(fits, ordered) if f["run"] == run],
                )
                for run in runs
            },
        }
    return out


def choose(cross: Mapping[str, Any]) -> str:
    """Within 0.05 of the best recall: a single feature over the logistic, then recall, then order."""

    recall = {name: (c["out_of_fold"]["collapse"]["share"] or 0.0) for name, c in cross.items()}
    best = max(recall.values())
    order = {name: i for i, (name, _) in enumerate(FEATURES)}
    close = [n for n, r in recall.items() if r >= best - WITHIN]
    return min(close, key=lambda n: (n == "logistic", -recall[n], order.get(n, len(order))))


# ---- the two steps ------------------------------------------------------------------------------


def develop(
    contract: Mapping[str, Any],
    root: Path,
    *,
    roots: Mapping[str, Path],
    with_sensitivity: bool = False,
    epoch: int | None = None,
) -> dict[str, Any]:
    """Features, cross-validation, choice, and the frozen record. Needs development_enabled."""

    gate(contract, "development_enabled")
    epoch = epoch or contract["predictor"]["decision_epoch"]
    entries = list(contract["data"]["development"])
    if with_sensitivity:
        entries += list(contract["data"]["sensitivity_only"])
    fits, report = collect(entries, roots, root)
    cross = cross_validate(fits, epoch)
    candidate = choose(cross)
    model = logistic(fits, epoch) if candidate == "logistic" else None
    collapsed = [f["label"] == "collapse" for f in fits]
    cut = cut_for(scores_of(candidate, fits, epoch, model), collapsed)
    record = {
        "contract_sha256": contract["_sha256"],
        "decision_epoch": epoch,
        "candidate": candidate,
        "direction": dict(FEATURES).get(candidate),
        "cut": cut,
        "model": model,
        "development": {e["run"]: e["states_sha256"] for e in entries},
        "with_sensitivity": with_sensitivity,
        "counts": {
            "fits": len(fits),
            "collapses": sum(collapsed),
            "late_starts": sum(f["label"] == "late_start" for f in fits),
            "duplicates_dropped": report["duplicates_dropped"],
        },
        "cross_validation": cross,
    }
    write_json_atomic(root / RECORD, record)
    return record


def committed(path: Path, root: Path) -> bool:
    """True when the record in the working tree is the one HEAD holds."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True, check=False
        ).stdout.strip()

    return bool(git("rev-parse", f"HEAD:{path.as_posix()}")) and git(
        "rev-parse", f"HEAD:{path.as_posix()}"
    ) == git("hash-object", str(root / path))


def read_held_out(
    contract: Mapping[str, Any],
    root: Path,
    *,
    roots: Mapping[str, Path],
    record_path: Path = RECORD,
) -> dict[str, Any]:
    """Readings R1 to R4 of the frozen predictor on the held-out run. Needs held_out_read_enabled."""

    gate(contract, "held_out_read_enabled")
    if not committed(record_path, root):
        raise ValueError(f"{record_path} is not committed; freeze it before the held-out read")
    record = json.loads((root / record_path).read_text(encoding="utf-8"))
    if record["contract_sha256"] != contract["_sha256"]:
        raise ValueError("the frozen record was made under another version of the contract")
    epoch = record["decision_epoch"]
    keys: set[str] = set()  # the development keys, so a repeated fit leaves the held-out set
    development, _ = collect(
        contract["data"]["development"], roots, root, seen=keys, epochs=(epoch,)
    )
    all_fits, _ = collect(contract["data"]["held_out"], roots, root, epochs=(epoch,))
    held, report = collect(contract["data"]["held_out"], roots, root, seen=keys, epochs=(epoch,))

    def apply(rows: Sequence[Mapping[str, Any]]) -> list[bool]:
        return [
            s >= record["cut"] for s in scores_of(record["candidate"], rows, epoch, record["model"])
        ]

    flags = apply(held)
    r1 = shares(held, flags)
    cells = sorted({f["cell"] for f in held if f["label"] == "collapse"})
    saturated_rows = [f for f in held if f["early_saturated"] is not None]
    r3: dict[str, Any] = {"fits_with_the_share": len(saturated_rows)}
    if saturated_rows:
        budget = r1["false_flags"]["flagged"]
        scores = [f["early_saturated"] for f in saturated_rows]
        collapsed = [f["label"] == "collapse" for f in saturated_rows]
        best = (-1.0, math.inf)
        for value in sorted(set(scores), reverse=True):
            picked = [s >= value for s in scores]
            if sum(p for p, c in zip(picked, collapsed) if not c) > budget:
                break
            best = (sum(p for p, c in zip(picked, collapsed) if c) / max(1, sum(collapsed)), value)
        r3 = {**r3, "cut": best[1], "recall": best[0], "false_flag_budget": budget}
    return {
        "contract_sha256": contract["_sha256"],
        "record_sha256": sha256_file(root / record_path),
        "candidate": record["candidate"],
        "cut": record["cut"],
        "held_out": {"fits": len(held), "duplicates_dropped": report["duplicates_dropped"]},
        "R1": {
            **r1,
            "holds": bool(
                (r1["collapse"]["share"] or 0.0) >= 0.8
                and (r1["false_flags"]["share"] or 0.0) <= FALSE_FLAG_RATE
            ),
        },
        "R2": {**r1["late_start"], "above_the_limit": (r1["late_start"]["share"] or 0.0) > 0.10},
        "R3": r3,
        "R4": {
            group: shares(
                [f for f in held if f["f1"] is value],
                [g for f, g in zip(held, flags) if f["f1"] is value],
            )
            for group, value in (("f1", True), ("nf1", False))
        },
        "recall_per_cell": {
            cell: shares(
                [f for f in held if f["cell"] == cell],
                [g for f, g in zip(held, flags) if f["cell"] == cell],
            )["collapse"]
            for cell in cells
        },
        "with_duplicates": shares(all_fits, apply(all_fits)),
        "development_fits_seen": len(development),
        "scores_reported_as_performance": False,
    }
