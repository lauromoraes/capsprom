"""Per-positive, per-offset admissibility of the `genomic_offset` panel, before any build.

Step 1 of ``specs/negative_condition_pilot_proposal.md`` section 11, and the check its
section 5 requires before the distance series of question 2 is accepted: for every
single-locus positive, slide the 81-nt window so the TSS leaves the anchor by a fixed
offset in transcription order, and ask whether that one window is admissible under
``specs/negative_control_protocol_v2.md`` section 3.2. Unlike the GC-matched control, the
window is determined by the offset, so there is no candidate set to re-draw and no GC
caliper: a positive either keeps the offset or loses it.

Reads coordinates and assemblies only, through the pinned sources of the capacity
inventory contract (``configs/recon_capacity_inventory_v1.yaml``), whose
``control_generation_enabled`` gate stays shut. Generates no control and writes no
sequence. Partition-blind: it reads no build, partition, or model output.
"""

from __future__ import annotations

import argparse
import collections
from pathlib import Path

import numpy as np
import yaml
from audit_tss_verification import _genome, _load_map, _map, _pin  # same directory
from inventory_recon_capacity import _records  # same directory

from capsprom.data.ecoli_genomic_pilot import admissible_windows
from capsprom.data.loading import sha256_file
from capsprom.data.recon_capacity import DOWNSTREAM, UPSTREAM, WINDOW, classify_positives, domain_window
from capsprom.state import write_json_atomic

DEFAULT_OFFSETS = (150, 300, 1000)


def _mask(contig: str, sequence: str, tss, blocked, radius: int) -> np.ndarray:
    """Boolean mask over window starts, True where the window is admissible."""

    windows = admissible_windows(contig, sequence, tss, radius, blocked, WINDOW)
    mask = np.zeros(len(sequence) - WINDOW + 1, dtype=bool)
    for starts in windows.starts_by_gc.values():
        mask[starts] = True
    return mask


def contig_masks(contig: str, sequence: str, tss, blocked, radius: int) -> dict[str, np.ndarray]:
    """Three nested masks, so a rejected start can be attributed to one rule."""

    return {
        "dna": _mask(contig, sequence, (), (), radius),
        "tss": _mask(contig, sequence, tss, (), radius),
        "all": _mask(contig, sequence, tss, blocked, radius),
    }


def colliding(starts: list[int], window: int = WINDOW) -> int:
    """Windows that overlap at least one other window of the same offset.

    Section 3.2 rejects a control overlapping another selected control, and a fixed
    offset has no redraw, so neighbouring positives under 81 nt apart cannot both keep
    the panel. Counted on coordinates, either strand, as the exclusion is written.
    """

    order = sorted(starts)
    hit = [False] * len(order)
    for i in range(1, len(order)):
        if order[i] - order[i - 1] < window:
            hit[i] = hit[i - 1] = True
    return sum(hit)


def offset_window(tss: int, strand: str, offset: int) -> tuple[int, int]:
    """The window whose anchor sits ``offset`` nt away in transcription order."""

    shifted = tss + offset if strand == "+" else tss - offset
    return domain_window(shifted, strand)


def verdict(masks: dict[str, np.ndarray], start: int, end: int, contig_length: int) -> str:
    if start < 0 or end > contig_length:
        return "outside_contig"
    if not masks["dna"][start]:
        return "invalid_dna"
    if not masks["tss"][start]:
        return "tss_margin"
    if not masks["all"][start]:
        return "native_negative_overlap"
    return "admissible"


BANDS = (100, 350, 1000)


def _summary(values: list[int]) -> dict:
    if not values:
        return {"n": 0}
    array = np.array(sorted(values), dtype=np.int64)
    return {
        "n": int(array.size),
        "median": float(np.median(array)),
        "quartiles": [float(np.percentile(array, 25)), float(np.percentile(array, 75))],
        "range": [int(array[0]), int(array[-1])],
        "downstream_fraction": round(float(np.mean(array > 0)), 4),
        "within_fraction": {str(b): round(float(np.mean(np.abs(array) <= b)), 4) for b in BANDS},
    }


