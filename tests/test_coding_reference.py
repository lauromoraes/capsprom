"""Coding-fraction reference and coding strata (configs/coding_reference_v1.yaml), on a synthetic dataset."""

import csv
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from capsprom import coding_reference as cr

ROOT = Path(__file__).resolve().parents[1]
DATASET = "ipro-mp-99-toy.orig-common-v1"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _csv(path: Path, header: list[str], rows: list[list]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return _sha(path)


def _manifest(folder: Path, names: list[str]) -> str:
    path = folder / "build_manifest.json"
    path.write_text(json.dumps({"outputs": {n: _sha(folder / n) for n in names}}), encoding="utf-8")
    return _sha(path)


def _toy(tmp_path: Path) -> dict:
    """Promoters intergenic at 0-1000, negatives in a CDS at 100000-200000; recon controls coding too."""

    rng = np.random.default_rng(0)
    (tmp_path / "ann").mkdir()
    with gzip.open(tmp_path / "ann/a.gff.gz", "wt", encoding="utf-8") as handle:
        handle.write("##gff-version 3\nchr\tRefSeq\tCDS\t100001\t300000\t.\t+\t0\tID=c\n")
    records, loci, recon_records, ledger = [], [], [], []
    for i in range(600):
        label, partition = i % 2, ("test" if i < 200 else f"train:{i % 5}")
        seq = "".join(rng.choice(list("ACGT"), 81))
        start = 10 * i if label else 100000 + 100 * i
        rid = f"r{i}"
        records.append([rid, seq, label, str(i // 4), partition])
        loci.append([rid, "chr", start, start + 81])
        if label:
            recon_records.append([rid, seq, 1, str(i // 4), partition])
            control = f"{rid}|genomic-control"
            recon_records.append([control, seq[::-1], 0, str(i // 4), partition])
            ledger.append([rid, control, "chr", 150000 + 81 * i, 150000 + 81 * i + 81])
    orig = tmp_path / "orig"
    _csv(orig / "records.csv", ["record_id", "sequence", "label", "group", "partition"], records)
    _csv(orig / "loci.csv", ["record_id", "contig", "start", "end"], loci)
    _manifest(orig, ["records.csv", "loci.csv"])
    recon = tmp_path / "recon"
    _csv(
        recon / "records.csv",
        ["record_id", "sequence", "label", "group", "partition"],
        recon_records,
    )
    _csv(
        recon / "pair_ledger.csv",
        ["positive_id", "control_id", "contig", "control_start", "control_end"],
        ledger,
    )
    recon_manifest = _manifest(recon, ["records.csv", "pair_ledger.csv"])
    models = {}
    for panel, rows in (("orig", records), ("recon", recon_records)):
        jobs = []
        for strategy in ("A", "C"):
            for seed in (1, 2):
                test = [r for r in rows if r[4] == "test"]
                scores = [min(max(r[2] * 0.7 + rng.normal(0, 0.2), 0), 1) for r in test]
                path = tmp_path / panel / "predictions" / DATASET / f"seed-{seed}-{strategy}.csv"
                digest = _csv(path, ["record_id", "group", "negative_family", "label", "y_score", "y_pred"],
                              [[r[0], r[3], "x", r[2], s, int(s > 0.5)] for r, s in zip(test, scores)])  # fmt: skip
                jobs.append({"dataset": DATASET, "seed": seed, "strategy": strategy, "status": "completed",
                             "predictions_sha256": digest})  # fmt: skip
        plan = tmp_path / panel / "plan_state.json"
        plan.write_text(json.dumps({"jobs": jobs}), encoding="utf-8")
        models[panel] = [{"plan_state": f"{panel}/plan_state.json", "plan_state_sha256": _sha(plan),
                          "predictions": f"{panel}/predictions"}]  # fmt: skip
    entry = {"dataset": DATASET, "analysis_scope": "primary", "orig_build": "orig",
             "orig_records_sha256": _sha(orig / "records.csv"), "recon_build": "recon",
             "recon_build_manifest_sha256": recon_manifest,
             "annotations": [{"path": "ann/a.gff.gz", "sha256": _sha(tmp_path / "ann/a.gff.gz")}]}  # fmt: skip
    return {"models": {"toy_model": models}, "datasets": [entry], "output": "out"}


def test_the_toy_report_separates_coding_negatives(tmp_path, monkeypatch):
    scope = _toy(tmp_path)
    monkeypatch.setattr(cr, "open_protocol", lambda root, s: {"bootstrap_resamples": 50, "resampling_seed": 7,
                                                              "confidence_level": 0.95})  # fmt: skip
    report = cr.run(cr.Stage(tmp_path, "c", "r", scope, tmp_path / "out"))
    orig = report["models"]["toy_model"]["orig"]["datasets"][DATASET]
    assert orig["rows"] == 200
    assert orig["references"]["cds_only"]["coefficient"] < 0  # coding windows are negatives here
    assert orig["panel"]["references"]["cds_only"]["auroc"] == 1.0
    assert orig["intragenic_fraction"] == 0.0
    assert orig["stratum_counts"]["coding"] == {"positives": 0, "negatives": 100}
    assert (
        orig["strata"]["coding"]["counts_only"]
        and orig["positive_side"]["intragenic"]["counts_only"]
    )
    assert set(orig["panel"]["members"]) == {"A", "C"}
    recon = report["models"]["toy_model"]["recon"]["datasets"][DATASET]
    assert recon["rows"] == 200 and recon["stratum_counts"]["coding"]["negatives"] == 100
    assert (tmp_path / "out/covariates/recon" / f"{DATASET}.csv").exists()
    summary = report["models"]["toy_model"]["orig"]["summary"]["primary"]["all"]
    assert summary["with_metrics"] == 1 and summary["cds_only:auroc"] == 1.0


def test_a_changed_prediction_file_stops_the_run(tmp_path, monkeypatch):
    scope = _toy(tmp_path)
    monkeypatch.setattr(cr, "open_protocol", lambda root, s: {"bootstrap_resamples": 10, "resampling_seed": 7,
                                                              "confidence_level": 0.95})  # fmt: skip
    path = tmp_path / "orig/predictions" / DATASET / "seed-1-A.csv"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="differs from its plan state"):
        cr.run(cr.Stage(tmp_path, "c", "r", scope, tmp_path / "out"))


def test_the_g1_table2_entries_own_their_datasets():
    sources = [
        cr.Source(Path("u"), "", Path("u"), ("a", "b")),
        cr.Source(Path("t"), "", Path("t"), ("c",)),
    ]
    assert cr.owner(sources, "c").plan_state == Path("t") and cr.owner(
        sources, "a"
    ).plan_state == Path("u")
    assert cr.prediction_name({"family": "xgboost", "seed": 13}) == (
        "xgboost",
        "xgboost-seed-13.csv",
    )


@pytest.mark.skipif(
    not (ROOT / "outputs/remote_snapshots/g0_local_grid_v2").exists(),
    reason="returned test outputs are local",
)
def test_the_authorized_release_pins_the_contract_and_opens_its_gate_alone():
    contract = ROOT / "configs/coding_reference_v1.yaml"
    release = yaml.safe_load(
        (ROOT / "configs/coding_reference_v1_release_v1.yaml").read_text(encoding="utf-8")
    )
    assert release["scope"]["contract_sha256"] == _sha(contract)
    assert release["release"]["status"] == "authorized"
    assert {k for k, v in release["execution_gates"].items() if v} == {cr.GATE}
    gates = yaml.safe_load(contract.read_text(encoding="utf-8"))["execution_gates"]
    assert {k for k, v in gates.items() if v} == {"owner_contract_approval"}
    assert len(release["scope"]["datasets"]) == 36
    for model in release["scope"]["models"].values():
        for panel in cr.PANELS:
            for source in model[panel]:
                assert _sha(ROOT / source["plan_state"]) == source["plan_state_sha256"]
    stage = cr.open_stage(
        ROOT,
        Path("configs/coding_reference_v1.yaml"),
        ROOT / "configs/coding_reference_v1_release_v1.yaml",
    )
    assert stage.contract_sha256 == _sha(contract)
