import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from capsprom.data.cross_dataset_exclusion import ClusterRecord, CrossDatasetEdge
from capsprom.data.neighbor_search import build_cluster_ledger, read_pools, residual_dependence_audit

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "configs/cross_dataset_neighbor_exclusion_v3_residual_audit_release_v1.yaml"


def _records():
    out = []
    for d, cluster in (("A", "K1"), ("B", "K2"), ("C", "K3")):
        for identity in ("orig-common-v1", "recon"):
            for i in range(5):
                out.append(ClusterRecord(d, identity, f"{d}{i}", "ACGT" * 20 + "A", i % 2,
                                         "test" if i < 2 else f"train:{i}", cluster))
    return out


def _edge(left, right, kinds, identity=None, hamming=None):
    left, right = sorted((left, right))
    return (left, right), CrossDatasetEdge(left, right, frozenset(kinds), identity, None if identity is None else 0.9, hamming)


def _edges():
    return dict([
        _edge("A.orig-common-v1:A0", "B.orig-common-v1:B1", {"alignment"}, identity=0.85),  # test-test, counted
        _edge("A.orig-common-v1:A1", "B.recon:B1", {"hamming"}, hamming=4),  # identities differ, not counted
        _edge("A.recon:A1", "C.recon:C0", {"alignment", "hamming"}, identity=0.9, hamming=2),  # zero-shot pair
        _edge("B.orig-common-v1:B0", "C.orig-common-v1:C3", {"hamming"}, hamming=5),  # test-train, not counted
    ])


def _table(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def test_audit_reports(tmp_path):
    records, edges = _records(), _edges()
    ledger = build_cluster_ledger(records, edges, ["K1", "K2", "K3"], ["A", "B", "C"], tmp_path / "ledger", {})
    pools = read_pools(tmp_path / "ledger", ledger)
    state = residual_dependence_audit(records, edges, pools, tmp_path / "audit", {"code_commit": "x"})

    pairs = _table(tmp_path / "audit/test_pairs.csv")
    assert [(r["dataset"], r["other_dataset"], r["identity"], r["edge_types"], r["label"], r["other_label"], r["pairs"])
            for r in pairs] == [("A", "B", "orig-common-v1", "alignment", "0", "1", "1"),
                                ("A", "C", "recon", "alignment|hamming", "1", "0", "1")]
    assert (tmp_path / "audit/removed/orig-common-v1.txt").read_text().split() == [
        "A.orig-common-v1:A0", "B.orig-common-v1:B1"]
    assert state["removed"]["recon"]["records"] == 2
    removal = {(r["dataset"], r["identity"]): r for r in _table(tmp_path / "audit/test_removal.csv")}
    assert removal[("A", "orig-common-v1")]["removed_negatives"] == "1"
    assert removal[("A", "orig-common-v1")]["test_negatives"] == "1"
    assert removal[("C", "orig-common-v1")]["removed_positives"] == "0"
    overlap = _table(tmp_path / "audit/pool_overlap.csv")
    assert len(overlap) == 3 and overlap[0]["cluster"] == "K1" and overlap[0]["other_cluster"] == "K2"
    assert int(overlap[0]["shared"]) == len(set(pools["K1"]) & set(pools["K2"]))
    for name, info in state["reports"].items():
        assert hashlib.sha256((tmp_path / "audit" / name).read_bytes()).hexdigest() == info["sha256"]
    assert json.loads((tmp_path / "audit/audit_state.json").read_text())["code_commit"] == "x"


def test_tampered_pool_refused(tmp_path):
    records, edges = _records(), _edges()
    ledger = build_cluster_ledger(records, edges, ["K1"], ["A", "B", "C"], tmp_path, {})
    (tmp_path / "pools/K1.txt").write_text("B.recon:B2\n")
    with pytest.raises(SystemExit, match="differs from the ledger state"):
        read_pools(tmp_path, ledger)


def test_release_pins_the_contract_search_and_ledger():
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    assert hashlib.sha256((ROOT / release["contract"]).read_bytes()).hexdigest() == release["contract_sha256"]
    copy = ROOT / release["ledger"]["state_copy"]
    assert hashlib.sha256(copy.read_bytes()).hexdigest() == release["ledger"]["state_sha256"]
    assert json.loads(copy.read_text(encoding="utf-8"))["records_sha256"] == release["search"]["records_sha256"]
    gates = release["gates"]
    assert gates["pretraining_enabled"] is False and gates["test_evaluation_enabled"] is False
    assert release["audit"]["used_for_selection"] is False


def test_script_refuses_a_closed_gate(tmp_path):
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    release["gates"]["residual_audit_enabled"] = False
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump(release), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    result = subprocess.run([sys.executable, str(ROOT / "scripts/run_cross_dataset_residual_audit.py"),
                             "--release", str(path)], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "residual_audit_enabled" in result.stderr


def test_pools_round_trip_record_ids_with_spaces(tmp_path):
    records = [r if r.record_id != "B2" else ClusterRecord("B", "recon", "B 2 x", r.sequence, r.label, r.partition, "K2")
               for r in _records()]
    ledger = build_cluster_ledger(records, {}, ["K1"], ["A", "B", "C"], tmp_path, {})
    pools = read_pools(tmp_path, ledger)
    assert "B.recon:B 2 x" in pools["K1"] and len(pools["K1"]) == ledger["clusters"]["K1"]["pool"]["records"]
