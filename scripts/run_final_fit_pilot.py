"""Prepare, run, and summarize the final-fit strategy pilot (R-174 to R-176).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. No test row is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from capsprom.final_fit_pilot import decide, prepare_pilot_plan, run_pilot_queue

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/final_fit_strategy_pilot_v1.yaml")
OUTPUT = Path("outputs/final_fit_strategy_pilot_v1")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    config_path, output = ROOT / args.config, ROOT / args.output
    if args.command == "prepare":
        plan = prepare_pilot_plan(config_path, ROOT, output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "run":
        result = {"ran": run_pilot_queue(config_path, ROOT, output, release_path=args.release, limit=args.limit)}
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        result = decide(plan, yaml.safe_load(config_path.read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
