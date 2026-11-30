"""Run the G0 grid of configs/g0_local_grid_v1.yaml (capsprom.g0_grid; R-345, runner R-349).

  grid:   prokaryotic_grid_enabled of the contract, or --release that opens it alone; every
          configuration on inner folds 0 to 4 of every dataset (or only --dataset), resumable;
          --max-fits bounds the fold fits of this call.
  final:  final_fits_enabled, or its release; both family locks of every dataset refitted on
          all training rows (logistic regression seed 42, XGBoost the ten run seeds).
  report: trial counts and, for a complete grid, the family locks and the best member.

Only the training files and fold manifests of training contract v2 are read, each checked
against its materialization record. --output-root and --tracking-uri default to the
contract's bioserver04 paths under /mnt/data/dprom.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import g0_grid

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/g0_local_grid_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("grid", "final", "report"))
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--dataset", action="append")
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--tracking-uri")
    args = parser.parse_args(argv)
    contract = root / args.contract
    release = None
    if args.command != "report":
        release = g0_grid.gate(contract, "prokaryotic_grid_enabled" if args.command == "grid" else "final_fits_enabled",
                               args.release)  # fmt: skip
    grid = g0_grid.load_g0_grid(contract, root, output_root=args.output_root, tracking_uri=args.tracking_uri)
    if args.dataset and not set(args.dataset) <= set(grid.datasets):
        raise ValueError("--dataset names a dataset outside the contract")
    if args.command == "grid":
        g0_grid.run_grid(grid, release_sha256=release, max_fits=args.max_fits, datasets=args.dataset)
    elif args.command == "final":
        g0_grid.run_final_fits(grid, release_sha256=release, max_fits=args.max_fits)
    result = g0_grid.report(grid)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
