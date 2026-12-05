"""Prepare, run, and read the readout of the capsule-dimension search of T0
(configs/efficient_capsprom_dimension_readout_v1.yaml; R-648, R-649, R-650).

  prepare: pin both locks and the training files in a new plan (refuses an existing plan).
  run:     the pending units in plan order; training is blocked by the contract's training_enabled
           gate unless an exact release is given with --release.
  decide:  the readings, reproduction checks, and degenerate-fit rates; trains nothing.
  norms:   class-capsule norms and saturated share at each best checkpoint; trains nothing.

Every fold job reads only the contract-v2 materialized training file of the searches; no test
row is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.dimension_readout import (
    load_dimension_readout,
    materialized_inputs,
    norms,
    prepare_plan,
    reading,
    run_queue,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/efficient_capsprom_dimension_readout_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide", "norms"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    args = parser.parse_args(argv)
    contract = load_dimension_readout(root / args.config, root)
    output = contract.output_root
    if args.command == "prepare":
        plan = prepare_plan(contract, materialized_inputs(contract, root), output)
        result: dict[str, object] = {"units": len(plan["units"]),
                                     "identical": [d["dataset_id"] for d in plan["datasets"] if d["identical"]]}
    elif args.command == "run":
        result = {"ran": run_queue(contract, root, output, release_path=args.release, limit=args.limit,
                                   device=args.device)}
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        if plan["config_sha256"] != contract.sha256:
            raise ValueError("readout plan and config hashes differ")
        if args.command == "decide":
            result = reading(plan, contract)
        else:
            result = norms(contract, root, plan, output, device=args.device or "cpu")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
