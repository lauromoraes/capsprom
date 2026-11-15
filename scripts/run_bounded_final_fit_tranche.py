"""Run exactly the final fits authorized by a bounded final-fit release."""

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
    dataset_ids = [str(item) for item in scope["dataset_ids"]]
    seeds = [int(seed) for seed in scope["seeds"]]
    if len(set(dataset_ids)) != len(dataset_ids) or len(set(seeds)) != len(seeds):
        raise ValueError("release repeats a dataset or seed")
    if scope["maximum_new_final_fits"] != len(dataset_ids) * len(seeds):
        raise ValueError("released final-fit count differs from the bounded maximum")
    # Each final fit rechecks the release gates, scope, and contract hash itself.

    command_prefix = [
        sys.executable,
        "-m",
        "capsprom",
        "run-neural-canonical-final-fit",
        str(args.contract),
        str(args.output_dir),
    ]
    exit_code = 0
    try:
        for dataset_id in dataset_ids:
            for seed in seeds:
                if args.in_process:
                    from capsprom.canonical_neural import run_canonical_final_fit_job

                    report = run_canonical_final_fit_job(
                        args.contract,
                        args.output_dir,
                        dataset_id,
                        seed,
                        release_path=args.release,
                    )
                    print(json.dumps(report, indent=2), flush=True)
                else:
                    subprocess.run(
                        [*command_prefix, dataset_id, str(seed), "--release", str(args.release)],
                        check=True,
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
