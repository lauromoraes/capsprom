"""Prepare, run, and summarize the CapsProm learning-rate by batch-size sweep (R-231).

Training is blocked by the sweep config's training_enabled gate unless an exact release is
given with --release. No test row is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from capsprom.lr_batch_sweep import prepare_plan, run_queue, summarize

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/capsprom_lr_batch_sweep_v1.yaml")
OUTPUT = Path("outputs/capsprom_lr_batch_sweep_v1")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "summarize"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--pilot-output", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    config_path, output = ROOT / args.config, ROOT / args.output
    if args.command == "prepare":
        plan = prepare_plan(config_path, ROOT, output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "run":
        pilot = ROOT / args.pilot_output if args.pilot_output else None
        result = {"ran": run_queue(config_path, ROOT, output, release_path=args.release, pilot_output=pilot,
                                   limit=args.limit)}
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        result = summarize(plan, yaml.safe_load(config_path.read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
