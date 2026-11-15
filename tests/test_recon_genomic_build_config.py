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
    assert audit["audit"]["build_config_sha256"] == _sha("configs/recon_genomic_build_v2.yaml")  # R-206
    assert audit["execution_gates"]["audit_enabled"] is True  # R-208
    protocol = yaml.safe_load((ROOT / build["protocol"]).read_text(encoding="utf-8"))
    assert [d["dataset_id"] for d in cfg["datasets"]] == [d["dataset_id"] for d in protocol["scope"]["datasets"]]
    assert cfg["rules"]["sampling_seed"] == protocol["controls"]["sampling_seed"]
    assert cfg["rules"]["label_change"] == "never"
    assert set(cfg["hosts"]["local_only_regulondb"]) == set(protocol["regulondb"]["affected_datasets"])


def test_recon_build_v2_amends_only_the_replacement_rule_and_is_authorized() -> None:
    v1 = yaml.safe_load((ROOT / "configs/recon_genomic_build_v1.yaml").read_text(encoding="utf-8"))
    v2 = yaml.safe_load((ROOT / "configs/recon_genomic_build_v2.yaml").read_text(encoding="utf-8"))
    assert v2["build"]["supersedes_sha256"] == _sha("configs/recon_genomic_build_v1.yaml")
    assert v2["build"]["output_root"] != v1["build"]["output_root"]  # new state path
    assert v2["inputs"] == v1["inputs"] and v2["datasets"] == v1["datasets"]
    assert v2["inventory_review"] == v1["inventory_review"] and v2["hosts"] == v1["hosts"]
    added = {"replacement_side", "family_ban_kmer", "max_replacements_per_positive"}
    changed = {k for k in {*v1["rules"], *v2["rules"]} if v1["rules"].get(k) != v2["rules"].get(k)}
    assert changed == added | {"cross_partition", "max_replacement_rounds", "exclusion_reasons"}
    assert v2["rules"]["family_ban_kmer"] == 21 and v2["rules"]["max_replacements_per_positive"] == 50
    assert v2["rules"]["exclusion_reasons"] == [*v1["rules"]["exclusion_reasons"], "replacement_cap_reached"]
    gates = v2["execution_gates"]
    assert all(gates.values()) and v2["build"]["status"].startswith("authorized_execution")  # R-206


def test_recon_build_v3_amends_only_the_control_identity_scope_and_is_audited_by_v2() -> None:
    v2 = yaml.safe_load((ROOT / "configs/recon_genomic_build_v2.yaml").read_text(encoding="utf-8"))
    v3 = yaml.safe_load((ROOT / "configs/recon_genomic_build_v3.yaml").read_text(encoding="utf-8"))
    assert v3["build"]["supersedes_sha256"] == _sha("configs/recon_genomic_build_v2.yaml")
    assert v3["build"]["output_root"] != v2["build"]["output_root"]  # new state path
    for key in ("inputs", "datasets", "inventory_review", "hosts"):
        assert v3[key] == v2[key]
    changed = {k for k in {*v2["rules"], *v3["rules"]} if v2["rules"].get(k) != v3["rules"].get(k)}
    assert changed == {"control_identity_scope"} and v3["rules"]["control_identity_scope"] == "dataset"
    assert all(v3["execution_gates"].values()) and v3["build"]["status"].startswith("authorized_execution")  # R-209
    audit = yaml.safe_load((ROOT / v3["audit"]["config"]).read_text(encoding="utf-8"))
    audit_v1 = yaml.safe_load((ROOT / "configs/recon_genomic_audit_v1.yaml").read_text(encoding="utf-8"))
    assert audit["audit"]["build_config_sha256"] == _sha("configs/recon_genomic_build_v3.yaml")
    assert audit["audit"]["supersedes_sha256"] == _sha("configs/recon_genomic_audit_v1.yaml")
    assert audit["audit"]["output_dir"] != audit_v1["audit"]["output_dir"]  # new state path
    assert audit["checks"] == audit_v1["checks"] and audit["execution_gates"]["audit_enabled"] is True
