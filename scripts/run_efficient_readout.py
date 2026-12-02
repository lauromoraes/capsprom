"""Prepare, run, and read the Efficient CapsProm readout (configs/efficient_capsprom_readout_v1.yaml; R-453).

Training is blocked by the contract's training_enabled gate unless an exact release is given
with --release. Every fold job reads only the contract-v2 materialized training file of the
search; no test row is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.efficient_readout import load_readout, make_fit, materialized_inputs, readout, with_anchor
from capsprom.modeling_pilot_q import prepare_plan, run_queue

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/efficient_capsprom_readout_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    args = parser.parse_args()
    contract = load_readout(ROOT / args.config, ROOT)
    output = contract.output_root
    if args.command == "prepare":
        plan = prepare_plan(contract, materialized_inputs(contract, ROOT), output)
        result = {"units": len(plan["units"]), "datasets": [d["dataset_id"] for d in plan["datasets"]]}
    elif args.command == "run":
        result = {"ran": run_queue(contract, ROOT, output, release_path=args.release, limit=args.limit,
                                   fit_factory=make_fit, device=args.device)}
    else:
        plan = with_anchor(json.loads((output / "plan_state.json").read_text(encoding="utf-8")), contract, ROOT)
        result = readout(plan, contract)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
