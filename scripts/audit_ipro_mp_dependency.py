"""Dependency audit of the iPro-MP datasets (configs/ipro_mp_dependency_audit_v1.yaml).

Pools the records of the 13 eligible prokaryotic datasets (grouped build v3) and the
23 iPro-MP datasets (grouped build v6), train and test together, runs one MMseqs2
all-versus-all search under the homology-grouping-v2 thresholds, drops same-dataset
hits, and adds exact identities on either strand. Per dataset pair it counts the
records with a cross-dataset neighbour, then applies the dependency-v4 rule (a pair
with more than the threshold of such records on either side is joined) on top of the
approved v4 clusters and the a priori joins of R-118. Approved clusters are never
changed: a link between two of them, and a primary-scope collection that lands in an
approved cluster, are reported for the owner. Record IDs reach MMseqs2 as positional
aliases (R-142). Reads no model output; writes counts only.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import shutil
import subprocess
from pathlib import Path

import yaml

from capsprom.data.dependency import cross_dataset_pair_counts, propose_clusters
from capsprom.data.homology_grouping import GroupingRecord, SearchSettings, alignment_edges, run_mmseqs_search
from capsprom.data.loading import sha256_file
from capsprom.state import write_json_atomic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/ipro_mp_dependency_audit_v1.yaml"))
    parser.add_argument("--mmseqs", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=None)
    args = parser.parse_args()
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if not config["execution_gates"]["audit_enabled"]:
        raise SystemExit("audit_enabled is false in the audit config")
    audit = config["audit"]
    for pin in config["pins"]:
        _pin(pin["path"], pin["sha256"])
    started = _now()
    out = Path(audit["output_dir"])
    out.mkdir(parents=True, exist_ok=True)

    dataset_of: dict[str, str] = {}
    label_of: dict[str, int] = {}
    sequence_of: dict[str, str] = {}
    records_per_dataset: dict[str, int] = {}
    for source in config["sources"]:
        for entry in source["datasets"]:
            _pin(entry["records"], entry["sha256"])
            with Path(entry["records"]).open(encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            for row in rows:
                alias = f"s{len(dataset_of)}"
                dataset_of[alias] = entry["dataset_id"]
                label_of[alias] = int(row["label"])
                sequence_of[alias] = row["sequence"]
            records_per_dataset[entry["dataset_id"]] = len(rows)

    protocol = yaml.safe_load(Path(config["search"]["protocol"]).read_text(encoding="utf-8"))
    settings = SearchSettings.from_config(protocol["search"])
    if args.threads:
        settings = SearchSettings(**{**settings.__dict__, "threads": args.threads})
    records = [GroupingRecord(alias, sequence_of[alias], label_of[alias], alias) for alias in dataset_of]
    workdir = out / "mmseqs"
    search = run_mmseqs_search(records, workdir, args.mmseqs, settings)
    shutil.rmtree(workdir / "tmp", ignore_errors=True)
    if search["binary_sha256"] != config["search"]["mmseqs2_binary_sha256"]:
        raise SystemExit("MMseqs2 binary differs from the pinned binary")
    aligned = alignment_edges(Path(search["hits"]), settings)  # raises if a query reaches max_seqs

    counts = cross_dataset_pair_counts(dataset_of, label_of, sequence_of, aligned)
    threshold = config["rule"]["more_than_records"]
    links = sorted(pair for pair, c in counts.items() if max(c["left_records"], c["right_records"]) > threshold)
    v4 = yaml.safe_load(Path(config["rule"]["base_manifest"]).read_text(encoding="utf-8"))
    base = {d["dataset_id"]: d["dependency_cluster_id"] for d in v4["datasets"]}
    new = [e["dataset_id"] for e in config["sources"][1]["datasets"]]
    proposal = propose_clusters(base, new, config["rule"]["a_priori"], links)
    scope = {e["dataset_id"]: e["analysis_scope"] for e in config["sources"][1]["datasets"]}
    # Clusters holding an eligible dataset; a candidate-only cluster (graphpro-v3-campylobacter) is not one.
    approved = {d["dependency_cluster_id"] for d in v4["datasets"] if d.get("status") != "candidate_pending_eligibility"}
    primary_conflicts = sorted(d for d in new if scope[d] == "primary" and proposal["cluster_of"][d] in approved)
    sensitivity_unjoined = sorted(d for d in new if scope[d] == "sensitivity" and proposal["cluster_of"][d] not in approved)

    results = {
        "records_per_dataset": records_per_dataset,
        "records": len(dataset_of),
        "alignment_pairs_all": len(aligned),
        "search": {k: search[k] for k in ("binary_sha256", "version", "command_line", "hits_sha256")} | {"query_ids": "s<index in pooled order>"},
        "pairs": [{"left": left, "right": right, **c} for (left, right), c in sorted(counts.items())],
        "links": [{"left": left, "right": right} for left, right in links],
        "proposed_cluster_of_new": {d: proposal["cluster_of"][d] for d in new},
        "approved_cluster_conflicts": proposal["conflicts"],
        "primary_scope_in_approved_cluster": primary_conflicts,
        "sensitivity_not_in_approved_cluster": sensitivity_unjoined,
        "new_cluster_count": len({proposal["cluster_of"][d] for d in new} - set(base.values())),
        "clusters_of_new_outside_eligible_clusters": len({proposal["cluster_of"][d] for d in new} - approved),
    }
    write_json_atomic(out / "results.json", results)
    write_json_atomic(out / "audit_manifest.json", {
        "config": str(args.config),
        "config_sha256": sha256_file(args.config),
        "started_utc": started,
        "finished_utc": _now(),
        **_code_identity(),
        "results_sha256": sha256_file(out / "results.json"),
    })
    print(json.dumps({k: results[k] for k in ("records", "links", "approved_cluster_conflicts",
                                                "primary_scope_in_approved_cluster", "sensitivity_not_in_approved_cluster",
                                                "new_cluster_count")}, indent=1))


def _pin(path, expected: str) -> None:
    if sha256_file(Path(path)) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _code_identity() -> dict:
    inside = _git("rev-parse", "--is-inside-work-tree") == "true"
    return {
        "code_commit": _git("rev-parse", "HEAD") if inside else None,
        "code_clean": _git("status", "--porcelain") == "" if inside else None,
        "code_sha256": {
            path: sha256_file(Path(path))
            for path in ("scripts/audit_ipro_mp_dependency.py", "src/capsprom/data/dependency.py", "src/capsprom/data/homology_grouping.py")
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
