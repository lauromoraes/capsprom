"""Prepare, run, decide, and diagnose modeling pilot W (R-560, R-566 to R-568).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. Every fold job reads only the contract-v2 materialized training file;
no test row is read. `diagnose` trains nothing: it rescores the validation rows of each fold
from its best checkpoint.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot_q import materialized_inputs, prepare_plan, run_queue
from capsprom.modeling_pilot_w import decide, diagnose, load_pilot, make_w_fit

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_w_v1.yaml")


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
                                   fit_factory=make_w_fit, device=args.device)}  # fmt: skip
    elif args.command == "decide":
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        result = decide(plan, pilot.config, output)
    else:
        result = diagnose(pilot, ROOT, output, device=args.device or "cpu")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
