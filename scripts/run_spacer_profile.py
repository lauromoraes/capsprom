"""Spacer between the -35 and -10 hexamers in the published prokaryotic datasets.

Usage: PYTHONPATH=src python scripts/run_spacer_profile.py --config configs/eda_eligible_scope_v1.yaml
Reads the same verified builds as run_eligible_scope_eda.py, training partitions only, and
writes outputs/eda_spacer_profile_v1/spacer_counts.csv: per dataset and label, the number of
windows per spacer length, spacer -1 meaning no qualifying pair or a tie between spacers.
Method fixed before any result was read (thesis review, 2026-12-11): -10 TATAAT with at most one
mismatch inside the -10 search window of the contract, -35 TTGACA with at most two mismatches,
spacers 12 to 22 bp; non-promoter windows give the chance baseline.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import numpy as np
import yaml
from run_eligible_scope_eda import check_build, published_datasets, read_csv, write_csv

from capsprom.eda import eligible_scope as es
from capsprom.eda import panel_analysis as pa

SPACERS = (12, 22)
MAX_MISMATCHES = (1, 2)
OUTPUT = Path("outputs/eda_spacer_profile_v1")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    config = yaml.safe_load((args.root / args.config).read_text(encoding="utf-8"))
    offset = -config["positional_profile"]["coordinates"][0]
    lo, hi = (
        value + offset
        for value in config["positional_profile"]["motifs"]["minus_10"]["coordinates"]
    )

    rows = []
    datasets = published_datasets(args.root, config)
    assert len(datasets) == 36, len(datasets)
    for item in datasets:
        check_build(item["folder"], item["manifest_sha"], item["config_sha"])
        train = [
            row for row in read_csv(item["folder"] / "records.csv") if row["partition"] != "test"
        ]
        labels = np.array([int(row["label"]) for row in train])
        lengths = es.spacer_lengths(
            pa.encode([row["sequence"] for row in train]), (lo, hi), SPACERS, MAX_MISMATCHES
        )
        for label in (1, 0):
            counts = Counter(lengths[labels == label].tolist())
            for spacer in [-1, *range(SPACERS[0], SPACERS[1] + 1)]:
                rows.append(
                    {
                        "identity": item["identity"],
                        "dataset_id": item["dataset_id"],
                        "source": item["dataset_id"].split("-")[0],
                        "label": label,
                        "spacer": spacer,
                        "windows": counts.get(spacer, 0),
                    }
                )
    write_csv(args.root / OUTPUT / "spacer_counts.csv", rows)
    print(f"wrote {OUTPUT} ({len(datasets)} datasets)")


if __name__ == "__main__":
    main()
