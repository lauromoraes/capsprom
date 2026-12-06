"""Prepare, run, measure, and read out the dynamic-routing capsule dimension pilot (R-699, R-729).

Training is blocked by the contract's training_enabled gate unless an exact release is given with
--release. Every fold job reads only the contract-v2 materialized training file; no test row is
read. `measure` rescores validation rows from each completed fold's best and final checkpoint;
`decide` trains nothing and applies the contract's readings to a completed plan.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.dynamic_dimension_pilot import decide, file_records, load_pilot, make_dd_fit, measure, prepare_plan
from capsprom.modeling_pilot_q import materialized_inputs, run_queue

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/capsprom_dynamic_dimension_pilot_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "measure", "decide"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--output-dir", type=Path, help="defaults to the contract's output root")
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    args = parser.parse_args()
    pilot = load_pilot(ROOT / args.config, ROOT)
    output = args.output_dir or pilot.output_root
    if args.command == "prepare":
        plan = prepare_plan(pilot, materialized_inputs(pilot, ROOT), output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "run":
        result = {"ran": run_queue(pilot, ROOT, output, release_path=args.release, limit=args.limit,
                                   fit_factory=make_dd_fit, device=args.device)}  # fmt: skip
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        if plan["config_sha256"] != pilot.sha256:
            raise ValueError("pilot plan and config hashes differ")
        if args.command == "measure":
            result = measure(pilot, ROOT, plan, output, device=args.device or "cpu")
        else:
            result = decide(plan, pilot.config, file_records(output, plan))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
