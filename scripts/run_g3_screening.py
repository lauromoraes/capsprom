"""Materialize the common training datasets and run the G3 screening (R-151 to R-154).

Every step is blocked by its gate unless an exact release is given:
  materialize: the training contract's materialization_enabled, or --release
  run:         the screening config's screening_enabled, or --release
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.data.common_training import materialize_common_training
from capsprom.g3_screening import prepare_screening_plan, run_screening_queue

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    materialize = commands.add_parser("materialize")
    materialize.add_argument("--contract", type=Path, default=Path("configs/prokaryotic_orig_common_training_v1.yaml"))
    materialize.add_argument("--release", type=Path)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("--config", type=Path, default=Path("configs/capsprom_g3_screening_v1.yaml"))
    prepare.add_argument("--output", type=Path, default=Path("outputs/capsprom_g3_screening_v1"))
    run = commands.add_parser("run")
    run.add_argument("--config", type=Path, default=Path("configs/capsprom_g3_screening_v1.yaml"))
    run.add_argument("--output", type=Path, default=Path("outputs/capsprom_g3_screening_v1"))
    run.add_argument("--release", type=Path)
    run.add_argument("--limit", type=int)
    args = parser.parse_args()

    if args.command == "materialize":
        result = materialize_common_training(ROOT / args.contract, ROOT, release_path=args.release)
    elif args.command == "prepare":
        plan = prepare_screening_plan(ROOT / args.config, ROOT, ROOT / args.output)
        result = {"jobs": len(plan["jobs"]), "datasets": len(plan["datasets"])}
    else:
        jobs = run_screening_queue(
            ROOT / args.config, ROOT, ROOT / args.output, release_path=args.release, limit=args.limit
        )
        result = {"ran": len(jobs), "statuses": [job["status"] for job in jobs]}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
