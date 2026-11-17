import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from capsprom.data.cross_dataset_exclusion import ClusterRecord, CrossDatasetEdge, pool_sha256
from capsprom.data.neighbor_search import build_cluster_ledger

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "configs/cross_dataset_neighbor_exclusion_v3_ledger_release_v1.yaml"


def _records():
    out = []
    for d, cluster in (("A", "K1"), ("B", "K2"), ("C", "K3")):
        for identity in ("orig-common-v1", "recon"):
            for i in range(5):
                out.append(ClusterRecord(d, identity, f"{d}{i}", "ACGT" * 20 + "A", i % 2,
                                         "test" if i == 0 else f"train:{i % 5}", cluster))
    return out


def _edge(left, right, kinds, identity=None, hamming=None):
    left, right = sorted((left, right))
    return (left, right), CrossDatasetEdge(left, right, frozenset(kinds), identity, None if identity is None else 0.9, hamming)


def _edges():
    return dict([
        _edge("A.orig-common-v1:A1", "B.recon:B1", {"alignment"}, identity=0.85),
        _edge("A.recon:A2", "B.orig-common-v1:B3", {"hamming"}, hamming=7),  # an orig positive; its recon twin stays
        _edge("B.recon:B2", "C.recon:C2", {"alignment", "hamming"}, identity=0.9, hamming=3),
    ])


def test_ledger_and_pools(tmp_path):
    records = _records()
    state = build_cluster_ledger(records, _edges(), ["K1", "K2"], ["A", "B", "C"], tmp_path, {"code_commit": "x"})

    ledger = (tmp_path / "ledger.csv").read_bytes()
    assert hashlib.sha256(ledger).hexdigest() == state["ledger"]["sha256"]
    assert state["ledger"]["rows"] == 2 + 3  # K1: two rows; K2: all three edges cross K2
    k1 = state["clusters"]["K1"]
    assert k1["exclusion"]["excluded_records"] == 2
    assert k1["exclusion"]["by_identity"] == {"orig-common-v1": 1, "recon": 1}
    pool = (tmp_path / "pools" / "K1.txt").read_text().split()
    assert pool_sha256(pool) == k1["pool"]["sha256"]
    assert "B.recon:B1" not in pool
    assert all(".recon:" in r and not r.startswith("A.") for r in pool)
    assert not {"B.recon:B0", "C.recon:C0"} & set(pool)  # test partitions never pooled
    assert k1["pool"]["eligible_before_exclusion"] == 8 and k1["pool"]["removed_by_exclusion"] == 1
    assert k1["pool"]["orig_positive_excluded_recon_twin_pooled"] == 1  # B.recon:B3
    k2 = state["clusters"]["K2"]["pool"]
    assert k2["records"] == 8 - 2 and k2["positives"] + k2["negatives"] == k2["records"]
    saved = json.loads((tmp_path / "ledger_state.json").read_text())
    assert saved["clusters"] == state["clusters"] and saved["code_commit"] == "x"


def test_unknown_endpoint_or_cluster_refused(tmp_path):
    records = _records()
    edges = dict([_edge("A.recon:A1", "Z.recon:Z1", {"hamming"}, hamming=1)])
    with pytest.raises(SystemExit, match="endpoints"):
        build_cluster_ledger(records, edges, ["K1"], ["A", "B", "C"], tmp_path, {})
    with pytest.raises(SystemExit, match="unknown clusters"):
        build_cluster_ledger(records, _edges(), ["K9"], ["A", "B", "C"], tmp_path, {})


def test_release_pins_the_contract_and_the_search():
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    contract = ROOT / release["contract"]
    assert hashlib.sha256(contract.read_bytes()).hexdigest() == release["contract_sha256"]
    copy = json.loads((ROOT / release["search"]["state_copy"]).read_text(encoding="utf-8"))
    assert copy["records_sha256"] == release["search"]["records_sha256"]
    assert copy["edges"]["sha256"] == release["search"]["edges_sha256"]
    assert copy["config_sha256"] == release["contract_sha256"]
    gates = release["gates"]
    assert gates["pretraining_enabled"] is False and gates["test_evaluation_enabled"] is False
    assert gates["residual_audit_enabled"] is False


def test_script_refuses_a_closed_gate(tmp_path):
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    release["gates"]["ledger_build_enabled"] = False
    path = tmp_path / "release.yaml"
    path.write_text(yaml.safe_dump(release), encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    result = subprocess.run([sys.executable, str(ROOT / "scripts/build_cross_dataset_exclusion_ledger.py"),
                             "--release", str(path)], cwd=ROOT, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and "ledger_build_enabled" in result.stderr
