"""Prepare, run, and read out the capsule symmetry-breaking pilot (SB0 to SB2; R-576, R-578).

Training is blocked by the pilot config's training_enabled gate unless an exact release is
given with --release. Every fold job reads only the contract-v2 materialized training file;
no test row is read. `readout` trains nothing: it applies the contract's decision rule to a
completed plan and each fold's per-epoch validation MCC.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.symmetry_pilot import file_curves, load_pilot, make_arm_fit, readout
from capsprom.modeling_pilot_q import materialized_inputs, prepare_plan, run_queue

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/capsprom_symmetry_pilot_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "readout"])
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
                                   fit_factory=make_arm_fit, device=args.device)}  # fmt: skip
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        if plan["config_sha256"] != pilot.sha256:
            raise ValueError("pilot plan and config hashes differ")
        late = {d["dataset_id"] for d in pilot.config["design"]["datasets"] if d["role"] == "late"}
        result = readout(plan, pilot.config["decision_rule"], late, file_curves(output))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
