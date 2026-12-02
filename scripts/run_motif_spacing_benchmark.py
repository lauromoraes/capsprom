"""Synthetic spacing benchmark of the motif-capsule prototype (SparseCapsProm option D); CPU only.

Same data as R-346 (`run_spacing_benchmark.py`): both classes carry TTGACA and TATAAT, only
the spacer separates them. Arms: motif layer x pooling map (softmax, sparsemax) x position in
the class-layer pose. Reports validation accuracy, mean pooling support size, and the median
pre-squash class norm on validation rows.
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
from pathlib import Path

import torch

from capsprom.models.motif_caps import MotifCapsNet
from capsprom.models.spacing_caps import one_hot, synthetic_spacing_set, train_and_score


def run(seeds: list[int], train_size: int, valid_size: int, epochs: int, lr: float) -> dict:
    train, valid = synthetic_spacing_set(train_size, seed=1), synthetic_spacing_set(valid_size, seed=2)
    rows = []
    for (motif_layer, sparse, position), seed in itertools.product(itertools.product((False, True), repeat=3), seeds):
        torch.manual_seed(seed)
        model = MotifCapsNet(motif_layer=motif_layer, sparse=sparse, position=position)
        accuracy = train_and_score(model, train, valid, epochs=epochs, seed=seed, lr=lr)
        with torch.no_grad():
            model(one_hot(valid[0]))
        row = {"arm": f"{'motif' if motif_layer else 'flat'}-{'sparse' if sparse else 'softmax'}-"
                      f"{'pos' if position else 'nopos'}", "seed": seed, "accuracy": accuracy,
               "support": model.last_support, "presquash": model.last_presquash}  # fmt: skip
        rows.append(row)
        print(json.dumps(row), flush=True)
    arms = dict.fromkeys(r["arm"] for r in rows)
    summary = {
        arm: {key: statistics.median(r[key] for r in rows if r["arm"] == arm) for key in ("accuracy", "support", "presquash")}
        | {"min_accuracy": min(r["accuracy"] for r in rows if r["arm"] == arm)}
        for arm in arms
    }
    return {"rows": rows, "summary": summary}


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    parser.add_argument("--train-size", type=int, default=3000)
    parser.add_argument("--valid-size", type=int, default=1000)
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--lr", type=float, default=0.01)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    result = run(args.seeds, args.train_size, args.valid_size, args.epochs, args.lr)
    if args.output:
        args.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=1))
    return result


if __name__ == "__main__":
    main()
