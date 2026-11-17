"""Pooled cross-dataset neighbour search of the exclusion v2 design (contract v3, R-214).

Runs once over every record of both identities of the 36 datasets and writes the
cross-dataset edge table that the ledger step reads. Steps persist their state atomically,
so a stopped run resumes:

1. ``alignment``: one MMseqs2 all-versus-all search on positional aliases (R-142), kept as a
   hit table whose SHA-256 the state records;
2. ``hamming``: exact Hamming pairs on either strand from the GPU one-hot kernel, one file
   per row block;
3. ``edges``: exact, Hamming, and alignment edges between different datasets, written as
   CSV with identifiers and measurements only, never sequences.

A state file is bound to the ordered record list; a run over different records refuses to
reuse it. build_cluster_ledger is the next step: it reads the edge table and writes the
exclusion ledger and pool(C) of every evaluated cluster.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path

import numpy as np
import yaml

from ..state import write_json_atomic
from .cross_dataset_exclusion import (
    RECON_IDENTITY,
    ClusterRecord,
    CrossDatasetEdge,
    alignment_hit_metrics,
    cluster_exclusion_ledger,
    cross_dataset_edges,
    pool_sha256,
    pretraining_pool,
    residual_test_neighbours,
    write_cluster_ledger,
)
from .homology_grouping import GroupingRecord, SearchSettings

EDGE_COLUMNS = ("left", "right", "edge_types", "identity", "coverage", "hamming_distance")
AlignFn = Callable[[Sequence[GroupingRecord], Path], dict]
HammingFn = Callable[..., Iterator[tuple[int, int, int, np.ndarray]]]


def read_identity_records(path: Path, dataset_id: str, identity: str, cluster_id: str, expected_sha256: str) -> list[ClusterRecord]:
    """Records of one identity of one dataset, after checking the file against its build manifest."""

    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise SystemExit(f"hash mismatch: {path}")
    rows = csv.DictReader(io.StringIO(data.decode("utf-8")))
    return [ClusterRecord(dataset_id, identity, r["record_id"], r["sequence"].upper(), int(r["label"]), r["partition"],
                          cluster_id) for r in rows]


def records_digest(records: Sequence[ClusterRecord]) -> str:
    """SHA-256 of the ordered identifiers and sequences; binds a state file to its records."""

    digest = hashlib.sha256()
    for record in records:
        digest.update(f"{record.global_id}\t{record.sequence}\n".encode())
    return digest.hexdigest()


def run_pooled_search(
    records: Sequence[ClusterRecord],
    out_dir: Path,
    *,
    align: AlignFn,
    hamming: HammingFn,
    settings: SearchSettings,
    max_distance: int,
    provenance: dict,
    block: int = 4096,
) -> dict:
    """Run or resume the three steps and return the final state."""

    out_dir = Path(out_dir)
    state_path = out_dir / "search_state.json"
    digest = records_digest(records)
    state = _load_state(state_path, digest, provenance)
    aliases = [f"s{i}" for i in range(len(records))]
    ids = [record.global_id for record in records]

    if "alignment" not in state:
        grouping = [GroupingRecord(alias, r.sequence, r.label, alias) for alias, r in zip(aliases, records, strict=True)]
        result = align(grouping, out_dir / "mmseqs")
        state["alignment"] = {k: result[k] for k in ("hits", "hits_sha256", "command_line", "version", "binary_sha256")
                              if k in result}
        write_json_atomic(state_path, state)
    hits = Path(state["alignment"]["hits"])
    if hashlib.sha256(hits.read_bytes()).hexdigest() != state["alignment"]["hits_sha256"]:
        raise SystemExit("the hit table changed since the alignment step")

    blocks_dir = out_dir / "hamming"
    blocks_dir.mkdir(parents=True, exist_ok=True)
    done = set(state.setdefault("hamming_blocks", {}))
    groups = _dataset_index(records)
    start = max((int(b) for b in done), default=-block) + block
    for begin, _end, _rows, pairs in hamming([r.sequence for r in records], groups, max_distance,
                                             block=block, row_start=start):
        path = blocks_dir / f"block-{begin:09d}.npy"
        np.save(path, pairs)
        state["hamming_blocks"][str(begin)] = {"pairs": int(len(pairs)),
                                              "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        write_json_atomic(state_path, state)
    expected = set(range(0, len(records), block))
    if {int(b) for b in state["hamming_blocks"]} != expected:
        raise SystemExit("Hamming blocks are incomplete")

    if "edges" not in state:
        alias_of = dict(zip(aliases, ids, strict=True))
        metrics = {tuple(sorted((alias_of[a], alias_of[b]))): v for (a, b), v in alignment_hit_metrics(hits, settings).items()}
        pairs = []
        for begin, info in sorted(state["hamming_blocks"].items(), key=lambda kv: int(kv[0])):
            path = blocks_dir / f"block-{int(begin):09d}.npy"
            if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
                raise SystemExit(f"{path} changed since it was written")
            pairs.extend((ids[i], ids[j]) for i, j, _ in np.load(path))
        edges = cross_dataset_edges(records, metrics, hamming_pairs=pairs)
        state["edges"] = write_edges(edges, out_dir / "edges.csv")
        write_json_atomic(state_path, state)
    return state


def write_edges(edges: dict[tuple[str, str], CrossDatasetEdge], path: Path) -> dict:
    """Write the edge table atomically (sorted, LF) and return its hash and counts by type."""

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(EDGE_COLUMNS)
    counts: dict[str, int] = {}
    for pair in sorted(edges):
        edge = edges[pair]
        kinds = "|".join(sorted(edge.edge_types))
        counts[kinds] = counts.get(kinds, 0) + 1
        writer.writerow([edge.left, edge.right, kinds, _blank(edge.identity), _blank(edge.coverage),
                         _blank(edge.hamming_distance)])
    data = buffer.getvalue().encode("utf-8")
    temporary = Path(path).with_suffix(".csv.tmp")
    temporary.write_bytes(data)
    temporary.replace(path)
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(), "edges": len(edges),
            "by_type": dict(sorted(counts.items()))}


def read_edges(path: Path) -> dict[tuple[str, str], CrossDatasetEdge]:
    """Inverse of ``write_edges`` for the ledger step."""

    with Path(path).open(encoding="utf-8", newline="") as handle:
        out = {}
        for row in csv.DictReader(handle):
            out[(row["left"], row["right"])] = CrossDatasetEdge(
                row["left"], row["right"], frozenset(row["edge_types"].split("|")),
                float(row["identity"]) if row["identity"] else None,
                float(row["coverage"]) if row["coverage"] else None,
                int(row["hamming_distance"]) if row["hamming_distance"] else None)
    return out


def _dataset_index(records: Iterable[ClusterRecord]) -> list[int]:
    index: dict[str, int] = {}
    return [index.setdefault(record.dataset_id, len(index)) for record in records]


def _load_state(path: Path, digest: str, provenance: dict) -> dict:
    if path.exists():
        state = json.loads(path.read_text(encoding="utf-8"))
        if state.get("records_sha256") != digest:
            raise SystemExit(f"{path} belongs to another record set")
        return state
    state = {"records_sha256": digest, **provenance}
    write_json_atomic(path, state)
    return state


def _blank(value: object) -> object:
    return "" if value is None else value



# --- Inputs of contract v3, shared by the search and the ledger step ---


def load_contract_records(config: dict) -> list[ClusterRecord]:
    """Both identities of every dataset in scope, in scope order, after the pin checks.

    Each build manifest is checked against its eligibility manifest entry and each
    ``records.csv`` against its build manifest. A host holds the two E. coli recon panels as
    ``records.csv`` only (R-198); those are checked against the contract pins instead.
    """

    inputs = config["inputs"]
    for key in ("eligibility_manifest", "dependency_manifest", "homology_grouping"):
        pin_file(inputs[key], inputs[f"{key}_sha256"])
    recon = inputs["recon_builds"]
    pin_file(recon["build"], recon["sha256"])
    eligibility = _load_yaml(inputs["eligibility_manifest"])
    cluster = {d["dataset_id"]: d["dependency_cluster_id"] for d in _load_yaml(inputs["dependency_manifest"])["datasets"]}
    recon_entry = {d["dataset_id"]: d for d in eligibility["datasets"]}
    orig_entry: dict[str, dict] = {}
    for manifest in _supersedes_chain(eligibility):
        for d in manifest.get("datasets", []):
            if "build_manifest_sha256" in d and d.get("identity", "").endswith(".orig-common-v1"):
                orig_entry.setdefault(d["dataset_id"], d)
    orig_root = {}
    for build in inputs["orig_builds"]:
        pin_file(build["build"], build["sha256"])
        spec = _load_yaml(build["build"])
        for d in spec["datasets"]:
            orig_root[d["dataset_id"]] = Path(spec["output_root"]) / d["dataset_id"]
    recon_root = Path(_load_yaml(recon["build"])["build"]["output_root"])
    local_only = config["runner"].get("local_only_recon_records_sha256", {})

    records: list[ClusterRecord] = []
    for entry in config["scope"]["datasets"]:
        dataset = entry["dataset_id"]
        sources = (("orig-common-v1", orig_root[dataset], orig_entry[dataset]),
                   ("recon", recon_root / recon_entry[dataset]["identity"], recon_entry[dataset]))
        for identity, folder, pinned in sources:
            manifest_path = folder / "build_manifest.json"
            if identity == "recon" and dataset in local_only and not manifest_path.exists():
                expected = local_only[dataset]
            else:
                pin_file(manifest_path, pinned["build_manifest_sha256"])
                expected = json.loads(manifest_path.read_text(encoding="utf-8"))["outputs"]["records.csv"]
                if identity == "recon" and dataset in local_only and expected != local_only[dataset]:
                    raise SystemExit(f"{dataset}: the contract pin differs from its build manifest")
            records += read_identity_records(folder / "records.csv", dataset, identity, cluster[dataset], expected)
    return records


def file_sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pin_file(path, expected: str) -> None:
    if file_sha256(path) != expected:
        raise SystemExit(f"hash mismatch: {path}")


def _supersedes_chain(manifest: dict) -> list[dict]:
    chain, current = [], manifest
    while current:
        chain.append(current)
        path = current["manifest"].get("supersedes")
        if not path or "supersedes_sha256" not in current["manifest"]:
            break  # the early manifests carry no pinned predecessor and no orig-common-v1 build hashes
        pin_file(path, current["manifest"]["supersedes_sha256"])
        current = _load_yaml(path)
    return chain


def _load_yaml(path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


# --- Ledger step: E(C) and pool(C) of every evaluated cluster ---


def build_cluster_ledger(
    records: Sequence[ClusterRecord],
    edges: dict[tuple[str, str], CrossDatasetEdge],
    clusters: Sequence[str],
    donors: Sequence[str],
    out_dir: Path,
    provenance: dict,
) -> dict:
    """Write the ledger, one pool file per cluster, and ``ledger_state.json``; return the state.

    The state holds hashes and counts only. It is written last and atomically, so a stopped
    run leaves no state and is run again from the start (the step takes seconds).
    """

    out_dir = Path(out_dir)
    (out_dir / "pools").mkdir(parents=True, exist_ok=True)
    by_id = {record.global_id: record for record in records}
    missing = {i for pair in edges for i in pair} - by_id.keys()
    if missing:
        raise SystemExit(f"{len(missing)} edge endpoints are not among the records")
    unknown = set(clusters) - {record.cluster_id for record in records}
    if unknown:
        raise SystemExit(f"unknown clusters: {sorted(unknown)}")

    ledger = cluster_exclusion_ledger(records, edges, clusters)
    state = {**provenance, "records_sha256": records_digest(records), "records": len(records),
             "ledger": {"path": str(out_dir / "ledger.csv"), "rows": len(ledger),
                        "sha256": write_cluster_ledger(ledger, out_dir / "ledger.csv")},
             "clusters": {}}
    rows_of: dict[str, list[dict]] = {}
    for row in ledger:
        rows_of.setdefault(str(row["evaluated_cluster"]), []).append(row)
    for cluster in sorted(set(clusters)):
        rows = rows_of.get(cluster, [])
        pool = pretraining_pool(records, rows, cluster, donors)
        path = out_dir / "pools" / f"{cluster}.txt"
        temporary = path.with_suffix(".txt.tmp")
        temporary.write_bytes("".join(f"{record_id}\n" for record_id in pool).encode("ascii"))
        temporary.replace(path)
        summary = _pool_summary(records, pool, rows, by_id, cluster, donors)
        summary["sha256"] = pool_sha256(pool)
        state["clusters"][cluster] = {"exclusion": _exclusion_summary(rows, by_id), "pool": summary}
    write_json_atomic(out_dir / "ledger_state.json", state)
    return state


def _exclusion_summary(rows: Sequence[dict], by_id: dict[str, ClusterRecord]) -> dict:
    """Distinct excluded records of one cluster, by identity, source dataset, label, and edge type."""

    kinds: dict[str, set[str]] = {}
    for row in rows:
        kinds.setdefault(str(row["excluded_record_id"]), set()).update(str(row["edge_types"]).split("|"))
    by_identity, by_dataset, by_label, by_type = Counter(), Counter(), Counter(), Counter()
    for record_id, types in kinds.items():
        record = by_id[record_id]
        by_identity[record.identity_name] += 1
        by_dataset[record.dataset_id] += 1
        by_label[str(record.label)] += 1
        by_type.update(types)
    return {"ledger_rows": len(rows), "excluded_records": len(kinds),
            "by_identity": dict(sorted(by_identity.items())), "by_source_dataset": dict(sorted(by_dataset.items())),
            "by_label": dict(sorted(by_label.items())), "records_by_edge_type": dict(sorted(by_type.items()))}


def _pool_summary(records: Sequence[ClusterRecord], pool: Sequence[str], rows: Sequence[dict],
                  by_id: dict[str, ClusterRecord], cluster: str, donors: Sequence[str]) -> dict:
    """Pool size, class balance, iPro-MP share, what E(C) removed, and the twin diagnostic.

    The twin diagnostic counts excluded ``orig-common-v1`` positives whose ``recon`` copy (same
    dataset and record id) is still in the pool. It is reported, not acted on: the contract
    fixes the rule.
    """

    labels = Counter(by_id[record_id].label for record_id in pool)
    ipro = sum(1 for record_id in pool if by_id[record_id].dataset_id.startswith("ipro-mp-"))
    donor_set = set(donors)
    eligible = sum(1 for r in records if r.identity_name == RECON_IDENTITY and r.partition != "test"
                   and r.cluster_id != cluster and r.dataset_id in donor_set)
    pooled = set(pool)
    twins = 0
    for record_id in {str(row["excluded_record_id"]) for row in rows}:
        record = by_id[record_id]
        if record.identity_name != RECON_IDENTITY and record.label == 1 and \
                f"{record.dataset_id}.{RECON_IDENTITY}:{record.record_id}" in pooled:
            twins += 1
    return {"records": len(pool), "positives": labels.get(1, 0), "negatives": labels.get(0, 0),
            "ipro_mp_share": round(ipro / len(pool), 6) if pool else None,
            "eligible_before_exclusion": eligible, "removed_by_exclusion": eligible - len(pool),
            "orig_positive_excluded_recon_twin_pooled": twins}


# --- Residual test-dependence audit (spec section 6, R-182 rule ii) ---

AUDIT_IDENTITIES = ("orig-common-v1", RECON_IDENTITY)  # main test, and zero-shot


def read_pools(ledger_dir: Path, ledger_state: dict) -> dict[str, list[str]]:
    """pool(C) of every cluster of the ledger state, each checked against its recorded hash."""

    pools = {}
    for cluster, info in ledger_state["clusters"].items():
        pool = (Path(ledger_dir) / "pools" / f"{cluster}.txt").read_text(encoding="ascii").splitlines()  # record ids may hold spaces
        if pool_sha256(pool) != info["pool"]["sha256"]:
            raise SystemExit(f"pool of {cluster} differs from the ledger state")
        pools[cluster] = pool
    return pools


def residual_dependence_audit(
    records: Sequence[ClusterRecord],
    edges: dict[tuple[str, str], CrossDatasetEdge],
    pools: dict[str, list[str]],
    out_dir: Path,
    provenance: dict,
) -> dict:
    """Write the two audit reports, the rule (ii) removal lists, and ``audit_state.json``.

    Reports with counts only: ``test_pairs.csv`` (cross-cluster test-to-test neighbour pairs by
    dataset pair, identity, edge types and the two labels), ``test_removal.csv`` (per dataset and
    identity, test records and those rule (ii) drops, by label) and ``pool_overlap.csv``. The
    removal lists ``removed/<identity>.txt`` hold record ids and stay with the outputs. Labels and
    partitions are read; no prediction or test metric exists at this step.
    """

    out_dir = Path(out_dir)
    (out_dir / "removed").mkdir(parents=True, exist_ok=True)
    by_id = {record.global_id: record for record in records}
    missing = {i for pair in edges for i in pair} - by_id.keys()
    if missing:
        raise SystemExit(f"{len(missing)} edge endpoints are not among the records")

    pairs: Counter = Counter()
    for edge in edges.values():
        left, right = by_id[edge.left], by_id[edge.right]
        if left.cluster_id == right.cluster_id or left.identity_name != right.identity_name:
            continue
        if left.partition != "test" or right.partition != "test":
            continue
        a, b = sorted((left, right), key=lambda r: (r.dataset_id, r.global_id))
        pairs[(a.dataset_id, b.dataset_id, a.identity_name, "|".join(sorted(edge.edge_types)), a.label, b.label)] += 1
    state = {**provenance, "records_sha256": records_digest(records), "reports": {}, "removed": {}}
    state["reports"]["test_pairs.csv"] = _write_table(
        out_dir / "test_pairs.csv",
        ("dataset", "other_dataset", "identity", "edge_types", "label", "other_label", "pairs"),
        [(*key, n) for key, n in sorted(pairs.items())])

    tests: Counter = Counter()
    for record in records:
        if record.partition == "test":
            tests[(record.dataset_id, record.identity_name, record.label)] += 1
    removal_rows = []
    for identity in AUDIT_IDENTITIES:
        removed = residual_test_neighbours(records, edges, identity)
        ids = sorted(i for dataset_ids in removed.values() for i in dataset_ids)
        path = out_dir / "removed" / f"{identity}.txt"
        data = "".join(f"{i}\n" for i in ids).encode("ascii")
        path.write_bytes(data)
        state["removed"][identity] = {"records": len(ids), "sha256": hashlib.sha256(data).hexdigest()}
        dropped = Counter((by_id[i].dataset_id, by_id[i].label) for i in ids)
        for dataset in dict.fromkeys(r.dataset_id for r in records):
            row = [dataset, identity]
            for label in (1, 0):
                row += [tests[(dataset, identity, label)], dropped[(dataset, label)]]
            removal_rows.append(row)
    state["reports"]["test_removal.csv"] = _write_table(
        out_dir / "test_removal.csv",
        ("dataset", "identity", "test_positives", "removed_positives", "test_negatives", "removed_negatives"),
        removal_rows)

    sets = {cluster: set(pool) for cluster, pool in pools.items()}
    overlap_rows = []
    clusters = sorted(sets)
    for i, a in enumerate(clusters):
        for b in clusters[i + 1:]:
            shared = len(sets[a] & sets[b])
            union = len(sets[a] | sets[b])
            overlap_rows.append((a, b, len(sets[a]), len(sets[b]), shared, round(shared / union, 6) if union else ""))
    state["reports"]["pool_overlap.csv"] = _write_table(
        out_dir / "pool_overlap.csv", ("cluster", "other_cluster", "pool", "other_pool", "shared", "jaccard"),
        overlap_rows)
    write_json_atomic(out_dir / "audit_state.json", state)
    return state


def _write_table(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> dict:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    count = 0
    for row in rows:
        writer.writerow(row)
        count += 1
    data = buffer.getvalue().encode("utf-8")
    Path(path).write_bytes(data)
    return {"rows": count, "sha256": hashlib.sha256(data).hexdigest()}
