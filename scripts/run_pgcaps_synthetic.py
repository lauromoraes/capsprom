"""Prepare, run, and read out the PGCaps synthetic stage, v1 to v5 (configs/pgcaps_synthetic_stage_v*.yaml).

Synthetic data only, on bioserver04 (CPU). `run` needs the release that opens training; one
worker per fit, one thread each. v2 to v4 `run` and `readout` need `--v1-root`, the returned v1 run.
`probe` trains one fit for a few epochs and writes its per-epoch trace (R-704 answer 5); it is
not part of a contract run and writes nothing under `--root`. `norms` is diagnostic D0 of the
v3 draft (R-710): promoter and class norm quantiles at epochs 0, 1 and 10 and the epoch-1
gradient norms on delta and sigma.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.pgcaps_synthetic import (
    norm_diagnostic,
    prepare,
    readout,
    run,
    train_fit,
    tss_offsets,
)
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("prepare", "run", "readout", "probe", "norms", "offsets")
    )
    parser.add_argument("--stage", choices=("v1", "v2", "v3", "v4", "v5"), default="v1")
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=10)
    parser.add_argument(
        "--release", type=Path, help="the release that opens training_enabled (run only)"
    )
    parser.add_argument(
        "--code-commit", help="the commit the code was archived from (prepare only)"
    )
    parser.add_argument(
        "--v1-root", type=Path, help="the returned v1 run folder (v2 run and readout)"
    )
    parser.add_argument("--arm", default="PG2v2", help="probe only")
    parser.add_argument("--seed", type=int, default=0, help="probe only")
    parser.add_argument("--epochs", type=int, default=10, help="probe only")
    parser.add_argument("--out", type=Path, help="probe only: where the trace is written")
    parser.add_argument("--init-delta", type=float, nargs=4, help="offsets only: delta start, nt")
    parser.add_argument("--shifts", type=float, nargs="*", help="offsets only: delta shifts, nt")
    args = parser.parse_args()
    root = args.root or Path(f"outputs/pgcaps_synthetic_stage_{args.stage}")
    if args.command == "prepare":
        result = prepare(root, args.code_commit, args.stage)
    elif args.command == "run":
        result = run(root, args.workers, args.release, args.stage, args.v1_root)
    elif args.command == "readout":
        result = readout(root, args.stage, args.v1_root)
    elif args.command == "offsets":  # signed TSS error at the last epoch (R-741)
        result = tss_offsets(
            args.arm,
            args.seed,
            args.epochs,
            init_delta=args.init_delta,
            shifts=tuple(args.shifts or ()),
        )
        if args.out:
            write_json_atomic(args.out, result)
        result = result["signed_error"]
    elif args.command == "norms":  # diagnostic D0 of the v3 draft (R-710)
        result = norm_diagnostic(args.arm, args.seed, args.epochs)
        if args.out:
            write_json_atomic(args.out, result)
    else:
        result = train_fit(args.arm, args.seed, epochs=args.epochs)
        if args.out:
            write_json_atomic(args.out, result)
        result = result["trace"]
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
