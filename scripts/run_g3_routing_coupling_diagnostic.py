"""Measure the routing coupling of the E8 arm D checkpoints (configs/capsprom_g3_routing_coupling_diagnostic_v1.yaml, R-461).

Inference only on the fold-0 held-out training rows; resumable through results.json; no test file is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.g3_routing_coupling import run

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--contract",
        type=Path,
        default=Path("configs/capsprom_g3_routing_coupling_diagnostic_v1.yaml"),
    )
    parser.add_argument("--d-root", type=Path)
    args = parser.parse_args(argv)
    summary = run(ROOT, ROOT / args.contract, args.d_root)
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
