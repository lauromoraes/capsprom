"""Inventory of fits whose best validation MCC is about 0 in the returned plans (R-436).

Descriptive and read-only. It walks every JSON file under outputs/remote_snapshots, finds each
record with a numeric `best_validation_mcc`, and lists the ones below --threshold with the
identifying fields of their enclosing records (unit key, dataset, arm, seed, configuration).
Only inner-validation scores are read; no test partition is touched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ID_FIELDS = ("key", "dataset_id", "dataset", "arm", "seed", "fold", "stage", "config_id", "configuration", "trial", "run_id")


def collapsed_fits(document, threshold: float) -> tuple[int, list[dict]]:
    """Count fits and return those below the threshold, with their path and enclosing identifiers."""

    total, hits = 0, []

    def walk(node, path: str, context: dict) -> None:
        nonlocal total
        if isinstance(node, dict):
            context = {**context, **{k: node[k] for k in ID_FIELDS if isinstance(node.get(k), (str, int))}}
            value = node.get("best_validation_mcc")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                total += 1
                if value < threshold:
                    hits.append({"path": path, **context, "best_validation_mcc": value,
                                 **{k: node[k] for k in ("best_epoch", "epochs_completed") if k in node}})  # fmt: skip
            for key, child in node.items():
                walk(child, f"{path}/{key}", context)
        elif isinstance(node, list):
            for index, child in enumerate(node):
                walk(child, f"{path}[{index}]", context)

    walk(document, "", {})
    return total, hits


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path, default=ROOT / "outputs/remote_snapshots")
    parser.add_argument("--threshold", type=float, default=0.05)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    sources = []
    for path in sorted(args.snapshots.rglob("*.json")):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        total, hits = collapsed_fits(document, args.threshold)
        if total:
            sources.append({"file": path.relative_to(args.snapshots).as_posix(),
                            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                            "fits": total, "below_threshold": len(hits), "fits_below": hits})  # fmt: skip
    result = {"threshold": args.threshold, "sources": sources}
    text = json.dumps(result, indent=1)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    for source in sources:
        print(f"{source['file']}: {source['below_threshold']} of {source['fits']}")
    return result


if __name__ == "__main__":
    main()
