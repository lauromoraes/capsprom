"""Cross-dataset neighbour exclusion (``specs/cross_dataset_neighbor_exclusion.md``).

Design-stage interface.  For each evaluated dataset D, the exclusion set E(D)
holds the records of other datasets linked to any record of D by exact or
reverse-complement identity, an exact Hamming distance of at most
``floor(0.20 * L)`` on either strand, or an MMseqs2 hit above the identity and
coverage thresholds, plus every record of a dataset that shares a source pool
with D.  Edges are label-blind.  Nothing here runs a search; the MMseqs2 hit
table comes from ``homology_grouping.run_mmseqs_search`` on the pooled records.

Version 2 (``specs/cross_dataset_neighbor_exclusion_v2.md``) leaves out the dependency
cluster C of a target: ``ClusterRecord`` carries both identities of each dataset,
``cluster_exclusion_ledger`` builds E(C) from every record of C, ``pretraining_pool`` gives
pool(C), and ``residual_test_neighbours`` feeds the rule (ii) audit. The v1 functions stay as
the record of the first design.
"""

from __future__ import annotations

import collections
import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from .graphpro_reconstruction import reverse_complement
from .homology_grouping import HIT_COLUMNS, GroupingRecord, SearchSettings, _edge, hamming_edges
from .near_duplicate_audit import hamming_distance

EDGE_TYPES = ("exact_forward", "exact_reverse_complement", "hamming", "alignment", "shared_source_pool")
LEDGER_COLUMNS = (
    "evaluated_dataset", "evaluated_record_id", "evaluated_partition", "evaluated_label",
    "excluded_record_id", "source_dataset", "source_partition", "excluded_label",
    "edge_types", "identity", "coverage", "hamming_distance", "same_label",
)
TEST_PARTITION = "test"


@dataclass(frozen=True)
class DatasetRecord:
    """One record of one dataset; ``global_id`` is unique across datasets."""

    dataset_id: str
    record_id: str
    sequence: str
    label: int
    partition: str

    @property
    def global_id(self) -> str:
        return f"{self.dataset_id}:{self.record_id}"


@dataclass(frozen=True)
class CrossDatasetEdge:
    left: str
    right: str
    edge_types: frozenset[str]
    identity: float | None = None
    coverage: float | None = None
    hamming_distance: int | None = None


def alignment_hit_metrics(hits: Path, settings: SearchSettings) -> dict[tuple[str, str], tuple[float, float]]:
    """Best (identity, coverage) per pair above threshold; same rules as ``alignment_edges``."""

    best: dict[tuple[str, str], tuple[float, float]] = {}
    per_query: collections.Counter[str] = collections.Counter()
    for line in Path(hits).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = dict(zip(HIT_COLUMNS, line.split("\t"), strict=True))
        per_query[row["query"]] += 1
        if row["query"] == row["target"]:
            continue
        query_cover = (abs(int(row["qend"]) - int(row["qstart"])) + 1) / int(row["qlen"])
        target_cover = (abs(int(row["tend"]) - int(row["tstart"])) + 1) / int(row["tlen"])
        identity, coverage = float(row["fident"]), min(query_cover, target_cover)
        if identity >= settings.min_seq_id and coverage >= settings.coverage:
            pair = _edge(row["query"], row["target"])
            best[pair] = max(best.get(pair, (identity, coverage)), (identity, coverage))
    saturated = [query for query, count in per_query.items() if count >= settings.max_seqs]
    if saturated:
        raise RuntimeError(f"{len(saturated)} queries reached max_seqs; edges may be missing")
    return best


def cross_dataset_edges(
    records: Sequence[DatasetRecord | ClusterRecord],
    alignment: Mapping[tuple[str, str], tuple[float, float]],
    hamming_fraction: float = 0.20,
    hamming_pairs: Iterable[tuple[str, str]] | None = None,
) -> dict[tuple[str, str], CrossDatasetEdge]:
    """Union exact, Hamming, and alignment edges between records of different datasets.

    ``hamming_pairs`` takes precomputed Hamming edges (for example from the GPU kernel of
    ``gpu_hamming``) instead of the CPU index; pairs within one dataset are dropped either way.
    """

    by_id = {record.global_id: record for record in records}
    if len(by_id) != len(records):
        raise ValueError("global record identifiers must be unique")
    types: dict[tuple[str, str], set[str]] = collections.defaultdict(set)

    forward: dict[str, list[str]] = collections.defaultdict(list)
    for record in records:
        forward[record.sequence].append(record.global_id)
    for record in records:
        for other in forward.get(record.sequence, ()):
            if other != record.global_id:
                types[_edge(record.global_id, other)].add("exact_forward")
        for other in forward.get(reverse_complement(record.sequence), ()):
            if other != record.global_id:
                types[_edge(record.global_id, other)].add("exact_reverse_complement")

    if hamming_pairs is None:
        grouping_records = [GroupingRecord(r.global_id, r.sequence, r.label, r.global_id) for r in records]
        hamming_pairs = hamming_edges(grouping_records, hamming_fraction)
    for left, right in hamming_pairs:
        types[_edge(left, right)].add("hamming")
    for pair in alignment:
        types[pair].add("alignment")

    edges = {}
    for pair, kinds in types.items():
        left, right = by_id[pair[0]], by_id[pair[1]]
        if left.dataset_id == right.dataset_id:
            continue
        distance = None
        if len(left.sequence) == len(right.sequence):
            distance = min(
                hamming_distance(left.sequence, right.sequence),
                hamming_distance(reverse_complement(left.sequence), right.sequence),
            )
        identity, coverage = alignment.get(pair, (None, None))
        edges[pair] = CrossDatasetEdge(pair[0], pair[1], frozenset(kinds), identity, coverage, distance)
    return edges


