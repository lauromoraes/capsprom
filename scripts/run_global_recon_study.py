"""Run the global studies on recon, E15 (CapsProm) and E16 (CNN) (R-261 to R-267).

Every step is blocked by its gate unless an exact release is given:
  materialize: materialization_enabled of the training contract, or --release
  screen:      screening_enabled of the study contract, or --release (stage 1, fold 0)
  search:      search_enabled of the study contract, or --release (stage 2, TPE)
  report:      reads the screening plan and the search ledger; trains nothing

Outputs go to outputs/<study file stem>/{screening,search}; each fit has an MLflow run in
outputs/<study file stem>/mlflow.db. Every step resumes from its state file.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.recon_global import (
    load_study,
    materialize_recon_training,
    run_recon_screening,
    screening_scores,
)
from capsprom.search import dataset_regret, run_search, select_lock

ROOT = Path(__file__).resolve().parents[1]
TRAINING = Path("configs/prokaryotic_recon_training_v1.yaml")
STUDY = Path("configs/capsprom_global_recon_study_v1.yaml")


def report(study_path: Path, root: Path) -> dict[str, object]:
    study = load_study(study_path, root)
    result: dict[str, object] = {"study_contract_sha256": study.sha256}
    plan_path = study.output_root / "screening" / "plan.json"
    if plan_path.exists():
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        statuses = [job["status"] for job in plan["jobs"]]
        result["screening"] = {
            "jobs": len(statuses),
            **{status: statuses.count(status) for status in sorted(set(statuses))},
            "scores": screening_scores(plan, study.weights),
        }
    ledger_path = study.output_root / "search" / "ledger.json"
    if ledger_path.exists():
        settings = study.search_settings()
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        states = [trial["state"] for trial in ledger["trials"]]
        search: dict[str, object] = {
            "trials": len(states),
            "fits_completed": ledger["fits_completed"],
            **{state: states.count(state) for state in sorted(set(states))},
        }
        if len(states) == settings.trials and "running" not in states:
            lock = select_lock(ledger, settings.lock_delta)
            search["lock"] = lock
            search["regret"] = dataset_regret(ledger, settings, lock["trial"])
        result["search"] = search
    return result


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    materialize = commands.add_parser("materialize")
    materialize.add_argument("--contract", type=Path, default=TRAINING)
    materialize.add_argument("--release", type=Path)
    for name in ("screen", "search"):
        command = commands.add_parser(name)
        command.add_argument("--study", type=Path, default=STUDY)
        command.add_argument("--release", type=Path)
        command.add_argument("--max-fits", type=int)
        command.add_argument("--device", default="cuda")
    commands.add_parser("report").add_argument("--study", type=Path, default=STUDY)
    args = parser.parse_args(argv)

    if args.command == "materialize":
        result = materialize_recon_training(root / args.contract, root, release_path=args.release)
    elif args.command == "report":
        result = report(root / args.study, root)
    else:
        study = load_study(root / args.study, root)
        gate = "screening_enabled" if args.command == "screen" else "search_enabled"
        release = study.gate(gate, args.release)
        stage = "screening" if args.command == "screen" else "search"
        if args.command == "screen":
            configurations = study.screening_configurations(root)
        else:
            space, settings = study.search_space(), study.search_settings()
        fit = study.fit(root, stage, device=args.device, release_sha256=release)
        if args.command == "screen":
            run_recon_screening(
                configurations,
                study.identities,
                fit,
                study.output_root / stage / "plan.json",
                max_fits=args.max_fits,
            )
        else:
            run_search(
                settings,
                space,
                study.output_root / stage / "ledger.json",
                fit,
                max_fits=args.max_fits,
            )
        result = report(root / args.study, root)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
