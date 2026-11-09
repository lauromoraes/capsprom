"""Compare CNNProm mammalian negatives with the GenBank entries their headers cite (configs/genbank_source_test_v1.yaml).

Builds one Bowtie 2 index over every fetched entry, aligns each negative whose
source entry was acquired end to end, and classes the record by its best
alignment to a cited entry (exact, divergent, or not found there), crossed with
its mapping-v5 status. Diagnostic only: no record, label, status, or partition
changes. Reads no model output.
"""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import yaml

from capsprom.data.alignment_fallback import parse_sam_line
from capsprom.data.coordinate_mapping import _code_state, _sha256, write_csv_gz
from capsprom.data.genbank_sources import best_cited, parse_human_header, parse_mouse_accessions
from capsprom.state import write_json_atomic

COLUMNS = ("record_id", "collection_id", "v5_status", "cited", "category", "best_edit_distance_cited", "closer_elsewhere")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/genbank_source_test_v1.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["test_enabled"]:
        raise SystemExit("test_enabled is false in the config")
    settings, tool = config["test"], config["tool"]
    for key in ("mapping_config", "acquisition_config", "resolution"):
        if _sha256(Path(settings[key])) != settings["pins"][f"{key}_sha256"]:
            raise SystemExit(f"{key} hash mismatch")
    mapping = yaml.safe_load(Path(settings["mapping_config"]).read_text(encoding="utf-8"))
    mapping_dir = Path(mapping["mapping"]["output_dir"])
    if _sha256(mapping_dir / "mapping_manifest.json") != settings["pins"]["mapping_manifest_sha256"]:
        raise SystemExit("mapping manifest hash mismatch")
    shards = json.loads((mapping_dir / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"]
    acquisition = yaml.safe_load(Path(settings["acquisition_config"]).read_text(encoding="utf-8"))["acquisition"]
    acquired = Path(acquisition["root"])
    acquisition_manifest = json.loads((acquired / "acquisition_manifest.json").read_text(encoding="utf-8"))
    tool_dir = Path(tool["directory"]).expanduser()
    for binary, expected in tool["binary_sha256"].items():
        if _sha256(tool_dir / binary) != expected:
            raise SystemExit(f"{binary}: binary hash mismatch")
    out = Path(settings["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    started = _now()
    fasta, fetched_versions = out / "entries.fa", {}
    with fasta.open("w", encoding="ascii") as handle:
        for key, record in sorted(acquisition_manifest["files"].items()):
            path = acquired / key
            if _sha256(path) != record["sha256"]:
                raise SystemExit(f"{key}: acquired file hash mismatch")
            name = None
            for line in path.read_text(encoding="ascii").splitlines():
                if line.startswith(">"):
                    name = line[1:].split()[0]
                    fetched_versions[name.split(".")[0]] = name
                    handle.write(f">{name}\n")
                elif line.strip():
                    handle.write(line.strip().upper() + "\n")
    prefix = out / "index" / "entries"
    prefix.parent.mkdir(exist_ok=True)
    subprocess.run([str(tool_dir / "bowtie2-build"), *tool["build_arguments"], str(fasta), str(prefix)],
                   check=True, capture_output=True)
    resolution = json.loads(Path(settings["resolution"]).read_text(encoding="utf-8"))
    human_accession = {name: entry["accession_version"].split(".")[0]
                       for name, entry in resolution["human"].items() if "accession_version" in entry}
    records = []
    for collection_id in settings["collections"]:
        path = mapping_dir / "records" / f"{collection_id}.csv.gz"
        if _sha256(path) != shards[collection_id]["records_sha256"]:
            raise SystemExit(f"{collection_id}: mapping records hash mismatch")
        status = {r["record_id"]: r["status"] for r in _gz(path)}
        canonical = Path(mapping["mapping"]["canonical_root"]) / f"{collection_id}.csv.gz"
        for row in _gz(canonical):
            if row["source_class"] == "positive" or status.get(row["record_id"], "not_evaluated") == "not_evaluated":
                continue
            if collection_id.startswith("cnnprom-human"):
                parsed = parse_human_header(row["original_header"])
                cited = (human_accession[parsed["locus"]],) if parsed and parsed["locus"] in human_accession else ()
            else:
                cited = parse_mouse_accessions(row["original_header"])
            cited = tuple(a for a in cited if a in fetched_versions)
            records.append({**row, "v5_status": status[row["record_id"]], "cited": cited})
    reads, sam = out / "reads.fa", out / "alignments.sam"
    reads.write_text("".join(f">{r['record_id']}\n{r['sequence'].upper()}\n" for r in records if r["cited"]), encoding="ascii")
    subprocess.run([str(tool_dir / "bowtie2"), *tool["align_arguments"], "-x", str(prefix), "-f", str(reads), "-S", str(sam)],
                   check=True, capture_output=True)
    lengths = {r["record_id"]: len(r["sequence"]) for r in records}
    found = collections.defaultdict(list)
    with sam.open(encoding="ascii") as handle:
        for line in handle:
            alignment = parse_sam_line(line, lengths)
            if alignment is not None:
                found[alignment.read].append(alignment)
    rows, counts, edits = [], collections.Counter(), collections.Counter()
    for r in sorted(records, key=lambda item: item["record_id"]):
        if r["cited"]:
            category, best, elsewhere = best_cited(found.get(r["record_id"], []), set(r["cited"]))
        else:
            category, best, elsewhere = "source_not_acquired", "", False
        rows.append({"record_id": r["record_id"], "collection_id": r["collection_id"], "v5_status": r["v5_status"],
                     "cited": " ".join(r["cited"]), "category": category, "best_edit_distance_cited": best,
                     "closer_elsewhere": elsewhere})
        group = "v5_unmapped" if r["v5_status"] == "unmapped" else "v5_located"
        counts[f"{r['collection_id']}|{group}|{category}"] += 1
        if category == "divergent_from_cited_entry":
            edits[f"{r['collection_id']}|{group}|{best if best < 6 else '6+'}"] += 1
        if elsewhere:
            counts[f"{r['collection_id']}|{group}|closer_elsewhere"] += 1
    table = out / "records.csv.gz"
    write_csv_gz(COLUMNS, rows, table)
    write_json_atomic(out / "summary.json", {
        "config_sha256": _sha256(args.config), "started_utc": started, "finished_utc": _now(),
        "code": {**_code_state(Path.cwd()), "genbank_sources_sha256": _sha256(Path("src/capsprom/data/genbank_sources.py")),
                 "alignment_fallback_sha256": _sha256(Path("src/capsprom/data/alignment_fallback.py"))},
        "entries_fetched": len(fetched_versions), "entries_fasta_sha256": _sha256(fasta), "sam_sha256": _sha256(sam),
        "records": len(rows), "categories": dict(sorted(counts.items())), "divergent_edit_distance": dict(sorted(edits.items())),
        "table_sha256": _sha256(table)})


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
