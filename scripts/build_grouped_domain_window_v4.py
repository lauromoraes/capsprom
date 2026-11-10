"""Build the ledgered, homology-grouped 251-nt CNNProm eukaryotic datasets of grouped builds v4 and v5 (condition orig).

Each dataset is rebuilt from its canonical collection with the build-v1 filters,
checked for sequence equivalence with the build-v1 records, placed at every
exact B2 locus (mapping v5) and every accepted B3 locus (B3 v1), grouped by
alignment, Hamming, and every-locus genomic-overlap edges
(``configs/homology_grouping_v3.yaml``; build v5 uses the pair-type thresholds of
``configs/homology_grouping_v4.yaml`` and reports the below-threshold overlapping pairs
that end up in different partitions), and partitioned. A dataset is written
to a staging directory and renamed when complete; ``build_state.json`` is
rewritten atomically after each dataset, so an interrupted run resumes.
"""

from __future__ import annotations

import argparse
import collections
import csv
import gzip
import json
import shutil
import tempfile
from pathlib import Path

import yaml

from capsprom.data.eukaryotic_build import build_loci, coordinate_tables
from capsprom.data.genomic_overlap_audit import overlap_edges_for_rule, residual_crossings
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

RESIDUAL_BINS = (1, 63, 126)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/grouped_domain_window_build_v4.yaml"))
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--dataset", action="append", help="restrict to a dataset_id (repeatable)")
    parser.add_argument("--threads", type=int, default=None)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["build_enabled"]:
        raise SystemExit("build_enabled is false in the build config")
    check_pins(config)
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


def check_pins(config: dict) -> None:
    inputs = config["inputs"]
    pins = [
        (config["grouping"]["protocol"], config["grouping"]["protocol_sha256"]),
        (inputs["canonical_manifest"], inputs["canonical_manifest_sha256"]),
        (inputs["canonicalization_config"], inputs["canonicalization_config_sha256"]),
        (inputs["mapping_manifest"], inputs["mapping_manifest_sha256"]),
        (inputs["b3_manifest"], inputs["b3_manifest_sha256"]),
    ]
    for path, expected in pins:
        if sha256_file(Path(path)) != expected:
            raise SystemExit(f"hash mismatch: {path}")


