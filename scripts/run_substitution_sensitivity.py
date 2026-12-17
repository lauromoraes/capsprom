"""Substitution sensitivity (E11, thesis Exp 8) under configs/substitution_sensitivity_v2.yaml.

  --release <file> --stage 1a|1b [--shard i/n]: score the jobs of one stage, or every n-th job from
  i in one of n parallel processes; the release must open that stage's gate alone.
  --readout: over every shard plan, once all jobs are done: the repetition readout of stage 1a,
  or the descriptive reading of stage 1b (regional summaries over dependency clusters, profiles).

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
        plans = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(run.output_dir.glob("plan_state*.json"))]
        window = run.contract["perturbation"]["window_substitution"]
        if args.stage == "1a":
            result = sr.repetition_readout(run.output_dir, plans, [int(r) for r in window["repetition_candidates"]],
                                           float(window["monte_carlo_se_limit"]))  # fmt: skip
        else:
            from capsprom.confirmatory_contrasts import dataset_clusters

            contrasts = sr._load(Path("configs/confirmatory_contrasts_v2.yaml"))
            clusters, primary = dataset_clusters(contrasts, Path.cwd())
            reading = run.contract["reading"]
            result = sr.descriptive_readout(
                run.output_dir, plans, clusters, primary, [c.removesuffix(" (main)") for c in reading["comparisons"]],
                contrasts["uncertainty"], length=int(run.scope["window_length"]),
                regions=run.contract["perturbation"]["arrangement"]["elements"], tss_index=int(run.contract["data"]["tss_index"]))  # fmt: skip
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
