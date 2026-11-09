"""Stage B3 alignment of mapping-v5 records without an exact locus (configs/reference_alignment_b3_v1.yaml).

One shard per reference assembly, in three resumable phases: write the
reference FASTA from the twoBit file and build the Bowtie 2 index, align the
unmapped records end to end, and classify the alignments. The manifest is
rewritten atomically after every phase. No record, label, or partition changes.
"""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import yaml

from capsprom.data.alignment_fallback import parse_sam_line, record_result
from capsprom.data.coordinate_mapping import _code_state, _sha256, write_csv_gz
from capsprom.data.genome_scan import contig_codes
from capsprom.data.twobit import TwoBitGenome
from capsprom.state import write_json_atomic

RECORD_COLUMNS = ("record_id", "collection_id", "source_class", "label", "status", "status_reason", "n_alignments",
                  "n_candidates", "n_candidates_truncated", "n_divergent", "n_iupac_compatible", "n_above_threshold",
                  "min_edit_distance")
LOCUS_COLUMNS = ("record_id", "contig", "start", "end", "strand", "edit_distance", "match_class")
_BASES = np.frombuffer(b"ACGTN", dtype=np.uint8)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/reference_alignment_b3_v1.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["alignment_enabled"]:
        raise SystemExit("alignment_enabled is false in the config")
    settings, tool = config["alignment"], config["tool"]
    config_sha = _sha256(args.config)
    mapping_path = Path(settings["mapping_config"])
    if _sha256(mapping_path) != settings["mapping_config_sha256"]:
        raise SystemExit("mapping config hash mismatch")
    mapping = yaml.safe_load(mapping_path.read_text(encoding="utf-8"))
    mapping_dir = Path(mapping["mapping"]["output_dir"])
    if _sha256(mapping_dir / "mapping_manifest.json") != settings["mapping_manifest_sha256"]:
        raise SystemExit("mapping manifest hash mismatch")
    arguments = tool["align_arguments"]
    if arguments[arguments.index("-k") + 1] != str(tool["report_cap"]):
        raise SystemExit("align_arguments -k differs from report_cap")
    tool_dir = Path(tool["directory"]).expanduser()
    for binary, expected in tool["binary_sha256"].items():
        if _sha256(tool_dir / binary) != expected:
            raise SystemExit(f"{binary}: binary hash mismatch")
    shards = json.loads((mapping_dir / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"]
    out, index_root = Path(settings["output_dir"]), Path(settings["index_dir"])
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "b3_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {
        "alignment": settings["name"], "config_sha256": config_sha, "shards": {}, "runs": []}
    if manifest["config_sha256"] != config_sha:
        raise SystemExit("manifest belongs to another config; create a new version")
    manifest["runs"].append({"started_utc": _now(), "code": {**_code_state(Path.cwd()),
                             "alignment_fallback_sha256": _sha256(Path("src/capsprom/data/alignment_fallback.py"))}})
    write_json_atomic(manifest_path, manifest)
    groups = collections.defaultdict(list)
    for entry in mapping["collections"]:
        groups[(entry["acquisition"], entry["reference_file"], entry["assembly_evidence"])].append(entry["collection_id"])
    for (acquisition, reference_file, evidence), collection_ids in groups.items():
        stem = Path(reference_file).stem
        shard = manifest["shards"].setdefault(stem, {"reference_file": reference_file, "collections": collection_ids})
        if "finished_utc" in shard:
            continue
        reference = Path("data/acquired") / acquisition / reference_file
        prefix = index_root / stem / stem
        if "index" not in shard:
            shard["index"] = build_index(reference, prefix, tool_dir, tool)
            write_json_atomic(manifest_path, manifest)
        for name, digest in shard["index"]["files"].items():
            if _sha256(prefix.parent / name) != digest:
                raise SystemExit(f"{name}: index hash mismatch")
        records = []
        for collection_id in collection_ids:
            path = mapping_dir / "records" / f"{collection_id}.csv.gz"
            if _sha256(path) != shards[collection_id]["records_sha256"]:
                raise SystemExit(f"{collection_id}: mapping records hash mismatch")
            unmapped = {r["record_id"]: r for r in _gz(path) if r["status"] == "unmapped"}
            canonical = Path(mapping["mapping"]["canonical_root"]) / f"{collection_id}.csv.gz"
            records += [{**r, "label_conflict": "label_conflict" in unmapped[r["record_id"]]["status_reason"]}
                        for r in _gz(canonical) if r["record_id"] in unmapped]
        records.sort(key=lambda r: r["record_id"])
        reads, sam = out / f"reads_{stem}.fa", out / f"alignments_{stem}.sam"
        if "alignment" not in shard:
            reads.write_text("".join(f">{r['record_id']}\n{r['sequence'].upper()}\n" for r in records), encoding="ascii")
            command = [str(tool_dir / "bowtie2"), *tool["align_arguments"], "-x", str(prefix), "-f", str(reads), "-S", str(sam)]
            started = time.monotonic()
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            shard["alignment"] = {"command": command, "reads": len(records), "reads_sha256": _sha256(reads),
                                  "sam_sha256": _sha256(sam), "seconds": round(time.monotonic() - started, 1),
                                  "bowtie2_stderr": result.stderr.strip().splitlines()}
            write_json_atomic(manifest_path, manifest)
        if _sha256(sam) != shard["alignment"]["sam_sha256"]:
            raise SystemExit(f"{stem}: SAM hash mismatch")
        lengths = {r["record_id"]: len(r["sequence"]) for r in records}
        found = collections.defaultdict(list)
        with sam.open(encoding="ascii") as handle:
            for line in handle:
                alignment = parse_sam_line(line, lengths, settings["max_edit_fraction"])
                if alignment is not None:
                    found[alignment.read].append(alignment)
        rows, loci, counts = [], [], collections.Counter()
        for r in records:
            hits = sorted(found.get(r["record_id"], []), key=lambda a: (a.contig, a.start, a.strand))
            result = record_result(hits, tool["report_cap"], evidence, r["label_conflict"])
            rows.append({c: r[c] for c in ("record_id", "collection_id", "source_class", "label")} | result)
            loci += [{"record_id": r["record_id"], "contig": a.contig, "start": a.start, "end": a.end, "strand": a.strand,
                      "edit_distance": a.edit_distance, "match_class": a.match_class} for a in hits]
            counts[f"{r['collection_id']}|{r['source_class']}|{result['status']}|{result['status_reason']}"] += 1
        records_path, loci_path = out / f"records_{stem}.csv.gz", out / f"loci_{stem}.csv.gz"
        write_csv_gz(RECORD_COLUMNS, rows, records_path)
        write_csv_gz(LOCUS_COLUMNS, loci, loci_path)
        edits = collections.Counter(f"{r['collection_id']}|{r['source_class']}|{r['min_edit_distance']}" for r in rows)
        shard.update({"records": len(rows), "status_counts": dict(sorted(counts.items())),
                      "min_edit_distance_counts": dict(sorted(edits.items())),
                      "records_sha256": _sha256(records_path), "loci_sha256": _sha256(loci_path), "finished_utc": _now()})
        write_json_atomic(manifest_path, manifest)
        print(json.dumps({stem: len(rows)}), flush=True)
    manifest["runs"][-1]["finished_utc"] = _now()
    write_json_atomic(manifest_path, manifest)


def build_index(reference: Path, prefix: Path, tool_dir: Path, tool: dict) -> dict:
    """Write the upper-case reference FASTA (N kept) from twoBit and build the Bowtie 2 index."""

    prefix.parent.mkdir(parents=True, exist_ok=True)
    fasta = prefix.parent / f"{prefix.name}.fa"
    started = time.monotonic()
    with TwoBitGenome(reference) as genome, fasta.open("wb") as handle:
        for name in sorted(genome.sequence_names):
            handle.write(f">{name}\n".encode("ascii"))
            handle.write(_BASES[contig_codes(genome, name)].tobytes())
            handle.write(b"\n")
    command = [str(tool_dir / "bowtie2-build"), *tool["build_arguments"], str(fasta), str(prefix)]
    result = subprocess.run(command, capture_output=True, text=True, check=True)
    files = {path.name: _sha256(path) for path in sorted(prefix.parent.glob(f"{prefix.name}.*.bt2"))}
    if not files:
        raise SystemExit(f"{prefix}: no index files")
    return {"reference_sha256": _sha256(reference), "fasta_sha256": _sha256(fasta), "command": command,
            "seconds": round(time.monotonic() - started, 1), "files": files,
            "bowtie2_build_stderr_tail": result.stderr.strip().splitlines()[-5:], "finished_utc": _now()}


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
