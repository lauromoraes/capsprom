"""Run the local Efficient CapsProm search (configs/efficient_capsprom_local_study_v1.yaml, R-422).

  search: search_enabled of the study contract, or --release that opens it alone. Studies
          run one after another in contract order (or only --dataset); each resumes from
          outputs/<study stem>/search/<dataset>/ledger.json. --max-fits bounds the fits of
          this call across datasets.
  report: per-dataset trial counts and, for a finished study, the rule-B lock; trains nothing.

Only the materialized training files of training contract v2 are read, checked against its
materialization record before the first fit. The refit and readout against the G3 lock are a
later stage with its own contract.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
from pathlib import Path

import yaml

from capsprom.efficient_local import load_efficient_study
from capsprom.g3_local import check_materialized, study_report
from capsprom.search import run_search

ROOT = Path(__file__).resolve().parents[1]
STUDY = Path("configs/efficient_capsprom_local_study_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("search", "report"))
    parser.add_argument("--study", type=Path, default=STUDY)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--dataset")
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args(argv)
    study = load_efficient_study(root / args.study, root)
    if args.command == "search":
        release = study.gate("search_enabled", args.release)
        if args.dataset is not None and args.dataset not in study.datasets:
            raise ValueError(f"{args.dataset} is not a dataset of the study")
        # a host release lists its share of the datasets (S4 of the 36-dataset search); others run nothing else
        hosted = yaml.safe_load(args.release.read_text(encoding="utf-8"))["scope"].get("datasets") if args.release else None
        if hosted is not None and args.dataset not in hosted:
            raise ValueError("this release names its datasets; give --dataset with one of them")
        if args.dataset is not None:  # a host holds only its datasets' files (S4), so read no other
            study = dataclasses.replace(study, datasets=(args.dataset,))
        check_materialized(study, root)
        space = study.space()
        fit = study.fit(root, device=args.device, release_sha256=release)
        remaining = args.max_fits
        for dataset in [args.dataset] if args.dataset else list(study.datasets):
            path = study.ledger_path(dataset)
            before = json.loads(path.read_text(encoding="utf-8"))["fits_completed"] if path.exists() else 0
            ledger = run_search(study.settings(dataset), space, path, fit, max_fits=remaining)
            if remaining is not None:
                remaining -= ledger["fits_completed"] - before
                if remaining <= 0:
                    break
    result = {
        "study_contract_sha256": study.sha256,
        "model": study.model_name,
        "studies": {dataset: study_report(study, dataset) for dataset in study.datasets},
    }
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
