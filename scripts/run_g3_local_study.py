"""Run the local G3 CapsProm search of E3 (configs/capsprom_g3_local_study_v1.yaml, R-282).

  search: search_enabled of the study contract, or --release that opens it alone. Studies
          run one after another in training-contract order (or only --dataset); each
          resumes from outputs/<study stem>/search/<dataset>/ledger.json. --max-fits bounds
          the fits of this call across datasets.
  rerun-failed: R-121 rule 1; refits the missing folds of one failed trial of one dataset
          with its configuration and records the reason (search_enabled, as for search).
  final:  stage 3 under configs/capsprom_g3_local_final_v1.yaml (R-305, R-306), or under
          --contract configs/capsprom_g3_local_final_v2.yaml, the refit with F1 at twice the
          lock rate (R-539, R-544):
          --stage epochs runs the per-seed inner folds (epoch_selection_enabled),
          --stage final the ready final fits (final_fits_enabled), --stage report trains
          nothing and adds the seed-42 comparison with the search fits; --stage test
          scores the final models on the test panels (capsprom.g3_test, R-328) and needs
          its release (test_evaluation_enabled, plus the gate of the protocol v6 execution
          successor); --max-fits then bounds the scored jobs. --stage test-descriptive scores
          nothing: on the workstation it reads the returned row predictions and writes the
          GC-only and CDS-only references, the coding strata, and the per-source reading
          (capsprom.g3_test_descriptive, R-331), under its own release.
  report: per-dataset trial counts and, for a finished study, the rule-B lock; trains nothing.

Every stage except `final --stage test` reads only the materialized training files of
training contract v2, checked against its materialization record before the first fit.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.g3_local import check_materialized, load_local_study, study_report
from capsprom.search import rerun_infrastructure_failure, run_search

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("configs/capsprom_g3_local_study_v1.yaml")
FINAL = Path("configs/capsprom_g3_local_final_v1.yaml")


def report(study_path: Path, root: Path) -> dict[str, object]:
    study = load_local_study(study_path, root)
    return {
        "study_contract_sha256": study.sha256,
        "studies": {dataset: study_report(study, dataset) for dataset in study.datasets},
    }


def search(args: argparse.Namespace, root: Path) -> None:
    study = load_local_study(root / args.study, root)
    release = study.gate("search_enabled", args.release)
    check_materialized(study, root)
    if args.dataset is not None and args.dataset not in study.datasets:
        raise ValueError(f"{args.dataset} is not a dataset of the study")
    datasets = [args.dataset] if args.dataset else list(study.datasets)
    space = study.space()
    fit = study.fit(root, device=args.device, release_sha256=release)
    remaining = args.max_fits
    for dataset in datasets:
        path = study.ledger_path(dataset)
        before = json.loads(path.read_text(encoding="utf-8"))["fits_completed"] if path.exists() else 0
        ledger = run_search(study.settings(dataset), space, path, fit, max_fits=remaining)
        if remaining is not None:
            remaining -= ledger["fits_completed"] - before
            if remaining <= 0:
                return


def rerun_failed(args: argparse.Namespace, root: Path) -> None:
    study = load_local_study(root / args.study, root)
    release = study.gate("search_enabled", args.release)
    check_materialized(study, root)
    if args.dataset not in study.datasets:
        raise ValueError(f"{args.dataset} is not a dataset of the study")
    fit = study.fit(root, device=args.device, release_sha256=release)
    rerun_infrastructure_failure(
        study.settings(args.dataset), study.space(), study.ledger_path(args.dataset), fit,
        args.trial, args.reason,
    )  # fmt: skip


def final(args: argparse.Namespace, root: Path) -> dict[str, object]:
    from capsprom import g3_final

    stage = g3_final.load_final_stage(root / args.contract, root)
    adjust = g3_final.training_adjust(stage.contract)  # None under v1; F1 and the rate factor under v2, plus SB2 under v3
    if args.stage == "report":
        plan = g3_final.load_or_create_plan(stage)
        if adjust is not None:  # the v2 fits differ from the search by design; no seed-42 check
            return g3_final.plan_report(plan)
        return {**g3_final.plan_report(plan), "seed_42": g3_final.seed_42_comparison(stage, plan)}
    if args.stage == "test":
        from capsprom import g3_test

        from capsprom import recon_test

        test_stage = recon_test.apply(g3_test.load_test_stage(stage, root, args.release), root, args.release)
        g3_final.prepare(stage, root)
        predict = g3_test.checkpoint_predictor(g3_test.training_settings(stage, args.device), device=args.device,
                                               adjust=adjust)
        plan = g3_test.run_test_scoring(test_stage, predict, max_jobs=args.max_fits)
        counts: dict[str, int] = {}
        for job in plan["jobs"]:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        return {"test_jobs": counts, "test_partitions_read": plan["test_partitions_read"]}
    if args.stage == "test-descriptive":
        from capsprom import g3_test_descriptive

        report = g3_test_descriptive.run_descriptive(g3_test_descriptive.load_descriptive_stage(stage, root, args.release))
        return {"datasets": len(report["datasets"]), "per_source": report["per_source"]}
    gate = "epoch_selection_enabled" if args.stage == "epochs" else "final_fits_enabled"
    release = stage.gate(gate, args.release)
    # a shard of a run split by dataset across processes (R-853); without it, every dataset
    shard = {"datasets": tuple(args.datasets.split(","))} if args.datasets else {}
    g3_final.prepare(stage, root, *shard.values())
    if args.stage == "epochs":
        fit = g3_final.recon_inner_fit(stage, root, device=args.device, release_sha256=release, adjust=adjust, **shard)
        plan = g3_final.run_epoch_selection(stage, fit, release_sha256=release, max_fits=args.max_fits, **shard)
    else:
        fit = g3_final.recon_final_fit(stage, root, device=args.device, release_sha256=release, adjust=adjust, **shard)
        plan = g3_final.run_final_fits(stage, fit, release_sha256=release, max_fits=args.max_fits, **shard)
    return g3_final.plan_report(plan)


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("search")
    command.add_argument("--study", type=Path, default=STUDY)
    command.add_argument("--release", type=Path)
    command.add_argument("--dataset")
    command.add_argument("--max-fits", type=int)
    command.add_argument("--device", default="cuda")
    rerun = commands.add_parser("rerun-failed")
    rerun.add_argument("--study", type=Path, default=STUDY)
    rerun.add_argument("--release", type=Path)
    rerun.add_argument("--dataset", required=True)
    rerun.add_argument("--trial", type=int, required=True)
    rerun.add_argument("--reason", required=True)
    rerun.add_argument("--device", default="cuda")
    stage3 = commands.add_parser("final")
    stage3.add_argument("--contract", type=Path, default=FINAL)
    stage3.add_argument("--stage", choices=("epochs", "final", "report", "test", "test-descriptive"), required=True)
    stage3.add_argument("--release", type=Path)
    stage3.add_argument("--max-fits", type=int)
    stage3.add_argument("--datasets", help="comma-separated shard of the epochs or final stage (R-853)")
    stage3.add_argument("--device", default="cuda")
    commands.add_parser("report").add_argument("--study", type=Path, default=STUDY)
    args = parser.parse_args(argv)
    if args.command == "final":
        result = final(args, root)
        print(json.dumps(result, indent=2, default=str))
        return result
    if args.command == "search":
        search(args, root)
    elif args.command == "rerun-failed":
        rerun_failed(args, root)
    result = report(root / args.study, root)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
