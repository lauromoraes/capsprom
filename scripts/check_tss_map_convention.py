"""Coordinate convention of the E9 v4 TSS maps, from the maps and assemblies only.

For every map of every dataset in ``configs/prokaryotic_eligibility_audit_v4.yaml``,
reads the base at each map TSS and at offsets -3..+3 on the TSS strand, and reports the
purine (A/G) fraction per offset. Bacterial TSSs start mostly on a purine, so the offset
with the highest purine fraction indicates the map's convention. Reads no record,
partition, or model output. RegulonDB maps are read on this machine only; only
aggregate fractions are written.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import yaml
from audit_tss_verification import _genome, _load_map  # same directory

from capsprom.state import write_json_atomic

OFFSETS = range(-3, 4)
COMPLEMENT = str.maketrans("ACGTN", "TGCAN")


def purine_profile(genome: dict[str, str], tss: list[tuple[str, int, str]]) -> dict[str, float]:
    counts = {k: [0, 0] for k in OFFSETS}
    for contig, pos, strand in tss:
        seq = genome.get(contig)
        if seq is None:
            continue
        for k in OFFSETS:
            p = pos + k if strand == "+" else pos - k
            if 0 <= p < len(seq):
                base = seq[p].upper() if strand == "+" else seq[p].upper().translate(COMPLEMENT)
                counts[k][0] += base in "AG"
                counts[k][1] += base in "ACGT"
    return {str(k): round(a / n, 4) if n else None for k, (a, n) in counts.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/prokaryotic_eligibility_audit_v4.yaml"))
    parser.add_argument("--output", type=Path, default=Path("outputs/reports/tss_map_convention_v1.json"))
    args = parser.parse_args()
    e9 = yaml.safe_load(args.config.read_text(encoding="utf-8"))["e9"]
    report = {}
    for dataset in e9["datasets"]:
        if not dataset.get("maps"):
            continue
        genome = _genome(dataset)
        for map_id in dataset["maps"]:
            tss, _ = _load_map(e9, map_id, genome)
            profile = purine_profile(genome, tss)
            best = max((v, int(k)) for k, v in profile.items() if v is not None)[1]
            report[f"{dataset['collection_id']}::{map_id}"] = {"tss": len(tss), "purine_by_offset": profile, "peak_offset": best}
            print(dataset["collection_id"], map_id, len(tss), "peak", best, profile)
    write_json_atomic(args.output, report)


if __name__ == "__main__":
    main()
