"""Positional base frequencies of the eukaryotic promoter windows, per dataset.

Usage: PYTHONPATH=src python scripts/run_eukaryotic_profile.py --config configs/eda_eligible_scope_v1.yaml
Reads the published (matched reference) builds of the five eukaryotic datasets that
run_eligible_scope_eda.py verifies, promoter windows of the training partitions only, and
writes outputs/eda_eukaryotic_profile_v1/positional_profile.csv with positions counted from
the TSS at 0 (tss_index of the eukaryotic protocol window).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import yaml
from run_eligible_scope_eda import (
    check_build,
    eukaryotic_datasets,
    load_pinned,
    read_csv,
    write_csv,
)

from capsprom.eda import eligible_scope as es
from capsprom.eda import panel_analysis as pa

OUTPUT = Path("outputs/eda_eukaryotic_profile_v1")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    config = yaml.safe_load((args.root / args.config).read_text(encoding="utf-8"))
    protocol = load_pinned(args.root, config["inputs"]["eukaryotic"][0], "protocol")
    tss = protocol["scope"]["window"]["tss_index"]

    rows = []
    datasets = [
        item
        for item in eukaryotic_datasets(args.root, config)
        if item["variant"] == "eukaryotic_published"
    ]
    assert len(datasets) == 5, len(datasets)
    for item in datasets:
        check_build(item["folder"], item["manifest_sha"], item["config_sha"])
        train = [
            row
            for row in read_csv(item["folder"] / "records.csv")
            if row["partition"] != "test" and row["label"] == "1"
        ]
        codes = pa.encode([row["sequence"] for row in train])
        assert codes.shape[1] == protocol["scope"]["window"]["length_nt"]
        frequencies = pa.position_frequencies(codes)
        bits = es.information_content(frequencies)
        for index in range(frequencies.shape[0]):
            rows.append(
                {
                    "dataset_id": item["dataset_id"],
                    "windows": len(train),
                    "position": index - tss,
                    **dict(zip("ACGT", map(float, frequencies[index]))),
                    "information_bits": float(bits[index]),
                }
            )
    assert not np.isnan([row["information_bits"] for row in rows]).any()
    write_csv(args.root / OUTPUT / "positional_profile.csv", rows)
    print(f"wrote {OUTPUT} ({len(datasets)} datasets)")


if __name__ == "__main__":
    main()
