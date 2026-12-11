"""Coding-fraction reference and coding strata of the local final models (configs/coding_reference_v1.yaml).

  --release <file>: check the release and every pin, then write the report under its output folder.

Run from the repository root with PYTHONPATH=src.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from capsprom import coding_reference

CONTRACT = Path("configs/coding_reference_v1.yaml")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--release", type=Path, required=True)
    args = parser.parse_args(argv)
    stage = coding_reference.open_stage(Path.cwd(), CONTRACT, args.release)
    coding_reference.run(stage)
    print(f"report written to {stage.output_dir / 'coding_reference_report.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
