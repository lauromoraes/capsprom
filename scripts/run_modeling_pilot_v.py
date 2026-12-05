"""Modeling pilot V (configs/modeling_pilot_v_v1.yaml): prepare, run, decide, diagnose.

prepare writes the plan once (pilot U's datasets, the exclusion lists, the two equivalence checks,
and the V1 and V2 units). run needs an authorized release; it reruns the checks first and stops
on a mismatch. decide and diagnose read pilot U's run folder for V0 and V3 (--pilot-u-output).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot_v import decide, diagnose, load_pilot, prepare_plan, run

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_v_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide", "diagnose"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    parser.add_argument("--pilot-u-output", type=Path, help="pilot U's output folder (its job states and checkpoints)")
    args = parser.parse_args()
    pilot, pilot_u = load_pilot(ROOT / args.config, ROOT)
    output = pilot.output_root
    if args.command == "prepare":
        plan = prepare_plan(pilot, pilot_u, ROOT, output)
        result = {"units": len(plan["units"]), "checks": [c["key"] for c in plan["checks"]],
                  "excluded_rows": {d["dataset_id"]: d["exclusion"]["rows"] for d in plan["datasets"]}}  # fmt: skip
    elif args.command == "run":
        result = run(pilot, pilot_u, ROOT, output, release_path=args.release, limit=args.limit, device=args.device)
    elif args.command == "decide":
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        plan_u = json.loads((ROOT / pilot.config["inputs"]["pilot_u_plan"]).read_text(encoding="utf-8"))
        result = decide(plan, plan_u, pilot.config, output, args.pilot_u_output)
    else:
        if args.pilot_u_output is None:
            parser.error("diagnose needs --pilot-u-output for V0 and V3")
        result = diagnose(pilot, pilot_u, ROOT, output, args.pilot_u_output, device=args.device or "cpu")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
