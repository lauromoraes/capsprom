"""Run SparseCapsProm content-pooling stage 1 (configs/sparse_content_stage1_v1.yaml); resumable."""

from __future__ import annotations

import argparse
from pathlib import Path

from capsprom.sparse_content_stage1 import run


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path("configs/sparse_content_stage1_v1.yaml")
    )
    parser.add_argument("--output", type=Path, default=Path("outputs/sparse_content_stage1_v1"))
    parser.add_argument("--device", default="cuda")
    parser.add_argument(
        "--limit", type=int, help="run at most this many pending units (smoke check)"
    )
    args = parser.parse_args(argv)
    run(args.config, args.output, args.device, args.limit)


if __name__ == "__main__":
    main()