def _build(dataset, config, protocol, settings, mmseqs, root, target, config_sha256) -> dict:
    dataset_id = dataset["dataset_id"]
    canonical = Path(dataset["canonical_table"]["path"])
    if sha256_file(canonical) != dataset["canonical_table"]["sha256"]:
        raise ValueError(f"canonical hash mismatch: {canonical}")
    rows = _gz(canonical)
    rules = config["crop_rules"][dataset["crop_rule"]]
    kept, removals, counts = rebuild_rows(rows, {cls: CropRule(r["start"], r["end"]) for cls, r in rules.items()})
    if {len(record.sequence) for record in kept} != {dataset["window_nt"]}:
        raise ValueError(f"{dataset_id}: rebuilt records are not {dataset['window_nt']} nt")

    reference = Path(dataset["equivalence_reference"]["path"])
    if sha256_file(reference) != dataset["equivalence_reference"]["sha256"]:
        raise ValueError(f"build-v1 records hash mismatch: {reference}")
    with reference.open(encoding="utf-8", newline="") as handle:
        v1_rows = [(int(r["label"]), r["sequence"].strip().upper()) for r in csv.DictReader(handle)]
    equivalence = sequence_equivalence(kept, v1_rows)
    if not equivalence["equal"]:
        raise RuntimeError(f"{dataset_id}: rebuild is not sequence-equivalent to the build-v1 records: {equivalence}")

    _, v5_loci, _, b3_loci = coordinate_tables(config, dataset["collection_id"], dataset["assembly"]["reference_file"])
    loci = build_loci([r.record_id for r in kept], v5_loci, b3_loci)
    exact_ids = {row["record_id"] for row in v5_loci if row["match_class"] == "exact"}
    records = [GroupingRecord(r.record_id, r.sequence, r.label, r.record_id) for r in kept]

    staging = Path(tempfile.mkdtemp(prefix=f".{dataset_id}-", dir=root))
    try:
        search = run_mmseqs_search(records, staging / "mmseqs", mmseqs, settings)
        shutil.rmtree(staging / "mmseqs" / "tmp", ignore_errors=True)
        if search["binary_sha256"] != config["grouping"]["mmseqs2_binary_sha256"]:
            raise ValueError("MMseqs2 binary differs from the pinned binary")
        edges = {
            "alignment": alignment_edges(Path(search["hits"]), settings),
            "hamming": hamming_edges(records, protocol["grouping"]["hamming_edge"]["max_mismatch_fraction"]),
        }
        labels = {r.record_id: r.label for r in kept}
        edges["genomic_overlap"], below = overlap_edges_for_rule(loci, labels, protocol["grouping"]["genomic_overlap_edge"])
        groups = connected_groups(records, edges)
        report = grouping_report(records, groups, protocol["grouping"]["max_component_fraction"])
        source = collections.Counter(
            "none" if not loci[r.record_id] else ("exact_b2" if r.record_id in exact_ids else "accepted_b3") for r in kept)
        report["coordinate_coverage"] = sum(bool(found) for found in loci.values()) / len(records)
        report["loci"] = {"single": sum(len(f) == 1 for f in loci.values()), "multi": sum(len(f) > 1 for f in loci.values()),
                          "none": sum(not f for f in loci.values()), "by_source": dict(sorted(source.items()))}
        if report["oversized"]:
            write_json_atomic(root / f"{dataset_id}.blocked.json", {"config_sha256": config_sha256, "report": report})
            raise RuntimeError(f"{dataset_id}: largest group exceeds the review limit; not partitioned")
        grouping = config["grouping"]
        assignment = partition_groups(records, groups, test_fraction=grouping["test_fraction"], seed=grouping["assignment_seed"],
                                      folds=grouping["inner_folds"], fold_seed=grouping["inner_fold_seed"])
        crossing = cross_partition_edges(groups, assignment)
        if any(crossing.values()):
            raise AssertionError(f"{dataset_id}: cross-partition edges remain: {crossing}")
        residual = residual_crossings(below, labels, assignment, RESIDUAL_BINS)

        with (staging / "records.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "record_index", "source_class", "label", "sequence", "group", "partition", "n_loci"])
            for record in kept:
                writer.writerow([record.record_id, record.record_index, record.source_class, record.label, record.sequence,
                                 groups.group_of[record.record_id], assignment[record.record_id], len(loci[record.record_id])])
        with (staging / "loci.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "contig", "start", "end", "strand"])
            for record in kept:
                for contig, start, end, strand in loci[record.record_id]:
                    writer.writerow([record.record_id, contig, start, end, strand])

        identity = config["build"]["dataset_identity_pattern"].replace("<collection_id>", dataset["collection_id"])
        ledger = {
            "identity": identity,
            "condition": config["build"]["condition"],
            "protocol": config["build"]["protocol"],
            "comparability": config["build"]["comparability"],
            "inputs": {"collection_id": dataset["collection_id"], "canonical_table_sha256": dataset["canonical_table"]["sha256"],
                       "canonical_manifest_sha256": config["inputs"]["canonical_manifest_sha256"],
                       "mapping_manifest_sha256": config["inputs"]["mapping_manifest_sha256"],
                       "b3_manifest_sha256": config["inputs"]["b3_manifest_sha256"], "assembly": dataset["assembly"]},
            "organism": dataset["organism"],
            "interventions": ledger_interventions(removals, counts, config["filters"]),
            "protocol_transformations": [{"rule_id": "native_window", **rules}],
            "stage_counts": counts,
            "filters_precede_partitioning": True,
            "partitions": partition_counts(kept, assignment),
            "equivalence_with_build_v1": equivalence,
        }
        write_json_atomic(staging / "ledger.json", ledger)
        test = [record for record in kept if assignment[record.record_id] == "test"]
        manifest = {
            "dataset_id": dataset_id,
            "identity": identity,
            "window_nt": dataset["window_nt"],
            "records": len(kept),
            "test_records_by_label": {str(label): sum(r.label == label for r in test) for label in (0, 1)},
            "grouping": {**report, "edges_by_source": {k: len(v) for k, v in edges.items()}, "cross_partition_edges": crossing,
                         "below_threshold_overlap_pairs": len(below), "below_threshold_crossings": residual},
            "mmseqs": {k: search[k] for k in ("binary_sha256", "version", "command_line", "hits_sha256")},
            "config_sha256": config_sha256,
            "outputs": {name: sha256_file(staging / name) for name in ("records.csv", "loci.csv", "ledger.json")},
        }
        write_json_atomic(staging / "build_manifest.json", manifest)
        staging.rename(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {"records": len(kept), "groups": report["groups"], "largest_group": report["largest_group"],
            "loci_by_source": report["loci"]["by_source"], "test_records_by_label": manifest["test_records_by_label"]}


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


if __name__ == "__main__":
    main()
