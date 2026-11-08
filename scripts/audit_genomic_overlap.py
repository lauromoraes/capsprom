"""Count genomic-overlap edges across the partitions of grouped build v1 (R-083)."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import yaml

from capsprom.data.exact_mapping import read_fasta
from capsprom.data.genomic_overlap_audit import BOUNDARIES, PAIRS, crossing_overlap_counts, place_on_assembly
from capsprom.data.homology_grouping import GroupingRecord
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic

COUNT_COLUMNS = ["records", "placed", "multi_locus", "unplaced", "overlap_edges"] + [
    f"{boundary}_{kind}" for boundary in BOUNDARIES for kind in ("total", *PAIRS)
]
COLUMNS = ["dataset_id", "status", "assembly", "assembly_evidence", "placement_rate", *COUNT_COLUMNS, "reason"]


def _audit(entry: dict, root: Path) -> dict:
    path = root / entry["dataset_id"] / "records.csv"
    if sha256_file(path) != entry["records_sha256"]:
        raise ValueError(f"records hash mismatch: {path}")
    genome = Path(entry["genome_fasta"])
    if sha256_file(genome) != entry["genome_fasta_sha256"]:
        raise ValueError(f"genome hash mismatch: {genome}")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    records = [GroupingRecord(r["record_id"], r["sequence"], int(r["label"]), r["record_id"]) for r in rows]
    placed, counts = place_on_assembly(records, read_fasta(genome))
    assignment = {row["record_id"]: row["partition"] for row in rows}
    counts |= crossing_overlap_counts(placed, assignment)
    return {
        "dataset_id": entry["dataset_id"],
        "status": "audited",
        "assembly": entry["assembly"],
        "assembly_evidence": entry["assembly_evidence"],
        "placement_rate": f"{counts['placed'] / counts['records']:.4f}",
        **counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/genomic_overlap_audit_v1.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    root = Path(config["audit"]["build_root"])

    control = config["method_control"]
    measured = _audit(control, root)
    mismatched = {key: measured[key] for key, value in control["expected"].items() if measured[key] != value}
    if mismatched:
        raise RuntimeError(f"method control differs from {control['finding']}: {mismatched}")
    print(json.dumps({"method_control": measured}), flush=True)

    rows = []
    for entry in config["datasets"]:
        rows.append(_audit(entry, root))
        print(json.dumps(rows[-1]), flush=True)
    rows += [{"status": "not_audited", **entry} for entry in config["not_audited"]]

    output = Path(config["audit"]["output_dir"])
    output.mkdir(parents=True, exist_ok=True)
    with (output / "counts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    write_json_atomic(
        output / "manifest.json",
        {
            "config_sha256": sha256_file(args.config),
            "counts_sha256": sha256_file(output / "counts.csv"),
            "method_control": measured,
        },
    )


if __name__ == "__main__":
    main()
