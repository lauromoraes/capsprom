"""Prepare, check the W0 anchor, probe, run, diagnose, and decide the PGCaps shift control (R-917 to R-919).

Every training step (check-anchor, probe, run) needs an exact release (--release) that opens this
contract's training. Fold jobs read only the contract-v2 materialized training files; no test row
is read. `diagnose` trains nothing: it needs pilot W's run output (--anchor-output) for W0 and the
trio pilot's run output (--trio-output) for PG1, PG2v5 and PG2pv5. `decide` reads its diagnostics.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.pgcaps_shift_control import check_anchor, decide, diagnose, load_pilot, prepare, run_queue, timing_probe
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/pgcaps_shift_control_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "check-anchor", "probe", "run", "diagnose", "decide"])
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--epochs", type=int, default=2, help="probe only")
    parser.add_argument("--device", choices=["cpu", "cuda"])
    parser.add_argument("--anchor-output", type=Path, help="diagnose only: pilot W's run output folder")
    parser.add_argument("--trio-output", type=Path, help="diagnose only: the trio pilot's run output folder")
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
    elif args.command == "diagnose":
        if args.anchor_output is None or args.trio_output is None:
            parser.error("diagnose needs --anchor-output and --trio-output")
        result = diagnose(pilot, ROOT, output, anchor_output=args.anchor_output, trio_output=args.trio_output,
                          device=args.device or "cpu")  # fmt: skip
        result = {"units": len(result)}
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        diagnostics = json.loads((output / "diagnostics.json").read_text(encoding="utf-8"))
        result = decide(plan, diagnostics, pilot.config, output)
        write_json_atomic(output / "decide.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
