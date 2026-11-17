import json
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from capsprom.data.cross_dataset_exclusion import ClusterRecord, alignment_hit_metrics, cross_dataset_edges
from capsprom.data.gpu_hamming import cross_group_hamming_pairs
from capsprom.data.homology_grouping import SearchSettings
from capsprom.data.neighbor_search import read_edges, read_identity_records, records_digest, run_pooled_search

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = SearchSettings(min_seq_id=0.8, coverage=0.8, kmer_size=9, e_value=1e-3, max_seqs=1000, split_memory_limit="1G")


def _dna(rng):
    return "".join(rng.choice("ACGT") for _ in range(81))


def _records():
    rng = random.Random(3)
    base = _dna(rng)
    near = base[:10] + _dna(rng)[10:15] + base[15:]  # at most 5 mismatches from base
    out = []
    for d, cluster in (("A", "K1"), ("B", "K2"), ("C", "K3")):
        for identity in ("orig-common-v1", "recon"):
            for i in range(5):
                out.append(ClusterRecord(d, identity, f"{d}{i}", _dna(rng), i % 2, "test" if i == 0 else "train:0", cluster))
    out[0] = ClusterRecord("A", "orig-common-v1", "A0", base, 1, "test", "K1")
    out[15] = ClusterRecord("B", "recon", "B0", near, 1, "train:0", "K2")
    return out


class FakeAlign:
    """Writes a hit table that links B.recon:B1 and C.orig-common-v1:C2 (aliases by position)."""

    def __init__(self, records):
        self.calls = 0
        index = {r.global_id: i for i, r in enumerate(records)}
        self.pair = (f"s{index['B.recon:B1']}", f"s{index['C.orig-common-v1:C2']}")

    def __call__(self, grouping, workdir):
        self.calls += 1
        workdir.mkdir(parents=True, exist_ok=True)
        hits = workdir / "hits.m8"
        q, t = self.pair
        hits.write_text(f"{q}\t{t}\t0.900\t80\t1\t80\t1\t80\t81\t81\t1e-30\t150\n", encoding="utf-8")
        import hashlib

        return {"hits": str(hits), "hits_sha256": hashlib.sha256(hits.read_bytes()).hexdigest(), "command_line": "fake"}


def _hamming(sequences, groups, max_distance, **kw):
    return cross_group_hamming_pairs(sequences, groups, max_distance, device="cpu", **kw)


def test_pooled_search_matches_the_direct_edge_computation_and_resumes(tmp_path):
    records = _records()
    align = FakeAlign(records)
    state = run_pooled_search(records, tmp_path, align=align, hamming=_hamming, settings=SETTINGS, max_distance=16,
                              provenance={"config_sha256": "x"}, block=8)
    direct = cross_dataset_edges(records, {
        tuple(sorted(("B.recon:B1", "C.orig-common-v1:C2"))): (0.9, 80 / 81)})
    assert read_edges(Path(state["edges"]["path"])) == direct
    assert ("A.orig-common-v1:A0", "B.recon:B0") in direct  # Hamming edge across datasets and identities
    assert not any(e.left.split(".")[0] == e.right.split(".")[0] for e in direct.values())
    first_sha = state["edges"]["sha256"]

    # Resume after a stop in the Hamming step: no new alignment, same edge table.
    stored = json.loads((tmp_path / "search_state.json").read_text())
    stored.pop("edges")
    last = max(stored["hamming_blocks"], key=int)
    stored["hamming_blocks"].pop(last)
    (tmp_path / "search_state.json").write_text(json.dumps(stored))
    again = run_pooled_search(records, tmp_path, align=align, hamming=_hamming, settings=SETTINGS, max_distance=16,
                              provenance={"config_sha256": "x"}, block=8)
    assert align.calls == 1 and again["edges"]["sha256"] == first_sha