def exclusion_ledger(
    records: Sequence[DatasetRecord],
    edges: Mapping[tuple[str, str], CrossDatasetEdge],
    evaluated_datasets: Iterable[str],
    shared_source_pairs: Iterable[tuple[str, str]] = (),
) -> list[dict[str, object]]:
    """One row per (evaluated record, excluded record) pair, plus shared-source rows."""

    by_id = {record.global_id: record for record in records}
    shared: dict[str, set[str]] = collections.defaultdict(set)
    for left, right in shared_source_pairs:
        shared[left].add(right)
        shared[right].add(left)
    rows = []
    for dataset in sorted(set(evaluated_datasets)):
        for edge in edges.values():
            for inside, outside in ((edge.left, edge.right), (edge.right, edge.left)):
                if by_id[inside].dataset_id == dataset:
                    rows.append(_edge_row(dataset, by_id[inside], by_id[outside], edge))
        for record in records:
            if record.dataset_id in shared[dataset]:
                rows.append(_shared_row(dataset, record))
    rows.sort(key=lambda row: (row["evaluated_dataset"], row["excluded_record_id"], row["evaluated_record_id"]))
    return rows


def exclusion_set(ledger: Iterable[Mapping[str, object]], evaluated_dataset: str) -> set[str]:
    return {str(row["excluded_record_id"]) for row in ledger if row["evaluated_dataset"] == evaluated_dataset}


def training_pool(
    records: Sequence[DatasetRecord], ledger: Iterable[Mapping[str, object]], evaluated_dataset: str
) -> list[str]:
    """Training records of every dataset minus E(D); no test partition ever enters."""

    excluded = exclusion_set(ledger, evaluated_dataset)
    if any(record_id.startswith(f"{evaluated_dataset}:") for record_id in excluded):
        raise RuntimeError(f"exclusion set of {evaluated_dataset} contains its own records")
    return [
        record.global_id
        for record in records
        if record.partition != TEST_PARTITION and record.global_id not in excluded
    ]


def write_ledger(rows: Sequence[Mapping[str, object]], path: Path) -> str:
    """Write the ledger as CSV with LF line ends and return its SHA-256."""

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=LEDGER_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows({key: "" if row[key] is None else row[key] for key in LEDGER_COLUMNS} for row in rows)
    data = buffer.getvalue().encode("ascii")
    Path(path).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


# --- Version 2 (specs/cross_dataset_neighbor_exclusion_v2.md, R-188): cluster-out pretraining pools ---

RECON_IDENTITY = "recon"
LEDGER_COLUMNS_V2 = (
    "evaluated_cluster", "evaluated_dataset", "evaluated_identity", "excluded_identity",
    "evaluated_record_id", "evaluated_partition", "evaluated_label",
    "excluded_record_id", "source_dataset", "source_partition", "excluded_label",
    "edge_types", "identity", "coverage", "hamming_distance", "same_label",
)


@dataclass(frozen=True)
class ClusterRecord:
    """One record of one identity of one dataset, with the dataset's dependency cluster.

    ``global_id`` follows the v2 namespace ``<dataset_id>.<identity>:<record_id>``, so the two
    identities of a dataset never collide.
    """

    dataset_id: str
    identity_name: str
    record_id: str
    sequence: str
    label: int
    partition: str
    cluster_id: str

    @property
    def global_id(self) -> str:
        return f"{self.dataset_id}.{self.identity_name}:{self.record_id}"


