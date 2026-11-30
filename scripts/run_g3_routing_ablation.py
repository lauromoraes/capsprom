"""Run ablation E8, uniform routing at the local G3 lock (configs/capsprom_g3_routing_ablation_v1.yaml, R-339).

  check:  reruns arm D (the lock, dynamic routing) on fold 0, seed 13 of the three pilot
          datasets and compares it with the pinned stage-3 plan state; arm U waits for it.
  epochs: the inner folds of arm U for the ten run seeds (U's own epoch selection).
  final:  the ready strategy-A final fits of arm U.
  report: plan counts, the equivalence check, and the descriptive inner reading; trains nothing.

Every training command needs training_enabled, in the contract or in a release that opens
it alone, and reads only the materialized training files of training contract v2. No test
file is read here.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/capsprom_g3_routing_ablation_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    from capsprom import g3_final
    from capsprom import g3_routing_ablation as e8

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "epochs", "final", "report"))
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args(argv)
    ablation = e8.load_ablation(root / args.contract, root)
    stage = ablation.stage
    if args.command == "report":
        plan = g3_final.load_or_create_plan(stage) if stage.plan_path.exists() else {"jobs": []}
        check = json.loads(ablation.check_path.read_text(encoding="utf-8")) if ablation.check_path.exists() else None
        result: dict[str, object] = {"equivalence_check": check, "inner_reading": e8.inner_readout(ablation, plan)}
        if plan["jobs"]:
            result["plan"] = g3_final.plan_report(plan)
    else:
        release = ablation.gate(args.release)
        g3_final.prepare(stage, root)
        if args.command == "check":
            check_stage = dataclasses.replace(stage, output_root=stage.output_root / "equivalence")
            fit = g3_final.recon_inner_fit(check_stage, root, device=args.device, release_sha256=release)
            result = e8.run_equivalence_check(ablation, fit, release_sha256=release)
        elif args.command == "epochs":
            e8.require_check(ablation)
            fit = g3_final.recon_inner_fit(stage, root, device=args.device, release_sha256=release,
                                           adjust=e8.uniform_routing)  # fmt: skip
            result = g3_final.plan_report(g3_final.run_epoch_selection(stage, fit, release_sha256=release, max_fits=args.max_fits))
        else:
            e8.require_check(ablation)
            fit = g3_final.recon_final_fit(stage, root, device=args.device, release_sha256=release,
                                           adjust=e8.uniform_routing)  # fmt: skip
            result = g3_final.plan_report(g3_final.run_final_fits(stage, fit, release_sha256=release, max_fits=args.max_fits))
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
