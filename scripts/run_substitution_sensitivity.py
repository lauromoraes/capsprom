"""Substitution sensitivity (E11, thesis Exp 8) under configs/substitution_sensitivity_v2.yaml.

  run --release <file> --stage 1a|1b: score the jobs of one stage; the release must open that
  stage's gate alone. Stage 1a also prints the repetition readout once every job is done.

Run from the repository root with PYTHONPATH=src.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import substitution_run as sr


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--stage", choices=sorted(sr.GATES), required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--max-jobs", type=int)
    args = parser.parse_args(argv)
    run = sr.open_stage(Path.cwd(), args.release, args.stage, args.device)
    plan = sr.run_stage(run, max_jobs=args.max_jobs)
    counts: dict[str, int] = {}
    for job in plan["jobs"]:
        counts[job["status"]] = counts.get(job["status"], 0) + 1
    result = {"jobs": counts, "test_partitions_read": plan["test_partitions_read"]}
    if args.stage == "1a" and counts == {"completed": len(plan["jobs"])}:
        result["repetitions"] = sr.repetition_readout(plan, int(run.scope["repetitions"]),
                                                      float(run.contract["perturbation"]["window_substitution"]["monte_carlo_se_limit"]))  # fmt: skip
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
