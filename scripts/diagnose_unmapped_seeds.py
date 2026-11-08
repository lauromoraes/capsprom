"""Seed diagnosis of mapping-v5 records without an exact locus (configs/unmapped_seed_diagnosis_v1.yaml).

Diagnostic only: assigns no locus, changes no mapping status, record, or label.
One shard per reference assembly; the summary is rewritten atomically after
each shard so an interrupted run resumes.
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

from capsprom.data.coordinate_mapping import _code_state, _sha256, write_csv_gz
from capsprom.data.genome_scan import ExactScanner, contig_codes
from capsprom.data.seed_diagnosis import classify, seed_offsets
from capsprom.data.twobit import TwoBitGenome
from capsprom.state import write_json_atomic

COLUMNS = ("record_id", "collection_id", "source_class", "label", "category", "seeds", "repetitive_seeds",
           "seeds_with_hits", "best_cluster_seeds", "best_contig", "best_strand", "best_start")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/unmapped_seed_diagnosis_v1.yaml"))
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["diagnosis_enabled"]:
        raise SystemExit("diagnosis_enabled is false in the config")
    settings = config["diagnosis"]
    mapping = yaml.safe_load(Path(settings["mapping_config"]).read_text(encoding="utf-8"))
    if _sha256(Path(settings["mapping_config"])) != settings["mapping_config_sha256"]:
        raise SystemExit("mapping config hash mismatch")
    mapping_dir = Path(mapping["mapping"]["output_dir"])
    if _sha256(mapping_dir / "mapping_manifest.json") != settings["mapping_manifest_sha256"]:
        raise SystemExit("mapping manifest hash mismatch")
    shards = json.loads((mapping_dir / "mapping_manifest.json").read_text(encoding="utf-8"))["shards"]
    out = Path(settings["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    summary_path = out / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {
        "config_sha256": _sha256(args.config), "references": {}, "runs": []}
    if summary["config_sha256"] != _sha256(args.config):
        raise SystemExit("summary belongs to another config")
    k, cap, tolerance = settings["k"], settings["max_hits_per_seed"], settings["placement_tolerance_nt"]
    run = {"started_utc": _now(), "code": {**_code_state(Path.cwd()), "seed_diagnosis_sha256": _sha256(Path("src/capsprom/data/seed_diagnosis.py"))}}
    groups = collections.defaultdict(list)
    for entry in mapping["collections"]:
        groups[(entry["acquisition"], entry["reference_file"])].append(entry["collection_id"])
    for (acquisition, reference_file), collections_ in groups.items():
        if reference_file in summary["references"]:
            continue
        records = []
        for collection_id in collections_:
            records_path = mapping_dir / "records" / f"{collection_id}.csv.gz"
            if _sha256(records_path) != shards[collection_id]["records_sha256"]:
                raise SystemExit(f"{collection_id}: mapping records hash mismatch")
            unmapped = {r["record_id"] for r in _gz(records_path) if r["status"] == "unmapped"}
            canonical = Path(mapping["mapping"]["canonical_root"]) / f"{collection_id}.csv.gz"
            records += [r for r in _gz(canonical) if r["record_id"] in unmapped]
        seeds = {r["record_id"]: {o: r["sequence"].upper()[o : o + k] for o in seed_offsets(len(r["sequence"]), k)} for r in records}
        scanner = ExactScanner({s for per in seeds.values() for s in per.values()}, k=k, max_hits=cap)
        reference = Path("data/acquired") / acquisition / reference_file
        started = _now()
        with TwoBitGenome(reference) as genome:
            for name in sorted(genome.sequence_names):
                scanner.scan(name, contig_codes(genome, name))
        rows, counts = [], collections.Counter()
        support = collections.Counter()
        for r in sorted(records, key=lambda item: item["record_id"]):
            per = seeds[r["record_id"]]
            result = classify(len(r["sequence"]), {o: scanner.loci(s) for o, s in per.items()},
                              {o for o, s in per.items() if s in scanner.truncated}, k=k, tolerance=tolerance)
            place = result["best_place"] or ("", "", "")
            rows.append({"record_id": r["record_id"], "collection_id": r["collection_id"], "source_class": r["source_class"],
                         "label": r["label"], **{c: result[c] for c in ("category", "seeds", "repetitive_seeds", "seeds_with_hits", "best_cluster_seeds")},
                         "best_contig": place[0], "best_strand": place[1], "best_start": place[2]})
            counts[f"{r['collection_id']}|{r['source_class']}|{result['category']}"] += 1
            support[f"{r['collection_id']}|{r['source_class']}|{result['best_cluster_seeds']}"] += 1
        table = out / f"records_{Path(reference_file).stem}.csv.gz"
        write_csv_gz(COLUMNS, rows, table)
        summary["references"][reference_file] = {
            "reference_sha256": _sha256(reference), "collections": collections_, "records": len(rows),
            "seeds": sum(len(v) for v in seeds.values()), "repetitive_seed_sequences": len(scanner.truncated),
            "categories": dict(sorted(counts.items())), "best_cluster_seeds": dict(sorted(support.items())),
            "table": str(table), "table_sha256": _sha256(table), "started_utc": started, "finished_utc": _now(),
        }
        write_json_atomic(summary_path, summary)
        print(json.dumps({reference_file: len(rows)}), flush=True)
    run["finished_utc"] = _now()
    summary["runs"].append(run)
    write_json_atomic(summary_path, summary)


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
