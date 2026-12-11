"""Substitution sensitivity (E11, thesis Exp 8) under configs/substitution_sensitivity_v2.yaml.

  --release <file> --stage 1a|1b [--shard i/n]: score the jobs of one stage, or every n-th job from
  i in one of n parallel processes; the release must open that stage's gate alone.
  --readout: the stage 1a repetition readout over every shard plan, once all jobs are done.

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
    parser.add_argument("--shard", default="0/1")
    parser.add_argument("--readout", action="store_true")
    args = parser.parse_args(argv)
    index, count = (int(x) for x in args.shard.split("/"))
    run = sr.open_stage(Path.cwd(), args.release, args.stage, args.device, (index, count))
    if args.readout:
        if args.stage != "1a":
            parser.error("--readout reads stage 1a")
        plans = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(run.output_dir.glob("plan_state*.json"))]
        window = run.contract["perturbation"]["window_substitution"]
        result = sr.repetition_readout(run.output_dir, plans, [int(r) for r in window["repetition_candidates"]],
                                       float(window["monte_carlo_se_limit"]))  # fmt: skip
    else:
        plan = sr.run_stage(run, max_jobs=args.max_jobs)
        counts: dict[str, int] = {}
        for job in plan["jobs"]:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        result = {"jobs": counts, "test_partitions_read": plan["test_partitions_read"]}
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
