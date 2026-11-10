"""Build the ledgered, homology-grouped 81-nt prokaryotic datasets (grouped builds v3 and v6).

Each dataset is rebuilt from its canonical collection, checked for sequence
equivalence with the pooled regenerated-v3 records when the config names them
(build v3; the iPro-MP datasets of build v6 have none and keep their released
split as ``source_split``), after the declared record exclusions when the
config lists them (``filters.declared_exclusion``), placed at every exact locus
of its assembly, grouped by alignment, Hamming, and every-locus genomic-overlap
edges (``configs/homology_grouping_v2.yaml``), and partitioned. A dataset is
written to a staging directory and renamed when complete; ``build_state.json``
is rewritten atomically after each dataset, so an interrupted run resumes.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import shutil
import tempfile
from pathlib import Path

import yaml

from capsprom.data.exact_mapping import read_fasta
from capsprom.data.genomic_overlap_audit import enumerate_loci, every_locus_overlap_edges
from capsprom.data.homology_grouping import (
    GroupingRecord,
    SearchSettings,
    alignment_edges,
    connected_groups,
    cross_partition_edges,
    grouping_report,
    hamming_edges,
    partition_groups,
    run_mmseqs_search,
)
from capsprom.data.loading import sha256_file
from capsprom.data.prokaryotic_rebuild import CropRule, ledger_interventions, partition_counts, rebuild_rows, sequence_equivalence
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/grouped_domain_window_build_v3.yaml"))
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--dataset", action="append", help="restrict to a dataset_id (repeatable)")
    parser.add_argument("--threads", type=int, default=None)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["build_enabled"]:
        raise SystemExit("build_enabled is false in the build config")
    _check_pins(config)
    protocol = yaml.safe_load(Path(config["grouping"]["protocol"]).read_text(encoding="utf-8"))
    settings = SearchSettings.from_config(protocol["search"])
    if args.threads:
        settings = SearchSettings(**{**settings.__dict__, "threads": args.threads})
    root = Path(config["output_root"])
    root.mkdir(parents=True, exist_ok=True)
    config_sha256 = sha256_file(args.config)
    state_path = root / "build_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"config_sha256": config_sha256, "datasets": {}}
    if state["config_sha256"] != config_sha256:
        raise SystemExit("build_state.json belongs to another config; use a new output root")
    for dataset in config["datasets"]:
        dataset_id = dataset["dataset_id"]
        if args.dataset and dataset_id not in args.dataset:
            continue
        target = root / dataset_id
        if target.exists():
            manifest = json.loads((target / "build_manifest.json").read_text(encoding="utf-8"))
            if manifest["config_sha256"] != config_sha256:
                raise SystemExit(f"{dataset_id}: existing output was built from another config")
            print(json.dumps({dataset_id: "already_built"}), flush=True)
            continue
        summary = _build(dataset, config, protocol, settings, args.mmseqs, root, target, config_sha256)
        state["datasets"][dataset_id] = {"status": "complete", "build_manifest_sha256": sha256_file(target / "build_manifest.json")}
        write_json_atomic(state_path, state)
        print(json.dumps({dataset_id: summary}), flush=True)


def _check_pins(config: dict) -> None:
    pins = [
        (config["grouping"]["protocol"], config["grouping"]["protocol_sha256"]),
        (config["build"]["evaluation_protocol"], config["build"]["evaluation_protocol_sha256"]),
        (config["inputs"]["canonical_manifest"], config["inputs"]["canonical_manifest_sha256"]),
    ]
    exclusion = config["filters"].get("declared_exclusion")
    if exclusion:
        pins.append((exclusion["list"]["path"], exclusion["list"]["sha256"]))
    for path, expected in pins:
        if sha256_file(Path(path)) != expected:
            raise SystemExit(f"hash mismatch: {path}")


def _crops(config: dict, dataset: dict) -> dict[str, CropRule]:
    rules = config["crop_rules"][dataset["crop_rule"]]
    return {source_class: CropRule(rule["start"], rule["end"]) for source_class, rule in rules.items()}


def _build(dataset, config, protocol, settings, mmseqs, root, target, config_sha256) -> dict:
    dataset_id = dataset["dataset_id"]
    canonical = Path(dataset["canonical_table"]["path"])
    if sha256_file(canonical) != dataset["canonical_table"]["sha256"]:
        raise ValueError(f"canonical hash mismatch: {canonical}")
    with gzip.open(canonical, "rt", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    exclusion = config["filters"].get("declared_exclusion")
    excluded = None
    if exclusion:
        with Path(exclusion["list"]["path"]).open(encoding="utf-8", newline="") as handle:
            excluded = {r["record_id"]: r["reason"] for r in csv.DictReader(handle) if r["collection_id"] == dataset["collection_id"]}
    kept, removals, counts = rebuild_rows(rows, _crops(config, dataset), excluded)
    if {len(record.sequence) for record in kept} != {dataset["window_nt"]}:
        raise ValueError(f"{dataset_id}: rebuilt records are not {dataset['window_nt']} nt")

    v3_rows: list[tuple[int, str]] = []
    v3_partition: dict[tuple[int, str], str] = {}
    reference = dataset.get("equivalence_reference")
    for entry in (reference or {}).get("files", []):
        path = Path(entry["path"])
        if sha256_file(path) != entry["sha256"]:
            raise ValueError(f"v3 file hash mismatch: {path}")
        split = "test" if path.name.endswith("-test.csv") else "train"
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                key = (int(row["label"]), row["sequence"].strip().upper())
                v3_rows.append(key)
                v3_partition[key] = split
    if reference is not None:
        equivalence = sequence_equivalence(kept, v3_rows)
        if not equivalence["equal"] or len(v3_partition) != len(v3_rows):
            raise RuntimeError(f"{dataset_id}: rebuild is not sequence-equivalent to the v3 records: {equivalence}")
        split_column = "v3_partition"
        split_of = {record.record_id: v3_partition[(record.label, record.sequence)] for record in kept}
    else:
        equivalence = {"not_applicable": dataset["equivalence_not_applicable"]}
        split_column = "source_split"
        released = {row["record_id"]: row["source_split"] for row in rows}
        split_of = {record.record_id: released[record.record_id] for record in kept}

    genome = Path(dataset["assembly"]["genome_fasta"])
    if sha256_file(genome) != dataset["assembly"]["genome_fasta_sha256"]:
        raise ValueError(f"genome hash mismatch: {genome}")
    records = [GroupingRecord(r.record_id, r.sequence, r.label, r.record_id) for r in kept]
    loci = enumerate_loci(records, read_fasta(genome))

    staging = Path(tempfile.mkdtemp(prefix=f".{dataset_id}-", dir=root))
    try:
        # The search sees positional aliases (r<index in kept order>), since record ids may contain
        # whitespace that MMseqs2 would truncate (the iPro-MP ids, R-142); its edges are mapped back.
        alias = [GroupingRecord(f"r{index}", r.sequence, r.label, f"r{index}") for index, r in enumerate(records)]
        real = {a.record_id: r.record_id for a, r in zip(alias, records, strict=True)}
        search = run_mmseqs_search(alias, staging / "mmseqs", mmseqs, settings)
        shutil.rmtree(staging / "mmseqs" / "tmp", ignore_errors=True)
        if search["binary_sha256"] != config["grouping"]["mmseqs2_binary_sha256"]:
            raise ValueError("MMseqs2 binary differs from the pinned binary")
        aligned = {tuple(sorted((real[a], real[b]))) for a, b in alignment_edges(Path(search["hits"]), settings)}
        edges = {
            "alignment": aligned,
            "hamming": hamming_edges(records, protocol["grouping"]["hamming_edge"]["max_mismatch_fraction"]),
            "genomic_overlap": every_locus_overlap_edges(loci, protocol["grouping"]["genomic_overlap_edge"]["minimum_shared_bases"]),
        }
        groups = connected_groups(records, edges)
        report = grouping_report(records, groups, protocol["grouping"]["max_component_fraction"])
        report["coordinate_coverage"] = sum(bool(found) for found in loci.values()) / len(records)
        report["loci"] = {
            "single": sum(len(found) == 1 for found in loci.values()),
            "multi": sum(len(found) > 1 for found in loci.values()),
            "none": sum(not found for found in loci.values()),
        }
        if report["oversized"]:
            raise RuntimeError(f"{dataset_id}: largest group exceeds the review limit; not partitioned")
        grouping = config["grouping"]
        assignment = partition_groups(
            records,
            groups,
            test_fraction=grouping["test_fraction"],
            seed=grouping["assignment_seed"],
            folds=grouping["inner_folds"],
            fold_seed=grouping["inner_fold_seed"],
        )
        crossing = cross_partition_edges(groups, assignment)
        if any(crossing.values()):
            raise AssertionError(f"{dataset_id}: cross-partition edges remain: {crossing}")

        with (staging / "records.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "record_index", "source_class", "label", "sequence", "group", "partition", split_column, "n_loci"])
            for record in kept:
                writer.writerow([
                    record.record_id, record.record_index, record.source_class, record.label, record.sequence,
                    groups.group_of[record.record_id], assignment[record.record_id],
                    split_of[record.record_id], len(loci[record.record_id]),
                ])
        with (staging / "loci.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "contig", "start", "end", "strand"])
            for record in kept:
                for contig, start, end, strand in sorted(loci[record.record_id]):
                    writer.writerow([record.record_id, contig, start, end, strand])

        identity = config["build"]["dataset_identity_pattern"].replace("<collection_id>", dataset["collection_id"])
        ledger = {
            "identity": identity,
            "condition": config["build"]["condition"],
            "protocol": config["build"]["protocol"],
            "comparability": config["build"]["comparability"],
            "inputs": {
                "collection_id": dataset["collection_id"],
                "canonical_table_sha256": dataset["canonical_table"]["sha256"],
                "canonical_manifest_sha256": config["inputs"]["canonical_manifest_sha256"],
                "assembly": {k: v for k, v in dataset["assembly"].items() if k != "genome_fasta"},
            },
            "organism": dataset["organism"],
            "interventions": ledger_interventions(removals, counts, config["filters"]),
            "protocol_transformations": [{"rule_id": "crop_to_domain_window", **config["crop_rules"][dataset["crop_rule"]]}],
            "stage_counts": counts,
            "filters_precede_partitioning": True,
            "partitions": partition_counts(kept, assignment),
            "equivalence_with_v3": equivalence,
        }
        write_json_atomic(staging / "ledger.json", ledger)
        test = [record for record in kept if assignment[record.record_id] == "test"]
        manifest = {
            "dataset_id": dataset_id,
            "identity": identity,
            "window_nt": dataset["window_nt"],
            "records": len(kept),
            "test_records_by_label": {str(label): sum(r.label == label for r in test) for label in (0, 1)},
            "grouping": {**report, "cross_partition_edges": crossing},
            "mmseqs": {**{k: search[k] for k in ("binary_sha256", "version", "command_line", "hits_sha256")}, "query_ids": "r<index in records.csv order>"},
            "config_sha256": config_sha256,
            "outputs": {name: sha256_file(staging / name) for name in ("records.csv", "loci.csv", "ledger.json")},
        }
        write_json_atomic(staging / "build_manifest.json", manifest)
        staging.rename(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {
        "records": len(kept),
        "groups": report["groups"],
        "largest_group": report["largest_group"],
        "multi_locus": report["loci"]["multi"],
        "test_records_by_label": manifest["test_records_by_label"],
    }


if __name__ == "__main__":
    main()
