"""Prepare, run, decide, and diagnose modeling pilot U (R-535, R-545, R-553).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. Every fold job reads only the contract-v2 materialized training file;
no test row is read. `prepare` also builds the -10 PWMs, one per dataset and inner fold, from
the four training folds. `diagnose` trains nothing: it rescores the validation rows of each
fold from its best checkpoint.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot_q import materialized_inputs, run_queue
from capsprom.modeling_pilot_u import (
    decide,
    diagnose,
    load_pilot,
    make_u_fit,
    minus10_pwms,
    prepare_plan,
    read_rows,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/modeling_pilot_u_v1.yaml")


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
        files = materialized_inputs(pilot, ROOT)
        pwms = minus10_pwms({dataset: read_rows(ROOT, entry) for dataset, entry in files.items()})
        plan = prepare_plan(pilot, files, pwms, output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]],
                  "minus10_pwm_sha256": plan["minus10_pwm"]["sha256"]}  # fmt: skip
    elif args.command == "run":
        result = {"ran": run_queue(pilot, ROOT, output, release_path=args.release, limit=args.limit,
                                   fit_factory=make_u_fit, device=args.device)}  # fmt: skip
    elif args.command == "decide":
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        result = decide(plan, pilot.config, output)
    else:
        result = diagnose(pilot, ROOT, output, device=args.device or "cpu")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
