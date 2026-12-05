"""Prepare, run, and read out the PGCaps synthetic stage (configs/pgcaps_synthetic_stage_v1.yaml).

Synthetic data only. Run on bioserver04 (CPU) after the code gate opens and the owner gives the
go-ahead (R-667); one worker per fit, one thread each.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.pgcaps_synthetic import prepare, readout, run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "run", "readout"))
    parser.add_argument("--root", type=Path, default=Path("outputs/pgcaps_synthetic_stage_v1"))
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(args.root)
    elif args.command == "run":
        result = run(args.root, args.workers)
    else:
        result = readout(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
