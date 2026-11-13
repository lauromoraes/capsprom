"""Build the reconstructed (recon) counterparts of the CNNProm eukaryotic datasets (reconstructed builds v1 and v2).

Starts from the kept records of the counterpart orig build (v4 for recon v1, v5 for recon v2), re-reads every row from the
reference assembly by the reconstruction rule, re-applies the collision and
duplicate filters, regroups the recon rows with the protocol of its config, and keeps
the partition of each record from the orig build. The build fails if any recon edge
crosses an inherited partition. Resumable per dataset like build v4.
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import shutil
import tempfile
from pathlib import Path

import yaml

from capsprom.data.eukaryotic_build import build_loci, coordinate_tables, reconstruct
from capsprom.data.genomic_overlap_audit import overlap_edges_for_rule, residual_crossings
from capsprom.data.homology_grouping import (
    GroupingRecord,
    SearchSettings,
    alignment_edges,
    connected_groups,
    cross_partition_edges,
    grouping_report,
    hamming_edges,
    run_mmseqs_search,
)
from capsprom.data.loading import sha256_file
from capsprom.data.prokaryotic_rebuild import CropRule, ledger_interventions, partition_counts, rebuild_rows
from capsprom.data.twobit import TwoBitGenome
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/cnnprom_eukaryotic_reconstructed_build_v1.yaml"))
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--dataset", action="append")
    parser.add_argument("--threads", type=int, default=None)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["build_enabled"]:
        raise SystemExit("build_enabled is false in the build config")
    orig_config_path = Path(config["build"]["counterpart"].split()[0])
    if sha256_file(orig_config_path) != config["build"]["counterpart_config_sha256"]:
        raise SystemExit("orig build config hash mismatch")
    orig_config = yaml.safe_load(orig_config_path.read_text(encoding="utf-8"))
    for path, expected in ((config["grouping"]["protocol"], config["grouping"]["protocol_sha256"]),
                           (config["inputs"]["mapping_manifest"], config["inputs"]["mapping_manifest_sha256"]),
                           (config["inputs"]["b3_manifest"], config["inputs"]["b3_manifest_sha256"])):
        if sha256_file(Path(path)) != expected:
            raise SystemExit(f"hash mismatch: {path}")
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
    orig_by_id = {d["dataset_id"]: d for d in orig_config["datasets"]}
    for dataset in config["datasets"]:
        dataset_id = dataset["dataset_id"]
        if args.dataset and dataset_id not in args.dataset:
            continue
        target = root / dataset_id
        if target.exists():
            print(json.dumps({dataset_id: "already_built"}), flush=True)
            continue
        summary = _build(dataset, orig_by_id[dataset["orig_dataset_id"]], config, protocol, settings, args.mmseqs, root, target, config_sha256)
        state["datasets"][dataset_id] = {"status": "complete", "build_manifest_sha256": sha256_file(target / "build_manifest.json")}
        write_json_atomic(state_path, state)
        print(json.dumps({dataset_id: summary}), flush=True)


def _orig_records(config: dict, orig: dict) -> tuple[list[dict], dict]:
    folder = Path(config["inputs"]["orig_build_root"]) / orig["dataset_id"]
    manifest = json.loads((folder / "build_manifest.json").read_text(encoding="utf-8"))
    if manifest["config_sha256"] != config["build"]["counterpart_config_sha256"]:
        raise ValueError(f"{orig['dataset_id']}: orig build output comes from another config")
    if sha256_file(folder / "records.csv") != manifest["outputs"]["records.csv"]:
        raise ValueError(f"{orig['dataset_id']}: orig build records hash mismatch")
    with (folder / "records.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle)), manifest


def _build(dataset, orig, config, protocol, settings, mmseqs, root, target, config_sha256) -> dict:
    dataset_id = dataset["dataset_id"]
    orig_rows, orig_manifest = _orig_records(config, orig)
    reference = Path(orig["assembly"]["reference_file"])
    if sha256_file(reference) != orig["assembly"]["reference_sha256"]:
        raise ValueError(f"reference hash mismatch: {reference}")
    v5_records, v5_loci, b3_records, b3_loci = coordinate_tables(config, dataset["collection_id"], orig["assembly"]["reference_file"])
    v5_status = {r["record_id"]: r["status"] for r in v5_records}
    b3_status = {r["record_id"]: r["status"] for r in b3_records}
    exact = collections.defaultdict(list)
    for row in v5_loci:
        if row["match_class"] == "exact":
            exact[row["record_id"]].append((row["contig_accession"], int(row["start"]), int(row["end"]), row["strand"]))
    accepted = build_loci({r["record_id"] for r in b3_records}, [], b3_loci)

    results = {}
    with TwoBitGenome(reference) as genome:
        def fetch(contig, start, end, reverse):
            return genome.fetch(contig, start, end, reverse_complement=reverse)

        for row in orig_rows:
            record_id = row["record_id"]
            results[record_id] = reconstruct(record_id, row["sequence"], v5_status[record_id], sorted(exact.get(record_id, [])),
                                             b3_status.get(record_id), accepted.get(record_id, []), fetch)
    admitted = [row for row in orig_rows if results[row["record_id"]].outcome != "excluded"]
    pseudo = [{"record_id": r["record_id"], "record_index": r["record_index"], "source_class": r["source_class"], "label": r["label"],
               "sequence": results[r["record_id"]].sequence, "length": "251", "length_matches_expected": "true"} for r in admitted]
    crops = {cls: CropRule(0, 251) for cls in {r["source_class"] for r in pseudo}}
    kept, removals, counts = rebuild_rows(pseudo, crops)
    by_reason = collections.Counter((results[r["record_id"]].reason, int(r["label"])) for r in orig_rows)
    counts = {"orig_build_v4": _by_label(int(r["label"]) for r in orig_rows), "after_reconstruction": counts["input"], **{
        k: v for k, v in counts.items() if k not in ("input", "after_length_exclusion", "after_strict_dna")}}

    loci = build_loci([r.record_id for r in kept], [
        {"record_id": rid, "contig_accession": c, "start": s, "end": e, "strand": st, "match_class": "exact"}
        for rid, found in exact.items() for c, s, e, st in found], b3_loci)
    records = [GroupingRecord(r.record_id, r.sequence, r.label, r.record_id) for r in kept]
    assignment = {r["record_id"]: r["partition"] for r in orig_rows}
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
        kept_assignment = {r.record_id: assignment[r.record_id] for r in kept}
        policy = config["grouping"].get("crossing_policy", "fail")
        crossing_exclusions = []
        while True:
            groups = connected_groups(records, edges)
            crossing = cross_partition_edges(groups, kept_assignment)
            if not any(crossing.values()):
                break
            bad = {rid for left, right in groups.edges if kept_assignment[left] != kept_assignment[right]
                   for rid in (left, right) if results[rid].outcome == "changed"}
            if policy != "exclude_changed_endpoint" or not bad:
                raise AssertionError(f"{dataset_id}: recon edges cross inherited partitions: {crossing}")
            crossing_exclusions.extend(sorted(bad))
            kept = [r for r in kept if r.record_id not in bad]
            records = [r for r in records if r.record_id not in bad]
            kept_assignment = {rid: p for rid, p in kept_assignment.items() if rid not in bad}
            labels = {rid: v for rid, v in labels.items() if rid not in bad}
            loci = {rid: v for rid, v in loci.items() if rid not in bad}
            edges["alignment"] = {e for e in edges["alignment"] if not bad.intersection(e)}
            edges["hamming"] = {e for e in edges["hamming"] if not bad.intersection(e)}
            edges["genomic_overlap"], below = overlap_edges_for_rule(loci, labels, protocol["grouping"]["genomic_overlap_edge"])
        if crossing_exclusions:
            counts["after_crossing_exclusion"] = _by_label(r.label for r in kept)
        report = grouping_report(records, groups, protocol["grouping"]["max_component_fraction"])
        residual = residual_crossings(below, labels, kept_assignment, (1, 63, 126))
        released = {r["record_id"]: r["sequence"] for r in orig_rows}
        with (staging / "records.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "record_index", "source_class", "label", "sequence", "comparison_with_release",
                             "reconstruction_rule", "differences", "locus", "group", "partition"])
            for record in kept:
                result = results[record.record_id]
                assert result.sequence == record.sequence and len(released[record.record_id]) == len(record.sequence)
                writer.writerow([record.record_id, record.record_index, record.source_class, record.label, record.sequence,
                                 result.outcome, result.reason, result.differences, ":".join(map(str, result.locus)),
                                 groups.group_of[record.record_id], kept_assignment[record.record_id]])
        with (staging / "loci.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["record_id", "contig", "start", "end", "strand"])
            for record in kept:
                for contig, start, end, strand in loci[record.record_id]:
                    writer.writerow([record.record_id, contig, start, end, strand])
        identity = config["build"]["dataset_identity_pattern"].replace("<collection_id>", dataset["collection_id"])
        comparison = collections.Counter(f"{results[r.record_id].outcome}|{r.label}" for r in kept)
        ledger = {
            "identity": identity,
            "condition": config["build"]["condition"],
            "protocol": config["build"]["protocol"],
            "comparability": config["build"]["comparability"],
            "inputs": {"collection_id": dataset["collection_id"], "orig_dataset_id": orig["dataset_id"],
                       "orig_build_manifest_sha256": sha256_file(Path(config["inputs"]["orig_build_root"]) / orig["dataset_id"] / "build_manifest.json"),
                       "orig_records_sha256": orig_manifest["outputs"]["records.csv"], "assembly": orig["assembly"],
                       "mapping_manifest_sha256": config["inputs"]["mapping_manifest_sha256"],
                       "b3_manifest_sha256": config["inputs"]["b3_manifest_sha256"]},
            "organism": orig["organism"],
            "reconstruction": {"rule": config["build"]["reconstruction_rule"],
                               "records_by_reason_and_label": {f"{reason}|{label}": n for (reason, label), n in sorted(by_reason.items())},
                               "excluded_record_ids": sorted(rid for rid, res in results.items() if res.outcome == "excluded")},
            "comparison_with_release": dict(sorted(comparison.items())),
            "interventions": ledger_interventions(removals, counts, {k: v for k, v in config["filters"].items() if k != "reconstruction"}),
            "stage_counts": counts,
            "partitions": partition_counts(kept, kept_assignment),
            "partition_source": config["grouping"].get("partition_source", "inherited_from_orig_build_v4"),
        }
        if "crossing_policy" in config["grouping"]:
            ledger["crossing_exclusion"] = {"policy": policy, "reason": "recon_edge_crosses_inherited_partition",
                                            "excluded_record_ids": crossing_exclusions}
        write_json_atomic(staging / "ledger.json", ledger)
        test = [r for r in kept if kept_assignment[r.record_id] == "test"]
        manifest = {
            "dataset_id": dataset_id, "identity": identity, "window_nt": 251, "records": len(kept),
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
    return {"records": len(kept), "comparison_with_release": ledger["comparison_with_release"], "largest_group": report["largest_group"]}


def _by_label(labels) -> dict[str, int]:
    found = collections.Counter(labels)
    return {str(label): found.get(label, 0) for label in (0, 1)}


if __name__ == "__main__":
    main()
