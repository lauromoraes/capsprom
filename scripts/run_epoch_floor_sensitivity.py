"""Epoch-floor sensitivity of the local G1 and G3 final fits (configs/epoch_floor_sensitivity_v1.yaml).

  collect  --unit U: read the stored inner validation curves of U in this run folder (read
           only, no gate) and write outputs/<contract stem>/<U>/curves.json.
  k        --unit U --curves C [--measurement M] --out O: K per dataset from a curves record
           and, for the final record, the completed measurement plan M; trains nothing.
  measure  --unit U --release R: rerun, with early stopping off, the inner folds of the
           datasets that the provisional K record of U marks `needs_extension`
           (measurement_enabled).
  floor    --unit U --release R: plan the floor fits from the final K record of U and train
           those whose floor differs from the selected epoch (floor_fits_enabled).
  report   --unit U: counts of the unit's plan state; trains nothing.

Run it from the unit's run folder (--root, by default the checkout holding this script).
No test file is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import epoch_floor
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/epoch_floor_sensitivity_v1.yaml")
RECORDS = Path("manifests/provenance/epoch_floor_sensitivity_v1")


def _release_record(release: Path, unit: str, key: str, root: Path) -> tuple[dict, str]:
    import yaml

    scope = yaml.safe_load(release.read_text(encoding="utf-8"))["scope"]
    path = root / scope[key][unit]["path"]
    digest = sha256_file(path)
    if digest != scope[key][unit]["sha256"]:
        raise ValueError(f"the {key} record of {unit} differs from the release")
    return json.loads(path.read_text(encoding="utf-8")), digest


def main(argv: list[str] | None = None) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("collect", "k", "measure", "floor", "report"))
    parser.add_argument("--unit", required=True)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--curves", type=Path)
    parser.add_argument("--measurement", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    sensitivity = epoch_floor.load_sensitivity(root / args.contract, root)
    if args.unit not in sensitivity.units:
        raise ValueError(f"unknown unit {args.unit}")
    out_root = sensitivity.output_root(root, args.unit)
    group = sensitivity.units[args.unit].group
    paths = epoch_floor.g3_paths if group == "G3" else epoch_floor.g1_paths

    if args.command == "collect":
        record = epoch_floor.collect_curves(sensitivity, args.unit, root)
        write_json_atomic(out_root / "curves.json", record)
        result = {"curves": str(out_root / "curves.json"), "sha256": sha256_file(out_root / "curves.json")}
    elif args.command == "k":
        curves = json.loads(args.curves.read_text(encoding="utf-8"))
        extended, measurement_sha = None, None
        if args.measurement is not None:
            extended = epoch_floor.extended_curves(json.loads(args.measurement.read_text(encoding="utf-8")), curves)
            measurement_sha = sha256_file(args.measurement)
        record = epoch_floor.k_record(sensitivity, args.unit, curves, curves_sha256=sha256_file(args.curves),
                                      extended=extended, measurement_sha256=measurement_sha)  # fmt: skip
        write_json_atomic(args.out, record)
        result = {"k_record": str(args.out), "sha256": sha256_file(args.out), "needs_extension": record["needs_extension"]}
    elif args.command == "measure":
        release = sensitivity.gate("measurement_enabled", args.release)
        provisional, _ = _release_record(args.release, args.unit, "provisional_k", root)
        stored = json.loads((out_root / "curves.json").read_text(encoding="utf-8"))
        if sha256_file(out_root / "curves.json") != provisional["curves_sha256"]:
            raise ValueError("the curves on the host differ from those of the provisional K record")
        plan = epoch_floor.load_or_create_plan(sensitivity, args.unit, root, provisional)
        rerun, _ = paths(sensitivity, args.unit, root, device=args.device, release_sha256=release)
        plan = epoch_floor.run_measurement(sensitivity, args.unit, root, plan, stored, rerun, max_fits=args.max_fits)
        result = _counts(plan)
    elif args.command == "floor":
        release = sensitivity.gate("floor_fits_enabled", args.release)
        final_k, digest = _release_record(args.release, args.unit, "final_k", root)
        plan = epoch_floor.load_or_create_plan(sensitivity, args.unit, root, final_k)  # no reruns: an empty measurement
        _, strategy_a = epoch_floor._strategy_a_jobs(sensitivity.units[args.unit], root)
        plan = epoch_floor.add_final_jobs(sensitivity, args.unit, root, plan, final_k, digest, strategy_a)
        _, fit = paths(sensitivity, args.unit, root, device=args.device, release_sha256=release)
        plan = epoch_floor.run_floor_fits(sensitivity, args.unit, root, plan, fit, release_sha256=release, max_fits=args.max_fits)
        result = _counts(plan)
    else:
        result = _counts(json.loads((out_root / "plan_state.json").read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2, default=str))
    return result


def _counts(plan: dict) -> dict[str, object]:
    counts: dict[str, int] = {}
    for job in plan["jobs"]:
        key = f"{job['stage']}:{job['status']}"
        counts[key] = counts.get(key, 0) + 1
    disagree = sum(job["stage"] == "measure" and job.get("agrees_with_stored_curve") is False for job in plan["jobs"])
    return {"unit": plan["unit"], "counts": counts, "reruns_disagreeing_with_stored_curves": disagree,
            "test_partitions_read": plan["test_partitions_read"]}  # fmt: skip


if __name__ == "__main__":
    main()
