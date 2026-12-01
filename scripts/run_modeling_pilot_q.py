"""Prepare, run, and decide modeling pilot Q (R-332, R-333) or pilot S (R-398, with --config).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. Every fold job reads only the contract-v2 materialized training file;
no test row is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot import decide
from capsprom.modeling_pilot_q import load_pilot, materialized_inputs, prepare_plan, run_queue, with_anchor

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_q_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    args = parser.parse_args()
    pilot = load_pilot(ROOT / args.config, ROOT)
    output = pilot.output_root
    if args.command == "prepare":
        plan = prepare_plan(pilot, materialized_inputs(pilot, ROOT), output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "run":
        result = {"ran": run_queue(pilot, ROOT, output, release_path=args.release, limit=args.limit,
                                   device=args.device)}
    else:
        plan = with_anchor(json.loads((output / "plan_state.json").read_text(encoding="utf-8")), pilot, ROOT)
        result = {**decide(plan, pilot.config), "parameter_counts": pilot.config["parameter_matching"]["counts"]}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
