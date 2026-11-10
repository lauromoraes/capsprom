"""Independent audit of grouped builds v3 and v6 (configs/grouped_build_v3_audit_v1.yaml,
configs/grouped_build_v6_audit_v1.yaml).

Recomputes, without the builder's search, overlap, or distance code: record
provenance against the canonical tables and the declared crops, the ledger's
coverage of every canonical record, sequence equivalence with the v3 files
(or, for build v6, the released split against the canonical table and the
declared exclusions against their pinned list), every exact locus, and the
overlap, Hamming, and alignment pairs that cross partitions or groups. It also
rebuilds the groups as connected components of those pairs and reports the
largest component under each edge type alone. Reads no model output; reports
counts only.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime
import gzip
import json
import subprocess
from pathlib import Path

import yaml

from capsprom.data.build_audit import (
    LocusIndex,
    alignment_pairs,
    components,
    crossing_counts,
    hamming_pairs,
    overlapping_pairs,
    reverse_complement,
    same_partition,

)
from capsprom.data.exact_mapping import read_fasta
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/grouped_build_v3_audit_v1.yaml"))
    parser.add_argument("--dataset", action="append")
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["audit_enabled"]:
        raise SystemExit("audit_enabled is false in the audit config")
    audit = config["audit"]
    _pin(audit["build_config"], audit["build_config_sha256"])
    build = yaml.safe_load(Path(audit["build_config"]).read_text(encoding="utf-8"))
    root = Path(build["output_root"])
    _pin(root / "build_state.json", audit["build_state_sha256"])
    state = json.loads((root / "build_state.json").read_text(encoding="utf-8"))
    thresholds = config["thresholds"]
    out = Path(audit["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    results_path = out / "results.json"
    results = json.loads(results_path.read_text(encoding="utf-8")) if results_path.exists() else {}
    started = _now()
    for dataset in build["datasets"]:
        dataset_id = dataset["dataset_id"]
        if (args.dataset and dataset_id not in args.dataset) or dataset_id in results:
            continue
        results[dataset_id] = _audit(dataset, build, root, state, thresholds, audit)
        write_json_atomic(results_path, results)
        print(json.dumps({dataset_id: results[dataset_id]["passed"]}), flush=True)
    recount = config.get("ecoli_build_v2_recount")
    if recount and "ecoli_build_v2_recount" not in results:
        results["ecoli_build_v2_recount"] = _recount_v2(recount, build)
        write_json_atomic(results_path, results)
    datasets = [d["dataset_id"] for d in build["datasets"]]
    write_json_atomic(out / "audit_manifest.json", {
        "config": str(args.config),
        "config_sha256": sha256_file(args.config),
        "started_utc": started,
        "finished_utc": _now(),
        **_code_identity(),
        "results_sha256": sha256_file(results_path),
        "datasets_audited": sum(d in results for d in datasets),
        "datasets_passed": sum(results.get(d, {}).get("passed", False) for d in datasets),
    })


def _audit(dataset: dict, build: dict, root: Path, state: dict, thresholds: dict, audit: dict) -> dict:
    dataset_id = dataset["dataset_id"]
    target = root / dataset_id
    checks: dict[str, object] = {}
    manifest_path = target / "build_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    checks["state_lists_manifest"] = state["datasets"][dataset_id]["build_manifest_sha256"] == sha256_file(manifest_path)
    checks["output_hashes"] = all(sha256_file(target / name) == digest for name, digest in manifest["outputs"].items())
    checks["hits_hash"] = sha256_file(target / "mmseqs" / "hits.m8") == manifest["mmseqs"]["hits_sha256"]

    records = _plain(target / "records.csv")
    ids = [r["record_id"] for r in records]
    partition = {r["record_id"]: r["partition"] for r in records}
    group = {r["record_id"]: r["group"] for r in records}
    label = {r["record_id"]: int(r["label"]) for r in records}
    checks["unique_ids"] = len(set(ids)) == len(ids)
    checks["window_and_alphabet"] = all(len(r["sequence"]) == dataset["window_nt"] and set(r["sequence"]) <= set("ACGT") for r in records)

    _pin(dataset["canonical_table"]["path"], dataset["canonical_table"]["sha256"])
    canonical = {row["record_id"]: row for row in _gz(Path(dataset["canonical_table"]["path"]))}
    crops = build["crop_rules"][dataset["crop_rule"]]
    provenance_errors = 0
    for r in records:
        row = canonical.get(r["record_id"])
        if row is None or int(row["label"]) != label[r["record_id"]] or row["source_class"] != r["source_class"]:
            provenance_errors += 1
            continue
        rule = crops[row["source_class"]]
        if row["sequence"].strip().upper()[rule["start"] : rule["end"]] != r["sequence"]:
            provenance_errors += 1
    checks["provenance_errors"] = provenance_errors

    ledger = json.loads((target / "ledger.json").read_text(encoding="utf-8"))
    removed = [entry["record_id"] for item in ledger["interventions"] for entry in item.get("removed", [])]
    length_removed = {e["record_id"] for item in ledger["interventions"] if item["rule_id"] == "length_exclusion" for e in item["removed"]}
    checks["ledger_partition_of_canonical"] = (
        len(removed) == len(set(removed))
        and not set(removed) & set(ids)
        and set(removed) | set(ids) == set(canonical)
    )
    checks["length_rule_matches_canonical_flag"] = length_removed == {k for k, row in canonical.items() if row["length_matches_expected"] != "true"}
    checks["ledger_length_removed"] = len(length_removed)

    exclusion = build["filters"].get("declared_exclusion")
    if exclusion:
        _pin(exclusion["list"]["path"], exclusion["list"]["sha256"])
        with Path(exclusion["list"]["path"]).open(encoding="utf-8", newline="") as handle:
            listed = {r["record_id"]: r["reason"] for r in csv.DictReader(handle) if r["collection_id"] == dataset["collection_id"]}
        declared = {e["record_id"]: e["detail"] for item in ledger["interventions"] if item["rule_id"] == "declared_exclusion" for e in item["removed"]}
        checks["declared_exclusions_match_list"] = declared == listed
        checks["declared_exclusions"] = len(declared)

    if "equivalence_reference" in dataset:
        v3 = collections.Counter()
        for entry in dataset["equivalence_reference"]["files"]:
            _pin(entry["path"], entry["sha256"])
            v3.update((int(row["label"]), row["sequence"].strip().upper()) for row in _plain(Path(entry["path"])))
        checks["equivalent_to_v3"] = v3 == collections.Counter((label[r["record_id"]], r["sequence"]) for r in records)
    else:
        checks["released_split_matches_canonical"] = all(r["source_split"] == canonical.get(r["record_id"], {}).get("source_split") for r in records)

    forward_seen = collections.Counter(r["sequence"] for r in records)
    checks["forward_identities"] = sum(n - 1 for n in forward_seen.values())

    _pin(dataset["assembly"]["genome_fasta"], dataset["assembly"]["genome_fasta_sha256"])
    contigs = read_fasta(Path(dataset["assembly"]["genome_fasta"]))
    index = LocusIndex(contigs)
    loci = {r["record_id"]: index.loci(r["sequence"]) for r in records}
    stored = collections.defaultdict(set)
    for row in _plain(target / "loci.csv"):
        stored[row["record_id"]].add((row["contig"], int(row["start"]), int(row["end"]), row["strand"]))
    checks["loci_match_build"] = all(set(loci[i]) == stored.get(i, set()) for i in ids)
    checks["records_without_locus"] = sum(not found for found in loci.values())
    multi = {i for i, found in loci.items() if len(found) > 1}
    checks["multi_locus_records"] = len(multi)

    overlap = overlapping_pairs(loci, dataset["window_nt"])
    max_distance = int(thresholds["hamming_fraction"] * dataset["window_nt"])
    hamming = {(min(ids[a], ids[b]), max(ids[a], ids[b])) for a, b in hamming_pairs([r["sequence"] for r in records], max_distance)}
    with (target / "mmseqs" / "hits.m8").open(encoding="utf-8") as handle:
        alignment, largest_hits = alignment_pairs(handle, thresholds["min_seq_id"], thresholds["coverage"])
    if manifest["mmseqs"].get("query_ids"):
        # Build v6 searched positional aliases r<index in records.csv order> (R-142).
        alignment = {tuple(sorted((ids[int(a[1:])], ids[int(b[1:])]))) for a, b in alignment}
    checks["overlap"] = crossing_counts(overlap, partition, group)
    checks["overlap_multi_locus"] = crossing_counts([p for p in overlap if p[0] in multi or p[1] in multi], partition, group)
    checks["hamming"] = crossing_counts(hamming, partition, group)
    sequence_of = {r["record_id"]: r["sequence"] for r in records}
    checks["reverse_complement_identities"] = sum(
        1 for a, b in hamming if sequence_of[a] == reverse_complement(sequence_of[b])
    )
    checks["alignment"] = crossing_counts(alignment, partition, group)
    checks["alignment_max_hits_per_query"] = largest_hits

    members = collections.defaultdict(set)
    for i in ids:
        members[group[i]].add("test" if partition[i] == "test" else partition[i])
    checks["groups"] = len(members)
    checks["groups_split"] = sum(len(parts) > 1 for parts in members.values())
    sizes = collections.Counter(group.values())
    checks["largest_group_fraction"] = round(max(sizes.values()) / len(ids), 6)
    by_label = collections.Counter(label.values())
    test_by_label = collections.Counter(label[i] for i in ids if partition[i] == "test")
    checks["test_fraction_by_label"] = {str(k): round(test_by_label[k] / by_label[k], 4) for k in sorted(by_label)}
    folds = collections.defaultdict(collections.Counter)
    for i in ids:
        if partition[i] != "test":
            folds[partition[i]][label[i]] += 1
    checks["inner_folds"] = len(folds)
    checks["inner_folds_with_both_labels"] = sum(len(c) == 2 for c in folds.values())
    if "v3_partition" in records[0]:
        checks["moved_across_train_test_vs_v3"] = sum((partition[r["record_id"]] == "test") != (r["v3_partition"] == "test") for r in records)
    else:
        checks["released_test_records"] = sum(r["source_split"] == "test" for r in records)
        checks["released_test_records_in_test"] = sum(r["source_split"] == "test" and partition[r["record_id"]] == "test" for r in records)

    component = components(ids, overlap | hamming | alignment)
    checks["components_match_groups"] = same_partition(component, group)
    checks["largest_component_by_edge"] = {
        name: max(collections.Counter(components(ids, pairs).values()).values())
        for name, pairs in (("overlap", overlap), ("hamming", hamming), ("alignment", alignment))
    }
    largest = sizes.most_common(1)[0][0]
    checks["largest_group"] = {
        "records": sizes[largest],
        "by_label": {str(k): v for k, v in sorted(collections.Counter(label[i] for i in ids if group[i] == largest).items())},
        "by_source_class": dict(sorted(collections.Counter(r["source_class"] for r in records if group[r["record_id"]] == largest).items())),
        "partitions": sorted({partition[i] for i in ids if group[i] == largest}),
    }

    zero_crossing = all(checks[k]["train_test"] == 0 and checks[k]["inner_fold"] == 0 and checks[k]["different_group"] == 0 for k in ("overlap", "hamming", "alignment"))
    required = ["state_lists_manifest", "output_hashes", "hits_hash", "unique_ids", "window_and_alphabet",
                "ledger_partition_of_canonical", "length_rule_matches_canonical_flag", "loci_match_build"]
    required += ["equivalent_to_v3"] if "equivalent_to_v3" in checks else ["released_split_matches_canonical"]
    if "declared_exclusions_match_list" in checks:
        required.append("declared_exclusions_match_list")
    if audit.get("require_components_match_groups"):
        required.append("components_match_groups")
    passed = (
        all(checks[k] is True for k in required)
        and checks["provenance_errors"] == 0
        and checks["forward_identities"] == 0
        and checks["records_without_locus"] == 0
        and zero_crossing
        and checks["groups_split"] == 0
        and checks["largest_group_fraction"] <= thresholds["max_component_fraction"]
        and checks["alignment_max_hits_per_query"] < thresholds["max_seqs"]
        and checks["inner_folds"] == thresholds["inner_folds"]
        and checks["inner_folds_with_both_labels"] == thresholds["inner_folds"]
    )
    return {"passed": passed, "records": len(ids), "checks": checks}


def _recount_v2(recount: dict, build: dict) -> dict:
    _pin(recount["records"], recount["records_sha256"])
    rows = _plain(Path(recount["records"]))
    entry = next(d for d in build["datasets"] if d["dataset_id"] == recount["dataset_id"])
    contigs = read_fasta(Path(entry["assembly"]["genome_fasta"]))
    index = LocusIndex(contigs)
    loci = {r["record_id"]: index.loci(r["sequence"]) for r in rows}
    multi = {i for i, found in loci.items() if len(found) > 1}
    pairs = overlapping_pairs(loci, entry["window_nt"])
    partition = {r["record_id"]: r["partition"] for r in rows}
    group = {r["record_id"]: r["group"] for r in rows}
    return {
        "records": len(rows),
        "multi_locus_records": len(multi),
        "all_pairs": crossing_counts(pairs, partition, group),
        "multi_locus_pairs": crossing_counts([p for p in pairs if p[0] in multi or p[1] in multi], partition, group),
    }


def _pin(path, expected: str) -> None:
    if sha256_file(Path(path)) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _plain(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _code_identity() -> dict:
    """Git commit and cleanliness inside a work tree; outside one (a host snapshot), None, plus the code hashes."""

    inside = _git("rev-parse", "--is-inside-work-tree") == "true"
    return {
        "code_commit": _git("rev-parse", "HEAD") if inside else None,
        "code_clean": _git("status", "--porcelain") == "" if inside else None,
        "code_sha256": {
            path: sha256_file(Path(path))
            for path in ("scripts/audit_grouped_build_v3.py", "src/capsprom/data/build_audit.py")
            if Path(path).exists()
        },
    }


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout.strip()
    except FileNotFoundError:
        return ""


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


if __name__ == "__main__":
    main()
