"""Test stage of the local G0 v2 contract (capsprom.g0_test).

Scores the test panels with the 396 final models of configs/g0_local_grid_v2.yaml and writes the
report; needs a release that opens test_evaluation_enabled of the contract alone. CPU only. Run
from the repository root with PYTHONPATH=src.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import g0_test, recon_test


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--g0-root", type=Path, required=True, help="output root holding final/plan.json and the models")
    parser.add_argument("--max-jobs", type=int)
    args = parser.parse_args(argv)
    stage = g0_test.load_g0_test_stage(args.contract, Path.cwd(), args.release, args.g0_root)
    stage = recon_test.apply(stage, Path.cwd(), args.release)
    plan = g0_test.run_g0_test_scoring(stage, max_jobs=args.max_jobs)
    counts: dict[str, int] = {}
    for job in plan["jobs"]:
        counts[job["status"]] = counts.get(job["status"], 0) + 1
    print(json.dumps({"test_jobs": counts, "test_partitions_read": plan["test_partitions_read"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
