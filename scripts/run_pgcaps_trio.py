"""Prepare, check the W0 anchor, probe, run, decide, and diagnose the PGCaps trio pilot (R-775, R-791).

Every training step (check-anchor, probe, run) needs an exact release (--release) that opens this
contract's training. Fold jobs read only the contract-v2 materialized training files; no test row
is read. `diagnose` trains nothing; W0 enters it only with --anchor-output, pilot W's run folder.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.pgcaps_trio import check_anchor, decide, diagnose, load_pilot, prepare, run_queue, timing_probe

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/pgcaps_trio_pilot_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "check-anchor", "probe", "run", "decide", "diagnose"])
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--epochs", type=int, default=2, help="probe only")
    parser.add_argument("--device", choices=["cpu", "cuda"])
    parser.add_argument("--anchor-output", type=Path, help="diagnose only: pilot W's run output folder")
    args = parser.parse_args()
    pilot = load_pilot(ROOT / CONFIG, ROOT)
    output = pilot.output_root
    if args.command == "prepare":
        plan = prepare(pilot, ROOT, output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "check-anchor":
        result = check_anchor(pilot, ROOT, output, release_path=args.release, device=args.device)
    elif args.command == "probe":
        result = timing_probe(pilot, ROOT, output, release_path=args.release, epochs=args.epochs, device=args.device)
    elif args.command == "run":
        result = {"ran": run_queue(pilot, ROOT, output, release_path=args.release, limit=args.limit,
                                   device=args.device)}  # fmt: skip
    elif args.command == "decide":
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        result = decide(plan, pilot.config, output)
    else:
        result = diagnose(pilot, ROOT, output, device=args.device or "cpu", anchor_output=args.anchor_output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
