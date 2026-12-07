"""Run or read the F3 counterfactual (configs/capsprom_f3_counterfactual_v1.yaml, R-749).

  run:     the equivalence check, then the 16 resumed fits; training_enabled is closed in the
           contract, so it needs --release (an authorized release that opens that gate alone)
  readout: the contract's readout over the returned states, with the collapse types; on CPU
--source-root is the residual v2 run folder (read only); outputs go under the repository root.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.f3_counterfactual import load, read, run

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_f3_counterfactual_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--release", type=Path)
    run_parser.add_argument("--device", default="cuda")
    read_parser = commands.add_parser("readout")
    for sub in (run_parser, read_parser):
        sub.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args(argv)
    contract = load(root / CONTRACT, root)
    if args.command == "run":
        release = root / args.release if args.release else None
        result = run(
            contract, root, source_root=args.source_root, release_path=release, device=args.device
        )
    else:
        result = read(contract, root, source_root=args.source_root)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
