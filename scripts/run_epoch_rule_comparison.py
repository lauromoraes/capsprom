"""Median against max epoch rule (configs/epoch_rule_comparison_v1.yaml, R-471).

  compare  --unit U --curves C [--floor-measurement F] [--measurement M] --out O: the
           leave-one-fold-out record of U from its pinned curves record, the epoch-floor
           reruns F, and the reruns M of this comparison; trains nothing. Without M it is
           the provisional record and lists the folds that need extension.
  measure  --unit U --release R: rerun, with early stopping off, the folds that the
           provisional record of U lists (measurement_enabled).
  decide   --records R1 R2 ... --out O: the decision record over the final unit records.
  report   --unit U: counts of the unit's measurement plan; trains nothing.

No test file is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import epoch_floor, epoch_rule_comparison
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/epoch_rule_comparison_v1.yaml")


def _pinned(path: Path, pin: dict | None, what: str) -> dict:
    if pin is None or sha256_file(path) != pin["sha256"]:
        raise ValueError(f"the {what} differs from the one pinned in the contract")
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("compare", "measure", "decide", "report"))
    parser.add_argument("--unit")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--curves", type=Path)
    parser.add_argument("--floor-measurement", type=Path)
    parser.add_argument("--measurement", type=Path)
    parser.add_argument("--records", type=Path, nargs="+")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    comparison = epoch_floor.load_sensitivity(root / args.contract, root)

    if args.command == "decide":
        records = [json.loads(path.read_text(encoding="utf-8")) for path in args.records]
        if sorted(r["unit"] for r in records) != sorted(comparison.units):
            raise ValueError("the decision needs exactly one final record per unit")
        if any(r["rule_sha256"] != comparison.rule_sha256 for r in records):
            raise ValueError("a record belongs to another rule")
        record = {"schema_version": 1, "rule_sha256": comparison.rule_sha256,
                  "records_sha256": {r["unit"]: sha256_file(p) for r, p in zip(records, args.records)},
                  **epoch_rule_comparison.decide(records, comparison.tolerance)}  # fmt: skip
        write_json_atomic(args.out, record)
        result = {key: record[key] for key in ("gain", "primary", "per_unit_gain")}
    elif args.unit not in comparison.units:
        raise ValueError(f"unknown unit {args.unit}")
    elif args.command == "compare":
        pins = comparison.contract["inputs"][args.unit]
        curves = _pinned(args.curves, pins["curves"], "curves record")
        extended, hashes = [], {"curves_sha256": pins["curves"]["sha256"]}
        if args.floor_measurement is not None:
            extended.append(epoch_floor.extended_curves(_pinned(args.floor_measurement, pins["floor_measurement"], "floor measurement"), curves))
            hashes["floor_measurement_sha256"] = pins["floor_measurement"]["sha256"]
        elif pins["floor_measurement"] is not None:
            raise ValueError("the contract pins a floor measurement for this unit; pass it")
        if args.measurement is not None:
            plan = json.loads(args.measurement.read_text(encoding="utf-8"))
            if plan["sensitivity_contract_sha256"] != comparison.sha256 or plan["unit"] != args.unit:
                raise ValueError("the measurement plan belongs to another contract or unit")
            extended.append(epoch_floor.extended_curves(plan, curves))
            hashes["measurement_sha256"] = sha256_file(args.measurement)
        record = {"schema_version": 1, "rule_sha256": comparison.rule_sha256, **hashes,
                  **epoch_rule_comparison.compare_unit(comparison.units[args.unit], curves, extended)}  # fmt: skip
        write_json_atomic(args.out, record)
        result = {"record": str(args.out), "sha256": sha256_file(args.out), "needs_extension": len(record["needs_extension"])}
    elif args.command == "measure":
        import yaml

        release = comparison.gate("measurement_enabled", args.release)
        scope = yaml.safe_load(args.release.read_text(encoding="utf-8"))["scope"]["provisional"][args.unit]
        provisional = _pinned(root / scope["path"], scope, "provisional record")
        pins = comparison.contract["inputs"][args.unit]
        stored = _pinned(root / pins["curves"]["path"], pins["curves"], "curves record on the host")
        plan = epoch_rule_comparison.create_plan(comparison, args.unit, root, provisional)
        paths = epoch_floor.g3_paths if comparison.units[args.unit].group == "G3" else epoch_floor.g1_paths
        rerun, _ = paths(comparison, args.unit, root, device=args.device, release_sha256=release)
        plan = epoch_floor.run_measurement(comparison, args.unit, root, plan, stored, rerun, max_fits=args.max_fits)
        result = _counts(plan)
    else:
        result = _counts(json.loads((comparison.output_root(root, args.unit) / "plan_state.json").read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2, default=str))
    return result


def _counts(plan: dict) -> dict[str, object]:
    counts: dict[str, int] = {}
    for job in plan["jobs"]:
        counts[job["status"]] = counts.get(job["status"], 0) + 1
    disagree = sum(job.get("agrees_with_stored_curve") is False for job in plan["jobs"])
    return {"unit": plan["unit"], "counts": counts, "reruns_disagreeing_with_stored_curves": disagree,
            "test_partitions_read": plan["test_partitions_read"]}  # fmt: skip


if __name__ == "__main__":
    main()
