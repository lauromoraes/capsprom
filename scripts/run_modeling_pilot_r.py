"""Prepare, run, decide, and diagnose modeling pilot R (R-338, R-340).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. Every fold job reads only the contract-v2 materialized training file;
no test row is read. `diagnose` trains nothing: it rescores the validation rows of R0 and R2
from their best checkpoints, as given and as their reverse complement.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot import decide
from capsprom.modeling_pilot_q import materialized_inputs, run_queue
from capsprom.modeling_pilot_r import load_pilot, make_rc_fit, prepare_plan, rc_diagnostic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_r_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide", "diagnose"])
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
                                   fit_factory=make_rc_fit, device=args.device)}  # fmt: skip
    elif args.command == "decide":
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        result = {**decide(plan, pilot.config), "parameter_counts": pilot.config["parameter_matching"]["counts"]}
    else:
        result = rc_diagnostic(pilot, ROOT, output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
