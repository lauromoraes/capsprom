"""Run or read the weight decay pilot (AdamW) (configs/capsprom_weight_decay_pilot_v1.yaml, R-489),
or the strong weight decay pilot with --contract configs/capsprom_weight_decay_pilot_v2.yaml (R-518).

  run:     trains the pending fits; training_enabled is closed in the contract, so it needs
           --release (an authorized release that opens that gate alone)
  readout: applies the contract's decision rule to the returned plans; trains nothing
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.weight_decay_pilot import load_pilot, load_plans, readout, run

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_weight_decay_pilot_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--release", type=Path)
    run_parser.add_argument("--device", default="cuda")
    run_parser.add_argument("--max-fits", type=int)
    read_parser = commands.add_parser("readout")
    read_parser.add_argument("--output-root", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        release = root / args.release if args.release else None
        output_root = run(root / args.contract, root, release_path=release, device=args.device,
                          max_fits=args.max_fits)  # fmt: skip
        result: dict[str, object] = {"output_root": str(output_root)}
    else:
        pilot = load_pilot(root / args.contract, root)
        output_root = args.output_root or root / pilot["execution"]["output_root"]
        arms = tuple(pilot["_arms"])
        result = readout(load_plans(output_root, pilot["design"]["seeds"], arms), arms)
        result["contract_sha256"] = pilot["_sha256"]
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
