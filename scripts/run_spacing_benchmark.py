"""Synthetic spacing benchmark of the spacing-capsule prototype (R-336); CPU, no project data.

Both classes carry TTGACA and TATAAT; only the spacer length separates them (15-19 nt
positive). Compares SpacingCapsules, its ablation without position, and a pooled CNN over
several seeds, and reports for SpacingCapsules the relative offset |delta_1 - delta_0| and
sigma of the parent with the largest head weight (the planted start-to-start distance is
6 + spacer, so 21 to 25 nt).
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import torch

from capsprom.models.spacing_caps import (
    PooledCNN,
    SpacingCapsules,
    synthetic_spacing_set,
    train_and_score,
)


def dominant_parent(model: SpacingCapsules) -> dict[str, float]:
    k = int(model.head.weight.detach().squeeze(0).argmax())
    with torch.no_grad():
        return {
            "offset_nt": abs(float(model.delta[1, k] - model.delta[0, k])),
            "sigma_nt": float(model.sigma[k]),
        }


def run(seeds: list[int], train_size: int, valid_size: int, epochs: int) -> dict:
    train, valid = (
        synthetic_spacing_set(train_size, seed=1),
        synthetic_spacing_set(valid_size, seed=2),
    )
    rows = []
    for seed in seeds:
        for name, build in (("spacing_capsules", SpacingCapsules),
                            ("no_position", lambda: SpacingCapsules(use_position=False)), ("pooled_cnn", PooledCNN)):  # fmt: skip
            torch.manual_seed(seed)
            model = build()
            row = {
                "model": name,
                "seed": seed,
                "accuracy": train_and_score(model, train, valid, epochs=epochs, seed=seed),
            }
            if name == "spacing_capsules":
                row |= dominant_parent(model)
            rows.append(row)
            print(json.dumps(row), flush=True)
    summary = {
        name: {"median_accuracy": statistics.median(r["accuracy"] for r in rows if r["model"] == name),
               "min_accuracy": min(r["accuracy"] for r in rows if r["model"] == name)}
        for name in ("spacing_capsules", "no_position", "pooled_cnn")
    }  # fmt: skip
    return {"rows": rows, "summary": summary}


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    parser.add_argument("--train-size", type=int, default=3000)
    parser.add_argument("--valid-size", type=int, default=1000)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = run(args.seeds, args.train_size, args.valid_size, args.epochs)
    if args.output:
        args.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))
    return result


if __name__ == "__main__":
    main()
