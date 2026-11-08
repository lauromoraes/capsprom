"""Exact both-strand mapping of canonical records onto large twoBit assemblies (protocol Stage B2).

Writes the record and locus tables of ``specs/reference_coordinate_mapping_protocol.md``
with the columns of ``capsprom.data.coordinate_mapping``. Collections that share a
reference are scanned together; each collection is one shard, and the manifest is
rewritten atomically after each shard, so an interrupted run resumes.
"""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

from capsprom.data.coordinate_mapping import LOCUS_COLUMNS, RECORD_COLUMNS, _code_state, _sha256, write_csv_gz
from capsprom.data.genome_scan import scan_genome, status_for
from capsprom.data.twobit import TwoBitGenome
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["mapping_enabled"]:
        raise SystemExit("mapping_enabled is false in the mapping config")
    settings = config["mapping"]
    config_sha256 = _sha256(args.config)
    output_dir = root / settings["output_dir"]
    manifest_path = output_dir / "mapping_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {
        "mapping": settings["name"], "config_sha256": config_sha256, "shards": {}, "runs": []}
    if manifest["config_sha256"] != config_sha256:
        raise SystemExit("mapping manifest belongs to a different config; create a new version")
    canonical_manifest = json.loads((root / settings["canonical_manifest"]).read_text(encoding="utf-8"))
    mapping_version = f"{settings['name']}@{config_sha256[:16]}"
    run = {"started_utc": _now(), "code": {**_code_state(root), "genome_scan_sha256": _sha256(root / "src/capsprom/data/genome_scan.py")},
           "built": [], "skipped": [], "status": "failed"}
    try:
        groups: dict[str, list[dict]] = {}
        for entry in config["collections"]:
            groups.setdefault(entry["reference_file"], []).append(entry)
        for reference_key, entries in groups.items():
            reference = _reference(root, entries[0])
            reference_sha256 = _sha256(reference)
            pending = []
            for entry in entries:
                canonical = root / settings["canonical_root"] / f"{entry['collection_id']}.csv.gz"
                canonical_sha256 = _sha256(canonical)
                if canonical_sha256 != canonical_manifest["collections"][entry["collection_id"]]["output_sha256"]:
                    raise ValueError(f"{entry['collection_id']}: canonical table differs from its manifest")
                inputs = {"canonical_sha256": canonical_sha256, "reference_sha256": reference_sha256, "config_sha256": config_sha256}
                if _complete(manifest, output_dir, entry["collection_id"], inputs):
                    run["skipped"].append(entry["collection_id"])
                else:
                    pending.append((entry, canonical, inputs))
            if not pending:
                continue
            rows = {}
            for entry, canonical, _ in pending:
                with gzip.open(canonical, "rt", encoding="utf-8", newline="") as handle:
                    rows[entry["collection_id"]] = list(csv.DictReader(handle))
            queries = {r["sequence"].upper() for table in rows.values() for r in table if set(r["sequence"].upper()) <= set("ACGT")}
            started = _now()
            with TwoBitGenome(reference) as genome:
                scanner, candidates = scan_genome(genome, queries, settings["k"])
            for entry, _, inputs in pending:
                records, loci = _tables(rows[entry["collection_id"]], scanner, entry, mapping_version, reference_sha256)
                collection_id = entry["collection_id"]
                record_path = output_dir / "records" / f"{collection_id}.csv.gz"
                locus_path = output_dir / "loci" / f"{collection_id}.csv.gz"
                write_csv_gz(RECORD_COLUMNS, records, record_path)
                write_csv_gz(LOCUS_COLUMNS, loci, locus_path)
                counts: dict[str, int] = {}
                for record in records:
                    counts[record["status"]] = counts.get(record["status"], 0) + 1
                manifest["shards"][collection_id] = {
                    "inputs": inputs, "reference_file": reference_key, "assembly": entry["assembly"],
                    "records_sha256": _sha256(record_path), "loci_sha256": _sha256(locus_path),
                    "records": len(records), "loci": len(loci), "status_counts": dict(sorted(counts.items())),
                    "loci_by_contig": dict(sorted(collections.Counter(row["contig_accession"] for row in loci).items())),
                    "scan": {"started_utc": started, "finished_utc": _now(), "candidate_windows": sum(candidates.values()), "queries": len(queries)},
                }
                run["built"].append(collection_id)
                write_json_atomic(manifest_path, manifest)
        run["status"] = "completed"
    finally:
        run["finished_utc"] = _now()
        manifest["runs"].append(run)
        write_json_atomic(manifest_path, manifest)
    print(json.dumps({"built": run["built"], "skipped": run["skipped"]}))


def _reference(root: Path, entry: dict) -> Path:
    acquisition_root = root / "data/acquired" / entry["acquisition"]
    acquisition = json.loads((acquisition_root / "acquisition_manifest.json").read_text(encoding="utf-8"))
    path = acquisition_root / entry["reference_file"]
    if _sha256(path) != acquisition["files"][entry["reference_file"]]["sha256"]:
        raise ValueError(f"{entry['reference_file']}: reference changed since acquisition")
    return path


def _complete(manifest: dict, output_dir: Path, collection_id: str, inputs: dict) -> bool:
    shard = manifest["shards"].get(collection_id)
    record_path = output_dir / "records" / f"{collection_id}.csv.gz"
    locus_path = output_dir / "loci" / f"{collection_id}.csv.gz"
    return bool(shard and shard["inputs"] == inputs and record_path.exists() and locus_path.exists()
                and _sha256(record_path) == shard["records_sha256"] and _sha256(locus_path) == shard["loci_sha256"])


def _tables(rows, scanner, entry, mapping_version, reference_sha256):
    records, loci_rows = [], []
    for row in sorted(rows, key=lambda item: item["record_id"]):
        sequence = row["sequence"].upper()
        conflict = row["cross_label_collision"] == "true"
        if not set(sequence) <= set("ACGT"):
            loci, (status, reasons) = (), ("not_evaluated", ["ambiguous_bases", *(["label_conflict"] if conflict else [])])
        else:
            loci = scanner.loci(sequence)
            status, reasons = status_for(len(loci), entry["assembly_evidence"], conflict)
        records.append({
            "mapping_version": mapping_version, "record_id": row["record_id"], "collection_id": row["collection_id"],
            "sequence_sha1": row["sequence_sha1"], "length": row["length"], "source_class": row["source_class"],
            "label": row["label"], "organism_declared": row["organism"], "assembly_accession": entry["assembly"],
            "assembly_evidence": entry["assembly_evidence"], "declared_assembly": entry.get("declared_assembly", ""),
            "declared_coordinate_text": row["original_header"], "declared_check": "unparsed",
            "method_id": "exact_search_twobit_acgt", "n_candidates": len(loci), "n_candidates_truncated": "false",
            "status": status, "status_reason": ";".join(reasons),
        })
        for rank, locus in enumerate(loci, start=1):
            loci_rows.append({
                "record_id": row["record_id"], "locus_rank": rank, "assembly_accession": entry["assembly"],
                "contig_accession": locus.contig, "start": locus.start, "end": locus.end, "strand": locus.strand,
                "match_class": "exact", "edit_distance": 0, "ambiguous_bases_reference": 0,
                "coordinate_source": "exact_search", "reference_file_sha256": reference_sha256,
            })
    return records, loci_rows


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
