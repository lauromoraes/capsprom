"""Record criteria E7 and E9 for prokaryotic datasets (configs/prokaryotic_eligibility_audit_v*.yaml).

Reads canonical tables, mapping record and locus tables, genome FASTA headers,
TSS pair ledgers, and a declared record-exclusion list. Reads no partition,
build output, or model output. The datasets come from a pinned build config or,
before a build exists, from the audit config itself (``e7.datasets``).
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime
import gzip
import json
import os
import subprocess
from pathlib import Path

import yaml

from capsprom.data.eligibility_audit import e7_check, e9_check, header_organism
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/prokaryotic_eligibility_audit_v1.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["audit_enabled"]:
        raise SystemExit("audit_enabled is false in the audit config")
    started = _now()
    e7 = config["e7"]
    if "datasets" in e7:
        build = {"datasets": e7["datasets"]}
    else:
        _pin(e7["build_config"], e7["build_config_sha256"])
        build = yaml.safe_load(Path(e7["build_config"]).read_text(encoding="utf-8"))
    sources = {"default": e7["mapping_sources"]["default"]}
    override = {}
    for entry in e7["mapping_sources"].get("override", []):
        for collection in entry["collections"]:
            override[collection] = entry
    for entry in [sources["default"], *e7["mapping_sources"].get("override", [])]:
        _pin(entry["config"], entry["sha256"])
        _pin(Path(entry["output_dir"]) / "mapping_manifest.json", entry["manifest_sha256"])
    spellings = {item["designation"]: item["standard"] for item in e7["spelling_variants"]}
    synonyms = {item["designation_genus"]: item["assembly_genus"] for item in e7["synonyms"]}
    species_synonyms = {item["designation"].lower(): item["assembly"].lower() for item in e7.get("species_synonyms", [])}
    exclusions: dict[str, dict[str, dict[str, str]]] = collections.defaultdict(dict)
    if "exclusions" in e7:
        _pin(e7["exclusions"]["path"], e7["exclusions"]["sha256"])
        for row in _plain_rows(Path(e7["exclusions"]["path"])):
            exclusions[row["collection_id"]][row["record_id"]] = row

    e7_rows, strict_of, mapping_of = [], {}, {}
    for dataset in build["datasets"]:
        collection = dataset["collection_id"]
        _pin(dataset["canonical_table"]["path"], dataset["canonical_table"]["sha256"])
        canonical = _rows(Path(dataset["canonical_table"]["path"]))
        strict_of[collection] = {row["record_id"]: row["strict_dna"] == "true" for row in canonical}
        designation = canonical[0]["organism"]
        mapping = override.get(collection, sources["default"])
        mapping_of[collection] = mapping
        records_path = Path(mapping["output_dir"]) / "records" / f"{collection}.csv.gz"
        shard = json.loads((Path(mapping["output_dir"]) / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"][collection]
        _pin(records_path, shard["records_sha256"])
        counts, excluded = collections.Counter(), collections.Counter()
        declared = exclusions.get(collection, {})
        for row in _rows(records_path):
            if not strict_of[collection][row["record_id"]]:
                continue
            listed = declared.get(row["record_id"])
            if listed is None:
                counts[(row["status"], row["status_reason"])] += 1
            elif listed["mapping_status"] == row["status"]:
                excluded[listed["reason"]] += 1
            else:
                counts[("exclusion_status_mismatch", row["status"])] += 1
        missing = len(set(declared) - set(strict_of[collection]))
        if missing:
            counts[("exclusion_record_not_found", "")] += missing
        genome = Path(dataset["assembly"]["genome_fasta"])
        _pin(genome, dataset["assembly"]["genome_fasta_sha256"])
        with gzip.open(genome, "rt") as handle:
            organism = header_organism(handle.readline())
        result = e7_check(designation, organism, counts, spellings, synonyms, species_synonyms,
                          dict(excluded) if "exclusions" in e7 else None)
        e7_rows.append({
            "dataset_id": dataset["dataset_id"],
            "collection_id": collection,
            "mapping": Path(mapping["config"]).stem,
            "assembly": dataset["assembly"]["assembly"],
            **{key: (json.dumps(value) if isinstance(value, (dict, list)) else value) for key, value in result.items()},
        })

    e9 = config["e9"]
    crop = e9["crop_under_test"]
    e9_results = {}
    for reference in e9["references"]:
        collection = reference["collection_id"]
        _pin(reference["pair_ledger"], reference["pair_ledger_sha256"])
        windows = {
            (row["contig"], int(row["tss_zero_based"]), row["strand"]): row["positive_sequence"]
            for row in _plain_rows(Path(reference["pair_ledger"]))
        }
        mapping = mapping_of[collection]
        shard = json.loads((Path(mapping["output_dir"]) / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"][collection]
        loci_path = Path(mapping["output_dir"]) / "loci" / f"{collection}.csv.gz"
        _pin(loci_path, shard["loci_sha256"])
        loci = collections.defaultdict(list)
        for row in _rows(loci_path):
            if row["match_class"] in ("exact", "iupac_compatible"):
                loci[row["record_id"]].append((row["contig_accession"], int(row["start"]), int(row["end"]), row["strand"]))
        dataset = next(d for d in build["datasets"] if d["collection_id"] == collection)
        positives = [
            (row["record_id"], row["sequence"], loci.get(row["record_id"], []))
            for row in _rows(Path(dataset["canonical_table"]["path"]))
            if row["source_class"] == crop["source_class"]
            and int(row["length"]) == crop["record_length"]
            and strict_of[collection][row["record_id"]]
        ]
        e9_results[collection] = {
            **e9_check(positives, windows, crop["tss_index"], tuple(crop["window"])),
            "tss_source": reference["tss_source"],
            "ledger_tss_windows": len(windows),
        }
    for collection in e9["not_verifiable"]["collections"]:
        e9_results[collection] = {"verified": False, "status": "not_verifiable", "reason": e9["not_verifiable"]["reason"]}
    for collection in e9["native_windows"]["collections"]:
        e9_results[collection] = {"verified": True, "status": "native_window", "evidence": e9["native_windows"]["evidence"]}

    out = Path(config["audit"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    _write_csv(out / "e7.csv", e7_rows)
    write_json_atomic(out / "e9.json", e9_results)
    write_json_atomic(out / "audit_manifest.json", {
        "config": str(args.config),
        "config_sha256": sha256_file(args.config),
        "started_utc": started,
        "finished_utc": _now(),
        "code_commit": _git("rev-parse", "HEAD"),
        "code_clean": _git("status", "--porcelain") == "",
        "outputs": {name: sha256_file(out / name) for name in ("e7.csv", "e9.json")},
        "e7_passed": sum(row["passed"] for row in e7_rows),
        "e7_datasets": len(e7_rows),
    })
    print(json.dumps({"e7": {row["dataset_id"]: row["passed"] for row in e7_rows},
                      "e9": {k: v.get("counts", v.get("status")) for k, v in e9_results.items()}}, indent=1))


def _pin(path, expected: str) -> None:
    if sha256_file(Path(path)) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _rows(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _plain_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, rows: list[dict]) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temporary, path)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
