"""Explainability readings XA1 and XA2 (configs/capsule_internals_xa1_v1.yaml, configs/corrected_attribution_xa2_v1.yaml).

  --release <file> --stage xa1|xa2-calibration|xa2-test [--shard i/n]: run the jobs of one stage, or
  every n-th job from i; the release must open that stage's gate alone.
  An xa1 release whose scope names recompute_from and recompute_release_sha256 rebuilds the matrices
  from the responses that earlier release stored, without running any model.
  --readout: the stage readout over every shard plan, once all jobs are done (xa1: stability and
  logo subset; xa2-calibration: step rule and sanity tables; xa2-test: the 4.D agreement, which
  needs --e11-dir, the returned E11 v2 stage 1b output).

Run from the repository root with PYTHONPATH=src.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import xa_run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--stage", choices=sorted(xa_run.STAGES), required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--max-jobs", type=int)
    parser.add_argument("--shard", default="0/1")
    parser.add_argument("--readout", action="store_true")
    parser.add_argument("--e11-dir", type=Path)
    args = parser.parse_args(argv)
    index, count = (int(x) for x in args.shard.split("/"))
    run = xa_run.open_stage(Path.cwd(), args.release, args.stage, args.device, (index, count))
    if args.readout:
        if args.stage == "xa3-test":
            parser.error("xa3-test returns its arrays as they are; it has no readout")
        plans = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(run.output_dir.glob("plan_state*.json"))]
        if args.stage == "xa1":
            from capsprom.confirmatory_contrasts import dataset_clusters

            contrasts = Path("configs/confirmatory_contrasts_v2.yaml")
            clusters, _ = dataset_clusters(xa_run.sr._load(contrasts), Path.cwd())
            result = xa_run.xa1_readout(run.output_dir, plans, clusters)
        elif args.stage == "xa2-calibration":
            result = xa_run.xa2_calibration_readout(run.output_dir, plans)
        else:
            if args.e11_dir is None:
                parser.error("--e11-dir is required for the 4.D agreement")
            result = xa_run.agreement_readout(run.output_dir, args.e11_dir, plans)
        (run.output_dir / "readout.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"readout written to {run.output_dir / 'readout.json'}")
    else:
        plan = xa_run.run_stage(run, args.device, max_jobs=args.max_jobs)
        counts: dict[str, int] = {}
        for job in plan["jobs"]:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        print(json.dumps({"jobs": counts, "test_partitions_read": plan["test_partitions_read"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