def _edges(start: int, end: int, strand: str, tss: int) -> tuple[int, int]:
    """Signed offsets of an interval's two edges, in the transcription order of ``strand``."""

    if strand == "+":
        return start - tss, end - 1 - tss
    return tss - (end - 1), tss - start


def native_negative_offsets(negatives, exclusion, radius: int) -> dict:
    """Where each native-negative interval sits relative to the nearest positive's TSS.

    Measured on the mapped interval, not on an anchor: only a negative whose record is the
    81-nt window carries the control geometry, and the CDBProm negative record is 100 nt
    with no documented anchor, so an anchor there would be invented. ``near_edge_offset_nt``
    is the 5'-most edge in transcription order, which with ``length_nt`` fixes the interval.

    Two sign conventions, because they answer different questions: ``positive_strand``
    reads the offset in the transcription order of the nearest positive, which is where the
    negative sits relative to the promoter and so is the one the paired-draw hypothesis is
    about; ``own_strand`` reads it in the negative's own annotated orientation, which is a
    question about the genome annotation instead. Coordinates only, partition-blind.
    """

    by_contig: dict[str, list[tuple[int, str]]] = collections.defaultdict(list)
    for contig, tss, strand in exclusion:
        by_contig[contig].append((tss, strand))
    positions = {c: np.array([t for t, _ in sorted(v)], dtype=np.int64) for c, v in by_contig.items()}
    orientations = {c: [s for _, s in sorted(v)] for c, v in by_contig.items()}

    near: dict[str, list[int]] = {"positive_strand": [], "own_strand": []}
    anchors: list[int] = []
    lengths: collections.Counter = collections.Counter()
    agree = unmatched = 0
    for contig, start, end, strand in negatives:
        lengths[end - start] += 1
        if contig not in positions:
            unmatched += 1
            continue
        where = positions[contig]
        middle = (start + end - 1) // 2
        i = int(np.searchsorted(where, middle))
        best = min(
            (j for j in (i - 1, i) if 0 <= j < where.size),
            key=lambda j: (abs(int(where[j]) - middle), int(where[j])),
        )
        tss = int(where[best])
        nearest_strand = orientations[contig][best]
        near["positive_strand"].append(_edges(start, end, nearest_strand, tss)[0])
        near["own_strand"].append(_edges(start, end, strand, tss)[0])
        agree += nearest_strand == strand
        if end - start == WINDOW:
            # Only then is the record the control window itself, so its anchor is the
            # window's own geometry and section 3.2 can be asked of the negative directly.
            anchors.append(_edges(start, end, nearest_strand, tss)[0] + UPSTREAM)
    matched = len(near["positive_strand"])
    anchor_summary = _summary(anchors)
    if anchors:
        # A displaced window spans [d-60, d+20] and must clear +-radius of every positive.
        array = np.array(anchors, dtype=np.int64)
        inside = (array >= -(radius + DOWNSTREAM)) & (array <= radius + UPSTREAM)
        anchor_summary["excluded_span_nt"] = [-(radius + DOWNSTREAM), radius + UPSTREAM]
        anchor_summary["rejected_by_exclusion_fraction"] = round(float(np.mean(inside)), 4)
    return {
        "native_negative_loci": len(negatives),
        "without_positive_on_replicon": unmatched,
        "length_nt": {str(k): v for k, v in sorted(lengths.items())},
        "same_strand_as_nearest_positive": round(agree / matched, 4) if matched else None,
        "near_edge_offset_nt": {k: _summary(v) for k, v in near.items()},
        "window_anchor_offset_nt": anchor_summary,
    }


