"""Run the early collapse predictor (configs/early_collapse_predictor_v1.yaml, R-951).

  development: the development features, the leave-one-run-out choice, and the frozen record
               under manifests/provenance/early_collapse_predictor_v1/
  held-out:    readings R1 to R4 on the dimension pilot, once, and only with that record committed

Both steps need their gate opened in the contract. A run whose state files are not under the
repository root is given with --root <run>=<path>; every run is checked against its digest first.
Histories are read only: nothing is trained and no test partition is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.early_collapse_predictor import OUTPUT, develop, load, read_held_out
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/early_collapse_predictor_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    development = commands.add_parser("development")
    development.add_argument(
        "--with-sensitivity", action="store_true", help="add the G3 search trials; descriptive"
    )
    held_out = commands.add_parser("held-out")
    for sub in (development, held_out):
        sub.add_argument("--root", action="append", default=[], metavar="RUN=PATH")
    args = parser.parse_args(argv)
    roots = {}
    for item in args.root:
        run, _, path = item.partition("=")
        if not path:
            parser.error(f"--root wants RUN=PATH, not {item!r}")
        roots[run] = Path(path)
    contract = load(root / CONTRACT, root)
    if args.command == "development":
        result = develop(contract, root, roots=roots, with_sensitivity=args.with_sensitivity)
    else:
        result = read_held_out(contract, root, roots=roots)
        write_json_atomic(root / OUTPUT / "held_out_readings.json", result)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
