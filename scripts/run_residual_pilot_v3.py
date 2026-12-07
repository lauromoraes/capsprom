"""Run or read the bn_branch rate pilot (configs/capsprom_global_recon_residual_pilot_v3.yaml).

run:      the equivalence check (one dropout pilot fit retrained from scratch), then, only if it
          matches, the pending fits of the two new arms. training_enabled is closed in the
          contract, so it needs --release (an authorized release that opens that gate alone)
readout:  applies the contract's decision rule to the returned plans and the anchor snapshots
diagnose: capsule diagnostics of every completed new fit's best checkpoint, on CPU; trains nothing
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.residual_pilot_v3 import diagnose, read, run

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_global_recon_residual_pilot_v3.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--release", type=Path)
    run_parser.add_argument("--device", default="cuda")
    run_parser.add_argument("--max-fits", type=int)
    for name in ("readout", "diagnose"):
        commands.add_parser(name).add_argument("--output-root", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        release = root / args.release if args.release else None
        result: dict[str, object] = run(root / CONTRACT, root, release_path=release, device=args.device,
                                        max_fits=args.max_fits)  # fmt: skip
    elif args.command == "readout":
        result = read(root / CONTRACT, root, args.output_root)
    else:
        result = diagnose(root / CONTRACT, root, args.output_root)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
