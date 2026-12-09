"""Recurrent discriminative 3-mers of the 36 published eligible prokaryotic datasets (Template C).

Usage: python eligible_scope_recurrent_trimers.py [EDA_DIR]
Input: recurrent_trimers.csv of the eligible-scope EDA (configs/eda_eligible_scope_v1.yaml):
the 25 largest promoter-minus-non-promoter 3-mer frequency differences of each training
partition. Counting and drawing as in recurrent_discriminative_trimers.py.
"""
import sys
from pathlib import Path

import pandas as pd

from recurrent_discriminative_trimers import TOP, draw

DEFAULT = Path(__file__).resolve().parents[3] / "outputs/remote_snapshots/eda_eligible_scope_v1"


def main(data):
    table = pd.read_csv(data / "recurrent_trimers.csv")
    table = table[table.variant == "published"]
    n_datasets = table.identity.nunique()
    assert n_datasets == 36, n_datasets
    stats = table.assign(size=table.difference.abs(), up=table.difference > 0).groupby("kmer").agg(
        count=("size", "size"), mean=("size", "mean"), up=("up", "sum"))
    ranked = stats.sort_values(["count", "mean"], ascending=False).head(TOP)
    draw([(k, int(r.up), int(r["count"] - r.up)) for k, r in ranked.iterrows()], n_datasets, "eligible_scope_recurrent_trimers")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT)
