"""Measure crossing overlap at every locus: residual, shared length, and strand."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import yaml

from capsprom.data.exact_mapping import read_fasta
from capsprom.data.genomic_overlap_audit import closest_pairs, crossing_depth_counts, enumerate_loci
from capsprom.data.homology_grouping import GroupingRecord, connected_groups
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic


def _measure(entry: dict, build_root: Path, records_sha256: str, thresholds: list[int], limit: float) -> tuple:
    path = build_root / entry["dataset_id"] / "records.csv"
    if sha256_file(path) != records_sha256:
        raise ValueError(f"records hash mismatch: {path}")
    if sha256_file(Path(entry["genome_fasta"])) != entry["genome_fasta_sha256"]:
        raise ValueError("genome hash mismatch")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    records = [GroupingRecord(r["record_id"], r["sequence"], int(r["label"]), r["record_id"]) for r in rows]
    loci = enumerate_loci(records, read_fasta(Path(entry["genome_fasta"])))
    pairs = closest_pairs(loci, len(records[0].sequence))
    labels = {record.record_id: record.label for record in records}
    counts = crossing_depth_counts(pairs, labels, {r["record_id"]: r["partition"] for r in rows})

    first_of_group: dict[str, str] = {}
    build_edges = [(first_of_group.setdefault(r["group"], r["record_id"]), r["record_id"]) for r in rows]
    build_edges = [edge for edge in build_edges if edge[0] != edge[1]]
    components = []
    for threshold in thresholds:
        extra = [pair for pair, overlap in pairs.items() if overlap.shared >= threshold]
        grouped = connected_groups(records, {"build": build_edges, "overlap": extra}).groups()
        sizes = sorted(len(members) for members in grouped.values())
        components.append(
            {
                "min_shared_nt": threshold,
                "groups": len(sizes),
                "largest_group": sizes[-1],
                "largest_fraction": f"{sizes[-1] / len(records):.4f}",
                "oversized": sizes[-1] / len(records) > limit,
            }
        )
    meta = {
        "records": len(records),
        "multi_locus": sum(len(found) > 1 for found in loci.values()),
        "max_loci": max(len(found) for found in loci.values()),
    }
    return counts, components, meta


def _crossing(counts, scope: str, boundary: str) -> int:
    return sum(n for key, n in counts.items() if key[0] == boundary and key[2] == scope and key[3] != "gap")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/genomic_overlap_audit_v2.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    audit = config["audit"]
    base_path = Path(audit["base_config"])
    if sha256_file(base_path) != audit["base_config_sha256"]:
        raise ValueError("base config hash mismatch")
    base = yaml.safe_load(base_path.read_text(encoding="utf-8"))
    thresholds, limit = audit["component_thresholds_shared_nt"], audit["max_component_fraction"]
    depth_rows, component_rows, summary = [], [], []

    def collect(name: str, result: tuple) -> None:
        counts, components, meta = result
        for key, n in sorted(counts.items()):
            boundary, pair, scope, shared, strand = key
            depth_rows.append(
                {
                    "dataset": name, "boundary": boundary, "pair": pair, "scope": scope,
                    "shared_nt": shared, "strand": strand, "pairs": n,
                }
            )
        component_rows.extend({"dataset": name, **row} for row in components)
        summary.append({"dataset": name, **meta})
        print(json.dumps(summary[-1]), flush=True)

    controls = {}
    for control in config["controls"]:
        result = _measure(
            base["method_control"], Path(control["build_root"]), control["records_sha256"], thresholds, limit
        )
        measured = {
            scope: {boundary: _crossing(result[0], scope, boundary) for boundary in ("train_test", "inner_fold")}
            for scope in ("unique", "multi_locus")
        }
        controls[control["name"]] = measured
        print(json.dumps({control["name"]: measured}), flush=True)
        if measured["unique"] != control["expected_unique"]:
            raise RuntimeError(f"{control['name']}: unique counts differ from the expected values")
        if control["name"] == "f143_build_v2":
            collect("cnnprom-prokaryotic-Ecoli.grouped-v2", result)

    root = Path(base["audit"]["build_root"])
    for entry in base["datasets"]:
        collect(entry["dataset_id"], _measure(entry, root, entry["records_sha256"], thresholds, limit))

    output = Path(audit["output_dir"])
    output.mkdir(parents=True, exist_ok=True)
    for name, rows in (("crossing_depth.csv", depth_rows), ("components.csv", component_rows)):
        with (output / name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    write_json_atomic(
        output / "manifest.json",
        {
            "config_sha256": sha256_file(args.config),
            "crossing_depth_sha256": sha256_file(output / "crossing_depth.csv"),
            "components_sha256": sha256_file(output / "components.csv"),
            "controls": controls,
            "datasets": summary,
        },
    )


if __name__ == "__main__":
    main()
