"""Modeling pilot Z (configs/modeling_pilot_z_v1.yaml): prepare, run, decide, diagnose.

prepare writes the plan once. run needs an authorized release; it reruns the Z0 equivalence check
first and stops on a mismatch. decide reads Z0 from the pinned v2 plan; diagnose rescores
validation rows from each best checkpoint (Z0 from the v2 run folder), on CPU.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot_z import anchor_jobs, decide, diagnose, load_pilot, prepare_plan, run
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_z_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide", "diagnose"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = parser.parse_args()
    pilot = load_pilot(ROOT / args.config, ROOT)
    plan_path = pilot.output_root / "plan_state.json"
    if args.command == "prepare":
        plan = prepare_plan(pilot, ROOT)
        result = {"units": len(plan["units"]), "check": plan["check"]}
    elif args.command == "run":
        result = run(pilot, ROOT, release_path=args.release, limit=args.limit, device=args.device)
    else:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        if args.command == "decide":
            result = decide(pilot, plan, anchor_jobs(pilot, ROOT))
        else:
            result = diagnose(pilot, ROOT, plan)
        write_json_atomic(pilot.output_root / f"{args.command}.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
