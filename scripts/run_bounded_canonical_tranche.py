"""Run exactly the inner folds authorized by a bounded campaign release."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

import yaml


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--exit-code-path", type=Path, required=True)
    parser.add_argument(
        "--in-process",
        action="store_true",
        help="Run every job in this process instead of one process per job. The jobs, "
        "their order, the fail-stop rule, and the results are the same; interpreter "
        "start-up, imports, and tracking-store set-up are paid once.",
    )
    args = parser.parse_args()

    release = yaml.safe_load(args.release.read_text(encoding="utf-8"))
    scope = release["scope"]
    gates = release["execution_gates"]
    folds = [int(fold) for fold in scope["folds"]]
    seeds = [int(seed) for seed in scope.get("seeds", [scope.get("seed")])]
    if len(set(seeds)) != len(seeds):
        raise ValueError("release repeats a seed")
    # One dataset_id, or a dataset_ids list run in its order (both only when they agree);
    # each job rechecks the release through canonical_neural.released_inner_fold_datasets.
    if "dataset_ids" not in scope and "dataset_id" not in scope:
        raise ValueError("release must name dataset_id or dataset_ids")
    dataset_ids = [str(item) for item in scope.get("dataset_ids", [scope.get("dataset_id")])]
    if not dataset_ids or len(set(dataset_ids)) != len(dataset_ids):
        raise ValueError("release repeats a dataset")
    if "dataset_id" in scope and [str(scope["dataset_id"])] != dataset_ids:
        raise ValueError("release names dataset_id and dataset_ids inconsistently")
    if scope["maximum_new_inner_fits"] != len(dataset_ids) * len(folds) * len(seeds):
        raise ValueError("released fold count differs from the bounded maximum")
    if not gates["authorized_inner_folds_enabled"]:
        raise ValueError("bounded inner-fold execution is disabled")
    if any(
        gates[name]
        for name in (
            "additional_inner_folds_enabled",
            "final_fits_enabled",
            "external_test_enabled",
            "embedding_jobs_enabled",
        )
    ):
        raise ValueError("release opens a gate outside the bounded inner folds")

    command_prefix = [
        sys.executable,
        "-m",
        "capsprom",
        "run-neural-canonical-fold",
        "--release",
        str(args.release),
        str(args.contract),
        str(args.output_dir),
    ]
    exit_code = 0
    try:
        for dataset_id in dataset_ids:
            for seed in seeds:
                for fold in folds:
                    if args.in_process:
                        from capsprom.canonical_neural import run_canonical_inner_fold_job

                        report = run_canonical_inner_fold_job(
                            args.contract,
                            args.output_dir,
                            dataset_id,
                            seed,
                            fold,
                            release_path=args.release,
                        )
                        print(json.dumps(report, indent=2), flush=True)
                    else:
                        subprocess.run(
                            [*command_prefix, dataset_id, str(seed), str(fold)], check=True
                        )
    except subprocess.CalledProcessError as exc:
        exit_code = int(exc.returncode)
    except Exception as exc:  # in-process job failure: same exit codes as the CLI
        traceback.print_exc()
        exit_code = 2 if isinstance(exc, (OSError, ValueError)) else 1
    finally:
        args.exit_code_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.exit_code_path.with_suffix(args.exit_code_path.suffix + ".tmp")
        temporary.write_text(f"{exit_code}\n", encoding="utf-8")
        os.replace(temporary, args.exit_code_path)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
