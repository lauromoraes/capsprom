"""Loci and reconstruction rules of the eukaryotic grouped build v4 and reconstructed build v1.

Loci (homology grouping v3): every exact stage-B2 locus of mapping v5 plus
every accepted stage-B3 locus. Reconstruction (owner decisions DG1 and DG2,
R-116): a record with an exact locus keeps its sequence (identical by
definition); a record with exactly one accepted B3 locus takes the reference
window at that locus and strand; every other record is excluded with a reason.
"""

from __future__ import annotations

import collections
import csv
import gzip
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

from .loading import sha256_file

ACCEPTED_B3 = ("exact", "iupac_compatible", "divergent")
Locus = tuple[str, int, int, str]


@dataclass(frozen=True)
class Reconstruction:
    record_id: str
    outcome: str  # identical, changed, or excluded
    reason: str  # admission or exclusion rule
    sequence: str = ""
    locus: Locus | None = None
    differences: int = 0


def build_loci(
    record_ids: Iterable[str],
    exact_rows: Iterable[Mapping[str, str]],
    b3_rows: Iterable[Mapping[str, str]],
) -> dict[str, list[Locus]]:
    """Exact B2 loci (mapping-v5 loci table) plus accepted B3 loci, per record."""

    wanted = set(record_ids)
    loci: dict[str, set[Locus]] = collections.defaultdict(set)
    for row in exact_rows:
        if row["record_id"] in wanted and row["match_class"] == "exact":
            loci[row["record_id"]].add((row["contig_accession"], int(row["start"]), int(row["end"]), row["strand"]))
    for row in b3_rows:
        if row["record_id"] in wanted and row["match_class"] in ACCEPTED_B3:
            loci[row["record_id"]].add((row["contig"], int(row["start"]), int(row["end"]), row["strand"]))
    return {record_id: sorted(loci.get(record_id, ())) for record_id in sorted(wanted)}


def reconstruct(
    record_id: str,
    sequence: str,
    v5_status: str,
    exact_loci: list[Locus],
    b3_status: str | None,
    b3_loci: list[Locus],
    fetch,
) -> Reconstruction:
    """Apply DG2 to one strict-DNA record; ``fetch(contig, start, end, reverse)`` reads the reference."""

    if exact_loci:
        return Reconstruction(record_id, "identical", "exact_b2_locus", sequence, exact_loci[0], 0)
    if v5_status != "unmapped":
        return Reconstruction(record_id, "excluded", f"v5_status_{v5_status}_without_exact_locus")
    if b3_status is None or b3_status == "unmapped":
        return Reconstruction(record_id, "excluded", "unmapped_after_b3")
    if b3_status == "ambiguous" or len(b3_loci) != 1:
        return Reconstruction(record_id, "excluded", "b3_multiple_or_truncated")
    contig, start, end, strand = b3_loci[0]
    if end - start != len(sequence):
        return Reconstruction(record_id, "excluded", "b3_locus_span_differs_from_window")
    window = fetch(contig, start, end, strand == "-").upper()
    if set(window) - set("ACGT"):
        return Reconstruction(record_id, "excluded", "reference_window_not_acgt")
    differences = sum(a != b for a, b in zip(window, sequence))
    return Reconstruction(record_id, "changed", "single_accepted_b3_locus", window, b3_loci[0], differences)


def coordinate_tables(config: dict, collection_id: str, reference_file: str) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """Hash-checked mapping-v5 records and loci and B3 records and loci for one collection."""

    mapping_path, b3_path = Path(config["inputs"]["mapping_manifest"]), Path(config["inputs"]["b3_manifest"])
    shard = json.loads(mapping_path.read_text(encoding="utf-8"))["shards"][collection_id]
    stem = Path(reference_file).stem
    b3 = json.loads(b3_path.read_text(encoding="utf-8"))["shards"][stem]
    tables = []
    for path, expected in (
        (mapping_path.parent / "records" / f"{collection_id}.csv.gz", shard["records_sha256"]),
        (mapping_path.parent / "loci" / f"{collection_id}.csv.gz", shard["loci_sha256"]),
        (b3_path.parent / f"records_{stem}.csv.gz", b3["records_sha256"]),
        (b3_path.parent / f"loci_{stem}.csv.gz", b3["loci_sha256"]),
    ):
        if sha256_file(path) != expected:
            raise ValueError(f"coordinate table hash mismatch: {path}")
        tables.append(_gz(path))
    v5_records, v5_loci, b3_records, b3_loci = tables
    b3_ids = {r["record_id"] for r in b3_records if r["collection_id"] == collection_id}
    return v5_records, v5_loci, [r for r in b3_records if r["record_id"] in b3_ids], [r for r in b3_loci if r["record_id"] in b3_ids]


def _gz(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
