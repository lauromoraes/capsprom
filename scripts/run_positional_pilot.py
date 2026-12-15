"""Run the positional-feature pilot for the classical baselines (capsprom.positional_pilot).

  grid:   the grid gate of the contract (`trio_grid_enabled` in v1, `full_grid_enabled` in v2),
          or --release that opens it alone; every arm and configuration on the five inner folds
          of every dataset, resumable; --max-fits bounds the fold fits of this call.
  report: the predeclared readings of a complete ledger, written beside it as report.json.

Test files are never opened. --output-root and --tracking-uri default to the contract's
bioserver04 paths; `report` also reads the pinned G0 ledgers and network plans under --root.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import positional_pilot
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/positional_classical_features_pilot_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("grid", "report"))
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--tracking-uri")
    args = parser.parse_args(argv)
    contract = root / args.contract
    release = positional_pilot.gate(contract, args.release) if args.command == "grid" else None
    pilot = positional_pilot.load_pilot(contract, root, output_root=args.output_root, tracking_uri=args.tracking_uri)
    if args.command == "grid":
        ledger = positional_pilot.run_grid(pilot, release_sha256=release, max_fits=args.max_fits)
        result = {"fits_completed": ledger["fits_completed"], "fits": 5 * len(ledger["trials"])}
    else:
        result = positional_pilot.report(pilot, *positional_pilot.read_inputs(contract, root))
        write_json_atomic(pilot.ledger_path.with_name("report.json"), result)
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
