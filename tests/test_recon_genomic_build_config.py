import hashlib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_recon_build_config_pins_its_inputs_and_is_authorized() -> None:
    cfg = yaml.safe_load((ROOT / "configs/recon_genomic_build_v1.yaml").read_text(encoding="utf-8"))
    build, inputs = cfg["build"], cfg["inputs"]
    assert build["status"].startswith("authorized_execution")  # R-203
    assert _sha(build["protocol"]) == build["protocol_sha256"]
    for key in ("per_dataset_sources", "capacity_inventory", "homology_grouping"):
        assert _sha(inputs[key]) == inputs[f"{key}_sha256"]
    for entry in inputs["orig_builds"]:
        assert _sha(entry["build"]) == entry["sha256"]
    gates = cfg["execution_gates"]
    assert all(gates.values())  # R-203
    audit = yaml.safe_load((ROOT / cfg["audit"]["config"]).read_text(encoding="utf-8"))
    assert audit["audit"]["build_config_sha256"] == _sha("configs/recon_genomic_build_v1.yaml")
    assert audit["execution_gates"]["audit_enabled"] is False
    protocol = yaml.safe_load((ROOT / build["protocol"]).read_text(encoding="utf-8"))
    assert [d["dataset_id"] for d in cfg["datasets"]] == [d["dataset_id"] for d in protocol["scope"]["datasets"]]
    assert cfg["rules"]["sampling_seed"] == protocol["controls"]["sampling_seed"]
    assert cfg["rules"]["label_change"] == "never"
    assert set(cfg["hosts"]["local_only_regulondb"]) == set(protocol["regulondb"]["affected_datasets"])