def test_state_is_bound_to_its_records_and_hit_table(tmp_path):
    records = _records()
    run_pooled_search(records, tmp_path, align=FakeAlign(records), hamming=_hamming, settings=SETTINGS,
                      max_distance=16, provenance={}, block=8)
    with pytest.raises(SystemExit):
        run_pooled_search(records[:-1], tmp_path, align=FakeAlign(records), hamming=_hamming, settings=SETTINGS,
                          max_distance=16, provenance={}, block=8)
    (tmp_path / "mmseqs" / "hits.m8").write_text("", encoding="utf-8")
    with pytest.raises(SystemExit):
        run_pooled_search(records, tmp_path, align=FakeAlign(records), hamming=_hamming, settings=SETTINGS,
                          max_distance=16, provenance={}, block=8)
    assert records_digest(records) != records_digest(records[::-1])


def test_records_are_read_only_after_their_hash_matches(tmp_path):
    path = tmp_path / "records.csv"
    path.write_text("record_id,sequence,label,partition\nr1,acgt,1,test\n", encoding="utf-8")
    import hashlib

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    [record] = read_identity_records(path, "D", "recon", "K", sha)
    assert (record.global_id, record.sequence, record.label) == ("D.recon:r1", "ACGT", 1)
    with pytest.raises(SystemExit):
        read_identity_records(path, "D", "recon", "K", "0" * 64)


def test_every_scope_dataset_has_pinned_build_manifests_in_both_identities():
    os.chdir(ROOT)
    from capsprom.data.neighbor_search import _load_yaml as _load
    from capsprom.data.neighbor_search import _supersedes_chain

    config = _load("configs/cross_dataset_neighbor_exclusion_v3.yaml")
    eligibility = _load(config["inputs"]["eligibility_manifest"])
    orig = {d["dataset_id"] for m in _supersedes_chain(eligibility) for d in m.get("datasets", [])
            if "build_manifest_sha256" in d and d.get("identity", "").endswith(".orig-common-v1")}
    recon = {d["dataset_id"] for d in eligibility["datasets"] if d["identity"].endswith(".recon-genomic-v3")}
    scope = {d["dataset_id"] for d in config["scope"]["datasets"]}
    assert scope == orig == recon and len(scope) == 36
    assert config["runner"]["output_dir"].startswith("outputs/")


def test_search_script_refuses_while_the_gate_is_closed(tmp_path):
    config = yaml.safe_load((ROOT / "configs/cross_dataset_neighbor_exclusion_v3.yaml").read_text(encoding="utf-8"))
    assert config["gates"]["search_enabled"] is True  # R-216
    config["gates"]["search_enabled"] = False
    closed = tmp_path / "closed.yaml"
    closed.write_text(yaml.safe_dump(config), encoding="utf-8")
    result = subprocess.run([sys.executable, "scripts/run_cross_dataset_neighbor_search.py", "--config", str(closed),
                             "--mmseqs", "missing"], cwd=ROOT, capture_output=True, text=True, check=False,
                            env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert result.returncode != 0 and "search_enabled" in result.stderr


def test_local_only_recon_pins_equal_their_build_manifests_where_present():
    config = yaml.safe_load((ROOT / "configs/cross_dataset_neighbor_exclusion_v3.yaml").read_text(encoding="utf-8"))
    pins = config["runner"]["local_only_recon_records_sha256"]
    build = yaml.safe_load((ROOT / config["inputs"]["recon_builds"]["build"]).read_text(encoding="utf-8"))
    local = {d["dataset_id"]: d for d in build["datasets"] if d["host"] == "local_only_regulondb"}
    assert set(pins) == set(local)
    for dataset, sha in pins.items():
        manifest = ROOT / build["build"]["output_root"] / local[dataset]["recon_identity"] / "build_manifest.json"
        if manifest.exists():  # outputs are local only and not committed
            assert json.loads(manifest.read_text(encoding="utf-8"))["outputs"]["records.csv"] == sha


def test_alignment_metrics_of_the_fake_hit_table_pass_the_thresholds(tmp_path):
    records = _records()
    align = FakeAlign(records)
    result = align(None, tmp_path)
    assert len(alignment_hit_metrics(Path(result["hits"]), SETTINGS)) == 1
