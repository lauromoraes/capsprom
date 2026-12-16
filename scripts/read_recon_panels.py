"""Read the orig-common-v1 -> recon drop of literature-trained models (configs/recon_panel_reading_v1.yaml).

Reads returned row predictions only (strategy A): for each model, an `orig` and a `recon` test
folder holding predictions/<dataset>/<file>. G3, G2a and G1 files are seed-<s>-A.csv; G0 files are
<family>-seed-<s>.csv, read for each dataset's best member of the G0 grid report. Descriptive;
no p-value, nothing selected.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from capsprom.confirmatory_contrasts import dataset_clusters
from capsprom.recon_test import readout
from capsprom.state import write_json_atomic

SEEDS = (13, 29, 42, 71, 101, 137, 173, 211, 251, 293)


def _pairs(orig: Path, recon: Path, datasets: list[str], name) -> dict:
    out = {}
    for d in datasets:
        seeds = {}
        for s in SEEDS:
            f = name(d, s)
            if f is not None and (orig / "predictions" / d / f).exists():
                seeds[s] = (orig / "predictions" / d / f, recon / "predictions" / d / f)
        if seeds:
            out[d] = seeds
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--g3", nargs=2, type=Path, metavar=("ORIG_TEST", "RECON_TEST"))
    p.add_argument("--g2a", nargs=2, type=Path, metavar=("ORIG_TEST", "RECON_TEST"))
    p.add_argument("--g1", nargs=2, type=Path, action="append", default=[], metavar=("ORIG_TEST", "RECON_TEST"),
                   help="repeat per G1 contract; later pairs override earlier ones (table2 over usual)")
    p.add_argument("--g0", nargs=2, type=Path, metavar=("ORIG_TEST", "RECON_TEST"))
    p.add_argument("--g0-grid-report", type=Path)
    p.add_argument("--output", type=Path, default=Path("outputs/recon_panel_reading_v1/report.json"))
    p.add_argument("--match-prevalence", action="store_true",
                   help="weight the orig negatives to the recon panel's class ratio, so the MCC drop "
                        "is not read across a change in prevalence")  # fmt: skip
    p.add_argument("--recalibrate-threshold", action="store_true",
                   help="score each panel at the prior-shift threshold instead of the stored 0.5 "
                        "labels, from the panels' class ratios alone")  # fmt: skip
    args = p.parse_args()
    contracts = yaml.safe_load(Path("configs/confirmatory_contrasts_v1.yaml").read_text(encoding="utf-8"))
    clusters, primary = dataset_clusters(contracts, Path("."))
    datasets = list(clusters)
    scopes = {d: "primary" if d in primary else "sensitivity" for d in datasets}
    models = {}
    a_file = lambda d, s: f"seed-{s}-A.csv"  # noqa: E731
    if args.g3:
        models["g3_v3"] = _pairs(*args.g3, datasets, a_file)
    if args.g2a:
        models["g2a"] = _pairs(*args.g2a, datasets, a_file)
    if args.g1:
        g1 = {}
        for pair in args.g1:
            g1.update(_pairs(*pair, datasets, a_file))
        models["g1"] = g1
    if args.g0:
        best = {d: v["best_member"] for d, v in json.loads(args.g0_grid_report.read_text())["locks"].items()}
        g0_file = lambda d, s: f"{best[d]}-seed-{s}.csv" if best[d] == "xgboost" or s == 42 else None  # noqa: E731
        models["g0_best"] = _pairs(*args.g0, datasets, g0_file)
    report = readout(models, clusters, scopes, contracts["uncertainty"], match_prevalence=args.match_prevalence,
                     recalibrate_threshold=args.recalibrate_threshold)  # fmt: skip
    write_json_atomic(args.output, report)
    for model, entry in report["models"].items():
        for key in ("primary_mcc_drop", "primary_auroc_drop"):
            if key in entry:
                print(model, key, json.dumps({k: entry[key][k] for k in ("clusters", "median_effect", "interval")}))


if __name__ == "__main__":
    main()
