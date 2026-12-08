import csv
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom import g0_test, recon_test


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(tmp_path: Path, manifest: bool = True) -> tuple[dict, Path]:
    orig = {"data": {"proposed": {"materialized_dataset_id": "<collection_id>.orig-common-v1"},
                     "established": {"datasets": [{"dataset_id": "d1", "collection_id": "c1"}]}}}
    records = tmp_path / "builds" / "d1.recon-genomic-v3" / "records.csv"
    records.parent.mkdir(parents=True)
    with records.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["record_id", "sequence", "label", "group", "partition", "pair_id", "e9_status"])
        writer.writerow(["p1", "acgt", 1, "g1", "test", "x", "ok"])
        writer.writerow(["p1|genomic-control", "ttaa", 0, "g1", "test", "x", "ok"])
        writer.writerow(["p2", "gggg", 1, "g2", "train:0", "y", "ok"])
    if manifest:
        (records.parent / "build_manifest.json").write_text(json.dumps({"outputs": {"records.csv": _sha(records)}}))
        build_pin = _sha(records.parent / "build_manifest.json")
    else:
        build_pin = "absent"
    recon = {"data": {"established": {"datasets": [
        {"dataset_id": "d1", "identity": "d1.recon-genomic-v3", "build_manifest_sha256": build_pin}]}}}
    for name, body in (("orig.yaml", orig), ("recon.yaml", recon)):
        (tmp_path / name).write_text(yaml.safe_dump(body))
    spec = {"orig_training_contract": "orig.yaml", "orig_training_contract_sha256": _sha(tmp_path / "orig.yaml"),
            "recon_training_contract": "recon.yaml", "recon_training_contract_sha256": _sha(tmp_path / "recon.yaml"),
            "builds_root": "builds"}
    if not manifest:
        spec["records_sha256"] = {"d1.recon-genomic-v3": _sha(records)}
    return spec, records


@pytest.mark.parametrize("manifest", [True, False])
def test_panel_holds_the_test_partition_only(tmp_path: Path, manifest: bool) -> None:
    spec, _ = _fixture(tmp_path, manifest)
    panels = recon_test.write_panels(tmp_path, spec, ("c1.orig-common-v1",), tmp_path / "out")
    path, sha = panels["c1.orig-common-v1"]
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [r["record_id"] for r in rows] == ["p1", "p1|genomic-control"]
    assert [r["negative_family"] for r in rows] == ["positive", "genomic_gc_matched"]
    assert sha == _sha(path)


def test_a_changed_records_file_is_refused(tmp_path: Path) -> None:
    spec, records = _fixture(tmp_path)
    records.write_text(records.read_text() + "p3,cccc,1,g3,test,z,ok\n")
    with pytest.raises(ValueError, match="records hash"):
        recon_test.write_panels(tmp_path, spec, ("c1.orig-common-v1",), tmp_path / "out")


def test_apply_retargets_panels_folder_and_rule_ii(tmp_path: Path) -> None:
    spec, _ = _fixture(tmp_path)
    stage = g0_test.G0TestStage(contract_sha256="c", release_sha256="r", datasets=("c1.orig-common-v1",),
                                scopes={}, final_plan={}, g0_root=tmp_path / "g0", panels={}, features={},
                                uncertainty={}, rule_ii_removed=frozenset({"p1"}), rule_ii_expected={"x": (1, 0)})
    plain = tmp_path / "plain.yaml"
    plain.write_text(yaml.safe_dump({"scope": {}}))
    assert recon_test.apply(stage, tmp_path, plain) is stage
    release = tmp_path / "release.yaml"
    release.write_text(yaml.safe_dump({"scope": {"recon_test": spec}}))
    out = recon_test.apply(stage, tmp_path, release)
    assert out.output_dir == tmp_path / "g0" / "test_recon"
    assert out.rule_ii_removed == frozenset() and out.rule_ii_expected == {}
    assert out.panels["c1.orig-common-v1"][0].parent == out.output_dir / "panels"


def _pred(path: Path, rows: list[tuple[str, int, float]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["record_id", "group", "negative_family", "label", "y_score", "y_pred"])
        writer.writerows((r, "g", "x", y, s, int(s > 0.5)) for r, y, s in rows)
    return path


def test_drop_is_read_on_shared_positives(tmp_path: Path) -> None:
    # orig: perfect, with an extra positive p3 absent from recon; recon: one control scored above 0.5
    orig = _pred(tmp_path / "o.csv", [("p1", 1, 0.9), ("p2", 1, 0.8), ("p3", 1, 0.1), ("n1", 0, 0.2), ("n2", 0, 0.1)])
    recon = _pred(tmp_path / "r.csv", [("p1", 1, 0.9), ("p2", 1, 0.8), ("c1", 0, 0.95), ("c2", 0, 0.1)])
    pair = recon_test.panel_pair(orig, recon)
    assert pair["orig_mcc"] == pytest.approx(1.0) and pair["orig_auroc"] == pytest.approx(1.0)
    assert pair["recon_mcc"] == pytest.approx(0.5774, abs=1e-4) and pair["recon_auroc"] == pytest.approx(0.5)
    unrelated = _pred(tmp_path / "u.csv", [("q1", 1, 0.9), ("c1", 0, 0.1)])
    with pytest.raises(ValueError, match="not orig positives"):
        recon_test.panel_pair(orig, unrelated)
    models = {"m": {"d1": {13: (orig, recon), 29: (orig, recon)}, "d2": {13: (orig, orig)}}}
    report = recon_test.readout(models, {"d1": "c1", "d2": "c2"}, {"d1": "primary", "d2": "primary"},
                                {"confidence": 0.95, "resamples": 50, "seed": 1})
    drop = report["models"]["m"]["primary_mcc_drop"]
    assert drop["clusters"] == 2 and drop["dataset_drops"]["d2"] == 0.0
    assert drop["dataset_drops"]["d1"] == pytest.approx(1 - 0.5774, abs=1e-4)
