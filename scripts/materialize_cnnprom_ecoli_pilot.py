"""Write the pilot's model-ready conditions behind the materialization gate."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import yaml

from capsprom.data.loading import sha256_file
from capsprom.data.pilot_panels import genomic_records, native_records, write_condition
from capsprom.pilot_classical import open_gate
from capsprom.state import write_json_atomic


def _rows(path: Path, expected_sha256: str) -> list[dict[str, str]]:
    if sha256_file(path) != expected_sha256:
        raise ValueError(f"{path} hash differs from the contract")
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    args = parser.parse_args()

    contract = yaml.safe_load(args.contract.read_text(encoding="utf-8"))
    open_gate(contract, sha256_file(args.contract), "panel_materialization_enabled", args.release)
    data = contract["data"]["established"]
    native = native_records(_rows(Path(data["native_records"]), data["native_records_sha256"]))
    genomic = genomic_records(_rows(Path(data["pair_ledger"]), data["pair_ledger_sha256"]), native)

    positives = {
        panel: {r.record_id for r in records if r.label == 1 and r.partition == "test"}
        for panel, records in (("native", native), ("genomic_gc_matched", genomic))
    }
    if positives["native"] != positives["genomic_gc_matched"]:
        raise ValueError("test panels must share their positives")
    conditions = (("native", native), ("genomic_gc_matched", genomic))
    for condition, records in conditions:
        for name, counts in (
            ("train", data["training_conditions"][condition]),
            ("test", data["test_panels"][condition]),
        ):
            rows = [r for r in records if (r.partition == "test") == (name == "test")]
            observed = sum(r.label for r in rows), sum(1 - r.label for r in rows)
            if observed != (counts["positives"], counts["negatives"]):
                raise ValueError(f"{condition} {name} counts differ from the contract: {observed}")

    proposed = contract["data"]["proposed"]
    root = Path(proposed["materialized_root"])
    manifest = {"contract_sha256": sha256_file(args.contract), "conditions": {}}
    for condition, records in conditions:
        dataset_id = proposed["condition_dataset_ids"][condition]
        names = write_condition(records, root / condition, dataset_id)
        manifest["conditions"][condition] = {
            "dataset_id": dataset_id,
            **{kind: {"name": name, "sha256": sha256_file(root / condition / name)} for kind, name in names.items()},
        }
    write_json_atomic(root / "materialization_manifest.json", manifest)
    print(root / "materialization_manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
