"""Run or diagnose the primary-scale pilot (configs/capsprom_primary_scale_pilot_v1.yaml).

  run:      trains the pending fits, b0 first; it stops before the other arms if a b0 fit
            collapses or fails. It needs the owner's approval of the contract and, while
            training_enabled is closed there, --release (an authorized release opening that gate alone)
  control:  reports the b0 stage (collapses, failures, late starts); trains nothing
  readout:  applies the contract's decision rule (rules 1 to 5 and 7) to the returned plans
  diagnose: capsule diagnostics of every completed fit's best checkpoint, on CPU; trains nothing
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.primary_scale_pilot import control_check, diagnose, load_pilot, read, run

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_primary_scale_pilot_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--release", type=Path)
    run_parser.add_argument("--device", default="cuda")
    run_parser.add_argument("--max-fits", type=int)
    for name in ("control", "readout", "diagnose"):
        commands.add_parser(name).add_argument("--output-root", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        release = root / args.release if args.release else None
        result: dict[str, object] = run(root / CONTRACT, root, release_path=release, device=args.device,
                                        max_fits=args.max_fits)  # fmt: skip
    elif args.command == "control":
        pilot = load_pilot(root / CONTRACT, root)
        output_root = args.output_root or root / pilot["execution"]["output_root"]
        bases = {base["id"]: base for base in pilot["base_configurations"]}
        result = control_check(output_root, [int(s) for s in pilot["design"]["seeds"]], bases)
        result["contract_sha256"] = pilot["_sha256"]
    elif args.command == "readout":
        result = read(root / CONTRACT, root, args.output_root)
    else:
        result = diagnose(root / CONTRACT, root, args.output_root)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
