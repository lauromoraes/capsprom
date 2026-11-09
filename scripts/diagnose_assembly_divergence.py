"""Test whether assembly changes explain records without an exact current locus (configs/assembly_divergence_diagnosis_v1.yaml).

Per old assembly: exact both-strand search of every strict-DNA record of the
mapped collections, then a chain lift of single old loci to the current
assembly and a comparison with the B3 alignments. Diagnostic only: no mapping
status, record, label, or partition changes. The summary is rewritten
atomically after each assembly so an interrupted run resumes.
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

from capsprom.data.alignment_fallback import Alignment
from capsprom.data.assembly_divergence import explain, presence
from capsprom.data.chain_lift import read_chains, lift
from capsprom.data.coordinate_mapping import _code_state, _sha256, write_csv_gz
from capsprom.data.genome_scan import scan_genome
from capsprom.data.twobit import TwoBitGenome
from capsprom.state import write_json_atomic

COLUMNS = ("record_id", "collection_id", "source_class", "label", "v5_status", "current_loci", "old_loci", "presence",
           "category", "lift_contig", "lift_start", "lift_end", "lift_strand", "lift_mapped_fraction", "b3_edit_distance_at_lift")
OLD_LOCUS_COLUMNS = ("record_id", "contig", "start", "end", "strand")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/assembly_divergence_diagnosis_v1.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["diagnosis_enabled"]:
        raise SystemExit("diagnosis_enabled is false in the config")
    settings = config["diagnosis"]
    pins = settings["pins"]
    for path_key, sha_key in (("mapping_config", "mapping_config_sha256"), ("b3_config", "b3_config_sha256")):
        if _sha256(Path(settings[path_key])) != pins[sha_key]:
            raise SystemExit(f"{path_key} hash mismatch")
    mapping = yaml.safe_load(Path(settings["mapping_config"]).read_text(encoding="utf-8"))
    b3 = yaml.safe_load(Path(settings["b3_config"]).read_text(encoding="utf-8"))
    mapping_dir, b3_dir = Path(mapping["mapping"]["output_dir"]), Path(b3["alignment"]["output_dir"])
    if _sha256(mapping_dir / "mapping_manifest.json") != pins["mapping_manifest_sha256"]:
        raise SystemExit("mapping manifest hash mismatch")
    if _sha256(b3_dir / "b3_manifest.json") != pins["b3_manifest_sha256"]:
        raise SystemExit("B3 manifest hash mismatch")
    shards = json.loads((mapping_dir / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"]
    b3_shards = json.loads((b3_dir / "b3_manifest.json").read_text(encoding="utf-8"))["shards"]
    out = Path(settings["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "summary.json"
    config_sha = _sha256(args.config)
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {
        "config_sha256": config_sha, "assemblies": {}, "runs": []}
    if summary["config_sha256"] != config_sha:
        raise SystemExit("summary belongs to another config")
    summary["runs"].append({"started_utc": _now(), "code": {**_code_state(Path.cwd()), **{
        name: _sha256(Path(f"src/capsprom/data/{name}.py")) for name in ("chain_lift", "assembly_divergence", "genome_scan")}}})
    write_json_atomic(summary_path, summary)
    for entry in settings["assemblies"]:
        old = entry["old_assembly"]
        if old in summary["assemblies"]:
            continue
        acquired = Path(entry["acquisition_root"])
        reference, chain_path = acquired / entry["old_reference"], acquired / entry["chain"]
        for path, key in ((reference, "old_reference_sha256"), (chain_path, "chain_sha256")):
            if _sha256(path) != entry[key]:
                raise SystemExit(f"{path}: hash mismatch")
        b3_stem = entry["b3_shard"]
        b3_loci_path = b3_dir / f"loci_{b3_stem}.csv.gz"
        if _sha256(b3_loci_path) != b3_shards[b3_stem]["loci_sha256"]:
            raise SystemExit("B3 loci hash mismatch")
        b3_hits = collections.defaultdict(list)
        for row in _gz(b3_loci_path):
            b3_hits[row["record_id"]].append(Alignment(row["record_id"], row["contig"], int(row["start"]), int(row["end"]),
                                                       row["strand"], int(row["edit_distance"]), row["match_class"]))
        records, current_loci = [], collections.defaultdict(list)
        for collection_id in entry["collections"]:
            path = mapping_dir / "records" / f"{collection_id}.csv.gz"
            if _sha256(path) != shards[collection_id]["records_sha256"]:
                raise SystemExit(f"{collection_id}: mapping records hash mismatch")
            mapped = {r["record_id"]: r for r in _gz(path) if r["status"] != "not_evaluated"}
            loci_path = mapping_dir / "loci" / f"{collection_id}.csv.gz"
            if _sha256(loci_path) != shards[collection_id]["loci_sha256"]:
                raise SystemExit(f"{collection_id}: mapping loci hash mismatch")
            for row in _gz(loci_path):
                current_loci[row["record_id"]].append((row["contig_accession"], int(row["start"]), row["strand"]))
            canonical = Path(mapping["mapping"]["canonical_root"]) / f"{collection_id}.csv.gz"
            records += [{**r, "v5": mapped[r["record_id"]]} for r in _gz(canonical) if r["record_id"] in mapped]
        records.sort(key=lambda r: r["record_id"])
        started = _now()
        with TwoBitGenome(reference) as genome:
            scanner, _ = scan_genome(genome, {r["sequence"].upper() for r in records}, settings["k"])
        chains = read_chains(chain_path)
        rows, old_loci_rows = [], []
        counts, categories, edits = collections.Counter(), collections.Counter(), collections.Counter()
        lift_control = collections.Counter()
        for r in records:
            loci = scanner.loci(r["sequence"].upper())
            current, status = int(r["v5"]["n_candidates"]), r["v5"]["status"]
            row = {"record_id": r["record_id"], "collection_id": r["collection_id"], "source_class": r["source_class"],
                   "label": r["label"], "v5_status": status, "current_loci": current, "old_loci": len(loci),
                   "presence": presence(current, len(loci)), "category": "", "lift_contig": "", "lift_start": "",
                   "lift_end": "", "lift_strand": "", "lift_mapped_fraction": "", "b3_edit_distance_at_lift": ""}
            old_loci_rows += [{"record_id": r["record_id"], "contig": x.contig, "start": x.start, "end": x.end, "strand": x.strand} for x in loci]
            key = f"{r['collection_id']}|{r['source_class']}"
            counts[f"{key}|{row['presence']}"] += 1
            if current == 1 and len(loci) == 1:
                control = lift(chains, loci[0].contig, loci[0].start, loci[0].end, loci[0].strand)
                agrees = control is not None and control.mapped_fraction == 1 and (
                    control.contig, control.start, control.strand) == current_loci[r["record_id"]][0]
                lift_control[f"{key}|{'agrees' if agrees else 'differs'}"] += 1
            if status == "unmapped":
                lifted = lift(chains, loci[0].contig, loci[0].start, loci[0].end, loci[0].strand) if len(loci) == 1 else None
                category, edit = explain(len(loci), lifted, b3_hits.get(r["record_id"], []), settings["placement_tolerance_nt"])
                row.update(category=category, b3_edit_distance_at_lift=edit)
                if lifted is not None:
                    row.update(lift_contig=lifted.contig, lift_start=lifted.start, lift_end=lifted.end,
                               lift_strand=lifted.strand, lift_mapped_fraction=round(lifted.mapped_fraction, 4))
                categories[f"{key}|{category}"] += 1
                if edit != "":
                    edits[f"{key}|{edit}"] += 1
            rows.append(row)
        table, old_table = out / f"records_{old}.csv.gz", out / f"old_loci_{old}.csv.gz"
        write_csv_gz(COLUMNS, rows, table)
        write_csv_gz(OLD_LOCUS_COLUMNS, old_loci_rows, old_table)
        summary["assemblies"][old] = {
            "collections": entry["collections"], "records": len(rows), "presence": dict(sorted(counts.items())),
            "unmapped_categories": dict(sorted(categories.items())), "b3_edit_at_lift": dict(sorted(edits.items())),
            "lift_control_single_locus_both": dict(sorted(lift_control.items())),
            "table": str(table), "table_sha256": _sha256(table), "old_loci_sha256": _sha256(old_table),
            "started_utc": started, "finished_utc": _now()}
        write_json_atomic(summary_path, summary)
        print(json.dumps({old: len(rows)}), flush=True)
    summary["runs"][-1]["finished_utc"] = _now()
    write_json_atomic(summary_path, summary)


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
