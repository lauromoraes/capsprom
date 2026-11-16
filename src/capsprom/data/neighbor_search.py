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
reuse it.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path

import numpy as np

from ..state import write_json_atomic
from .cross_dataset_exclusion import ClusterRecord, CrossDatasetEdge, alignment_hit_metrics, cross_dataset_edges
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
