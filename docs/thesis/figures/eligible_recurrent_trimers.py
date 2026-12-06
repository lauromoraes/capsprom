"""Recurrent discriminative 3-mers of the bacterial CDBProm and CNNProm datasets (Template C).

Usage: python eligible_recurrent_trimers.py [TOP_KMER_DIFFERENCES_CSV]
Same input and counting as recurrent_discriminative_trimers.py, restricted to the
13 prokaryotic CDBProm and CNNProm datasets, which are also in the eligible scope.
GraphPro (strand-confounded classes) and the cropped eukaryotic windows are left out.
"""
import sys

from recurrent_discriminative_trimers import DEFAULT, draw, recurrent_trimers


def eligible(row):
    return row["domain"] == "prokaryotic" and row["study"] in {"cdbprom", "cnnprom"}


if __name__ == "__main__":
    rows, n_datasets = recurrent_trimers(sys.argv[1] if len(sys.argv) > 1 else DEFAULT, eligible)
    assert n_datasets == 13, n_datasets
    draw(rows, n_datasets, "eligible_recurrent_trimers")