def dataset_admissibility(genome, single, exclusion, blocked, radius: int, offsets) -> dict:
    """Verdict per positive and per signed offset, aggregated per dataset and per replicon."""

    tss_by_contig: dict[str, list[int]] = {}
    for contig, tss, _ in exclusion:
        if contig in genome and 0 <= tss < len(genome[contig]):
            tss_by_contig.setdefault(contig, []).append(tss)
    blocked_by_contig: dict[str, list[tuple[int, int]]] = {}
    for contig, start, end in blocked:
        blocked_by_contig.setdefault(contig, []).append((start, end))

    signed = [s * d for d in offsets for s in (-1, 1)]
    by_contig: dict[str, list] = collections.defaultdict(list)
    for _, (contig, tss, strand) in single:
        by_contig[contig].append((tss, strand))

    per_offset = {str(d): collections.Counter() for d in signed}
    per_magnitude = {str(d): collections.Counter() for d in offsets}
    # The distance curve is only paired if the same positives survive every offset.
    common = collections.Counter()
    # At a fixed offset there is no redraw, so two positives under 81 nt apart collide.
    # Two quantities, never one: `among_admissible` is the cost of the collision rule and
    # is disjoint from the margin attrition; `any_window` is neighbour density and is not.
    collisions = {k: collections.Counter({str(d): 0 for d in signed}) for k in ("among_admissible", "any_window")}
    replicons: dict[str, dict] = {}
    for contig, positives in sorted(by_contig.items()):
        if contig not in genome or len(genome[contig]) < WINDOW:
            for tss, strand in positives:
                for d in signed:
                    per_offset[str(d)]["outside_contig"] += 1
                for d in offsets:
                    per_magnitude[str(d)]["neither_side"] += 1
                common["none"] += 1
            continue
        sequence = genome[contig]
        masks = contig_masks(contig, sequence, tss_by_contig.get(contig, []), blocked_by_contig.get(contig, []), radius)
        local = {str(d): collections.Counter() for d in signed}
        all_starts: dict[int, list[int]] = {d: [] for d in signed}
        admissible_starts: dict[int, list[int]] = {d: [] for d in signed}
        for tss, strand in positives:
            keep: dict[int, bool] = {}
            for d in signed:
                start, end = offset_window(tss, strand, d)
                reason = verdict(masks, start, end, len(sequence))
                local[str(d)][reason] += 1
                per_offset[str(d)][reason] += 1
                keep[d] = reason == "admissible"
                all_starts[d].append(start)
                if keep[d]:
                    admissible_starts[d].append(start)
            usable, paired = True, True
            for d in offsets:
                both = keep[d] and keep[-d]
                one = keep[d] or keep[-d]
                per_magnitude[str(d)]["both_sides" if both else "one_side" if one else "neither_side"] += 1
                usable, paired = usable and one, paired and both
            common["usable_at_every_offset" if usable else "none"] += 1
            if paired:
                common["both_sides_at_every_offset"] += 1
        local_collisions = {
            "among_admissible": {str(d): colliding(v) for d, v in admissible_starts.items()},
            "any_window": {str(d): colliding(v) for d, v in all_starts.items()},
        }
        for kind, counts in local_collisions.items():
            for d, n in counts.items():
                collisions[kind][d] += n
        replicons[contig] = {
            "length": len(sequence),
            "positives": len(positives),
            "admissible_starts": int(masks["all"].sum()),
            "per_offset": {d: dict(c) for d, c in local.items()},
            "collisions": local_collisions,
        }

    positives = sum(r["positives"] for r in replicons.values())
    return {
        "single_locus_positives_on_assembly": positives,
        "offsets_nt": list(offsets),
        "per_offset": {d: dict(c) for d, c in per_offset.items()},
        "per_magnitude": {d: dict(c) for d, c in per_magnitude.items()},
        "admissible_fraction_per_offset": {
            d: round(c["admissible"] / positives, 4) if positives else None for d, c in per_offset.items()
        },
        "usable_fraction_per_magnitude": {
            d: round((c["both_sides"] + c["one_side"]) / positives, 4) if positives else None
            for d, c in per_magnitude.items()
        },
        "collisions": {k: dict(v) for k, v in collisions.items()},
        "common_subset": {
            "usable_at_every_offset": common["usable_at_every_offset"],
            "both_sides_at_every_offset": common["both_sides_at_every_offset"],
            "usable_fraction": round(common["usable_at_every_offset"] / positives, 4) if positives else None,
        },
        "replicons": replicons,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/recon_capacity_inventory_v1.yaml"))
    parser.add_argument("--collection", action="append", required=True, help="collection ids to measure")
    parser.add_argument("--offset", action="append", type=int, help=f"offset magnitudes, default {DEFAULT_OFFSETS}")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/reports/genomic_offset_admissibility_v1"))
    args = parser.parse_args()
    offsets = tuple(sorted(args.offset or DEFAULT_OFFSETS))

    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if config["execution_gates"].get("control_generation_enabled"):
        raise SystemExit("control generation wrongly open")
    source = config["sources"]
    _pin(source["e9_config"], source["e9_config_sha256"])
    e9 = yaml.safe_load(Path(source["e9_config"]).read_text(encoding="utf-8"))["e9"]
    radius = config["rules"]["exclusion_radius_nt"]
    config_sha = sha256_file(args.config)
    out = args.output_dir / "datasets"
    out.mkdir(parents=True, exist_ok=True)

    datasets = e9["datasets"]
    anchors: dict[str, dict] = {}
    by_assembly: dict[str, list[str]] = collections.defaultdict(list)
    for dataset in datasets:
        collection = dataset["collection_id"]
        crop = e9["crops_under_test"][dataset["crop"]]
        positives, negatives = _records(dataset, crop, negative_strand=True)
        anchors[collection] = {
            "positives": classify_positives(positives, crop["tss_index"]),
            "negatives": negatives,
        }
        by_assembly[dataset["genome_fasta_sha256"]].append(collection)

    wanted = set(args.collection)
    unknown = wanted - {d["collection_id"] for d in datasets}
    if unknown:
        raise SystemExit(f"unknown collections: {sorted(unknown)}")
    for dataset in [d for d in datasets if d["collection_id"] in wanted]:
        collection = dataset["collection_id"]
        genome = _genome(dataset)
        siblings = by_assembly[dataset["genome_fasta_sha256"]]
        exclusion = [a for s in siblings for a in anchors[s]["positives"]["exclusion"]]
        blocked = [(c, s0, e0) for s in siblings for c, s0, e0, _ in anchors[s]["negatives"]]
        map_tss, map_info = [], {}
        for map_id in dataset.get("maps", []):
            tss, info = _load_map(e9, map_id, genome)
            map_tss.extend(tss)
            map_info[map_id] = {"role": info["role"], "tss": len(tss), "kind": _map(e9, map_id)["kind"]}
        own = anchors[collection]["positives"]
        result = dataset_admissibility(
            genome, own["single"], exclusion + map_tss, blocked, radius, offsets
        )
        result["native_negative_placement"] = native_negative_offsets(
            anchors[collection]["negatives"], own["exclusion"], radius
        )
        write_json_atomic(out / f"{collection}.json", {
            "collection_id": collection,
            "config_sha256": config_sha,
            "assembly_sha256": dataset["genome_fasta_sha256"],
            "same_assembly_datasets": siblings,
            "exclusion_radius_nt": radius,
            "positives": {k: len(v) for k, v in own.items() if k != "exclusion"},
            "exclusion_anchors": {"positive_loci_same_assembly": len(exclusion), "map_tss": len(map_tss)},
            "blocked_native_negative_intervals": len(blocked),
            "maps": map_info,
            **result,
        })
        place = result["native_negative_placement"]
        print(collection, result["usable_fraction_per_magnitude"],
              place["length_nt"], place["near_edge_offset_nt"]["positive_strand"].get("median"))


if __name__ == "__main__":
    main()
