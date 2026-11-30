import hashlib
from collections import Counter
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
STUDY = "configs/capsprom_global_recon_study_v1.yaml"


def _load(path: str) -> dict:
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


def _sha(path: str) -> str:
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def test_study_pins_its_inputs_and_keeps_every_gate_closed() -> None:
    study = _load(STUDY)
    inherits = study["inherits"]
    for key in ("training_contract", "eligibility_manifest", "evaluation_protocol", "dependency_manifest"):
        assert _sha(inherits[key]) == inherits[f"{key}_sha256"]
    assert (study["study"]["status"], study["study"]["approval_log"]) == ("design_approved_execution_blocked", "R-262")
    gates = dict(study["execution_gates"])
    assert gates.pop("owner_study_approval") is True
    assert gates and not any(gates.values())


def test_objective_covers_the_30_primary_datasets_in_24_clusters() -> None:
    study = _load(STUDY)
    contract = _load(study["inherits"]["training_contract"])
    clusters = {d["dataset_id"]: d["dependency_cluster_id"] for d in _load(study["inherits"]["dependency_manifest"])["datasets"]}
    primary = [e["dataset_id"] for e in contract["data"]["established"]["datasets"] if e["analysis_scope"] == "primary"]
    counts = Counter(clusters[d] for d in primary)
    assert (len(primary), len(counts)) == (30, 24)
    weights = {d: 1 / len(counts) / counts[clusters[d]] for d in primary}
    assert abs(sum(weights.values()) - 1) < 1e-12
    assert study["stage_1_screening"]["planned_fits"].startswith(f"{64 * len(primary)} ")
    search = study["stage_2_search"]
    assert search["planned_inner_fits_before_pruning"].startswith(f"{search['trials_k'] * len(primary) * 5} ")


def test_screening_reuses_the_64_configurations_of_screening_v1() -> None:
    study = _load(STUDY)
    sample = _load(study["inherits"]["screening_sample"])
    assert len(sample["configurations"]) == 64
    assert study["stage_1_screening"]["configurations"].startswith("the 64 configurations s00 to s63")
    assert [c["id"] for c in sample["configurations"]][::63] == ["s00", "s63"]
    assert len(study["inference"]["contrasts"]) == 3


def test_screening_release_targets_the_study_and_opens_one_gate(tmp_path):
    from capsprom.recon_global import load_study

    root = Path(__file__).resolve().parents[1]
    path = root / "configs/capsprom_global_recon_study_v1_screening_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    study = load_study(root / "configs/capsprom_global_recon_study_v1.yaml", root)
    scope = release["scope"]
    assert scope["study_contract_sha256"] == study.sha256
    assert scope["training_contract_sha256"] == study.contract["inherits"]["training_contract_sha256"]
    sample = root / study.contract["inherits"]["screening_sample"]
    assert scope["screening_sample_sha256"] == hashlib.sha256(sample.read_bytes()).hexdigest()
    assert scope["maximum_fits"].startswith(str(len(study.screening_configurations(root)) * len(study.identities)))
    gates = dict(release["execution_gates"])
    if release["release"]["status"] == "draft_pending_owner_authorization":
        assert not any(gates.values())
        with pytest.raises(ValueError, match="does not open"):
            study.gate("screening_enabled", path)
        release["execution_gates"]["screening_enabled"] = True
        opened = tmp_path / "release.yaml"
        opened.write_text(yaml.safe_dump(release), encoding="utf-8")
        assert study.gate("screening_enabled", opened)
    else:
        assert release["release"]["status"] == "authorized"
        assert gates.pop("screening_enabled") is True and not any(gates.values())
        assert study.gate("screening_enabled", path)
