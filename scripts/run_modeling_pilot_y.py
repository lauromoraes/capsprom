"""Prepare, run, decide, and measure the norms of the capsule dimension pilot (pilot Y, R-601).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. Every fold job reads only the contract-v2 materialized training file;
no test row is read. `decide` and `norms` add the pilot T anchors from the pinned pilot T plan
and refuse to run until it is pinned; `norms` trains nothing: it rescores the validation rows of
each fold from its best checkpoint.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot_q import materialized_inputs, run_queue
from capsprom.modeling_pilot_y import decide, load_pilot, load_plan, make_y_fit, norms, prepare_plan

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_y_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide", "norms"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    args = parser.parse_args()
    pilot = load_pilot(ROOT / args.config, ROOT)
    output = pilot.output_root
    anchor_dir = ROOT / pilot.config["design"]["anchor_output_root"]
    anchor_dir = anchor_dir if anchor_dir.exists() else None
    if args.command == "prepare":
        plan = prepare_plan(pilot, materialized_inputs(pilot, ROOT), output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "run":
        result = {"ran": run_queue(pilot, ROOT, output, release_path=args.release, limit=args.limit,
                                   fit_factory=make_y_fit, device=args.device)}  # fmt: skip
    elif args.command == "decide":
        result = decide(load_plan(pilot, ROOT, output), pilot.config, output, anchor_dir)
    else:
        result = norms(pilot, ROOT, load_plan(pilot, ROOT, output), output, anchor_dir, device=args.device or "cpu")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