def cluster_exclusion_ledger(
    records: Sequence[ClusterRecord],
    edges: Mapping[tuple[str, str], CrossDatasetEdge],
    evaluated_clusters: Iterable[str],
) -> list[dict[str, object]]:
    """One row per (record of C, linked record outside C) pair, for each evaluated cluster C.

    ``edges`` come from ``cross_dataset_edges`` on the pooled records of both identities, which
    already drops pairs within one dataset. Edges between two datasets of the same cluster are not
    exclusions: both leave with C. E(C) uses every record of C, train and test, in both identities.
    """

    by_id = {record.global_id: record for record in records}
    rows = []
    for cluster in sorted(set(evaluated_clusters)):
        for edge in edges.values():
            left, right = by_id[edge.left], by_id[edge.right]
            if (left.cluster_id == cluster) == (right.cluster_id == cluster):
                continue
            inside, outside = (left, right) if left.cluster_id == cluster else (right, left)
            row = _edge_row(inside.dataset_id, inside, outside, edge)
            row.update(evaluated_cluster=cluster, evaluated_identity=inside.identity_name,
                       excluded_identity=outside.identity_name)
            rows.append(row)
    rows.sort(key=lambda row: (row["evaluated_cluster"], row["excluded_record_id"], row["evaluated_record_id"]))
    return rows


def cluster_exclusion_set(ledger: Iterable[Mapping[str, object]], cluster: str) -> set[str]:
    return {str(row["excluded_record_id"]) for row in ledger if row["evaluated_cluster"] == cluster}


def pretraining_pool(
    records: Sequence[ClusterRecord],
    ledger: Iterable[Mapping[str, object]],
    cluster: str,
    donor_datasets: Iterable[str],
) -> list[str]:
    """pool(C): recon train records of the donor datasets outside C, minus E(C), sorted.

    Source negatives (the ``orig-common-v1`` identity), every test partition, and every record
    of C stay out by construction.
    """

    excluded = cluster_exclusion_set(ledger, cluster)
    by_id = {record.global_id: record for record in records}
    if any(by_id[record_id].cluster_id == cluster for record_id in excluded if record_id in by_id):
        raise RuntimeError(f"exclusion set of {cluster} contains its own records")
    donors = set(donor_datasets)
    return sorted(
        record.global_id
        for record in records
        if record.identity_name == RECON_IDENTITY
        and record.partition != TEST_PARTITION
        and record.cluster_id != cluster
        and record.dataset_id in donors
        and record.global_id not in excluded
    )


def pool_sha256(pool: Sequence[str]) -> str:
    """SHA-256 of a pool's sorted identifiers, one per line, recorded with every pretraining run."""

    return hashlib.sha256("".join(f"{record_id}\n" for record_id in sorted(pool)).encode("utf-8")).hexdigest()


def residual_test_neighbours(
    records: Sequence[ClusterRecord],
    edges: Mapping[tuple[str, str], CrossDatasetEdge],
    identity_name: str,
) -> dict[str, set[str]]:
    """Per dataset, its test records of ``identity_name`` linked to a test record of another cluster.

    These are the records the rule (ii) sensitivity drops from each test set (spec §6); nothing is
    retrained and nothing is selected with them.
    """

    by_id = {record.global_id: record for record in records}
    out: dict[str, set[str]] = collections.defaultdict(set)
    for edge in edges.values():
        left, right = by_id[edge.left], by_id[edge.right]
        if left.cluster_id == right.cluster_id:
            continue
        if left.identity_name != identity_name or right.identity_name != identity_name:
            continue
        if left.partition == TEST_PARTITION and right.partition == TEST_PARTITION:
            out[left.dataset_id].add(left.global_id)
            out[right.dataset_id].add(right.global_id)
    return dict(out)


def write_cluster_ledger(rows: Sequence[Mapping[str, object]], path: Path) -> str:
    """Write the v2 ledger as CSV with LF line ends and return its SHA-256."""

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=LEDGER_COLUMNS_V2, lineterminator="\n")
    writer.writeheader()
    writer.writerows({key: "" if row[key] is None else row[key] for key in LEDGER_COLUMNS_V2} for row in rows)
    data = buffer.getvalue().encode("ascii")
    Path(path).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def _edge_row(dataset: str, inside: DatasetRecord, outside: DatasetRecord, edge: CrossDatasetEdge) -> dict:
    return {
        "evaluated_dataset": dataset,
        "evaluated_record_id": inside.global_id,
        "evaluated_partition": inside.partition,
        "evaluated_label": inside.label,
        "excluded_record_id": outside.global_id,
        "source_dataset": outside.dataset_id,
        "source_partition": outside.partition,
        "excluded_label": outside.label,
        "edge_types": "|".join(sorted(edge.edge_types)),
        "identity": edge.identity,
        "coverage": edge.coverage,
        "hamming_distance": edge.hamming_distance,
        "same_label": inside.label == outside.label,
    }


def _shared_row(dataset: str, record: DatasetRecord) -> dict:
    return {
        "evaluated_dataset": dataset,
        "evaluated_record_id": "",
        "evaluated_partition": None,
        "evaluated_label": None,
        "excluded_record_id": record.global_id,
        "source_dataset": record.dataset_id,
        "source_partition": record.partition,
        "excluded_label": record.label,
        "edge_types": "shared_source_pool",
        "identity": None,
        "coverage": None,
        "hamming_distance": None,
        "same_label": None,
    }
