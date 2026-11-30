import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study
from capsprom.search_spaces import CnnSearchSpace
from scripts.generate_cnn_global_screening_sample import sample

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "configs/cnn_global_recon_study_v1.yaml"
V2 = ROOT / "configs/cnn_global_recon_study_v2.yaml"
CHANGED = {"study", "stage_1_screening", "pending", "execution", "execution_gates", "configurations"}


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v2_supersedes_v1_and_changes_only_the_sample_blocks():
    v1, v2 = _load(V1), _load(V2)
    assert v2["study"]["supersedes_sha256"] == hashlib.sha256(V1.read_bytes()).hexdigest()
    assert {k: v for k, v in v1.items() if k not in CHANGED} == {k: v for k, v in v2.items() if k not in CHANGED}
    keep = {"name", "version", "status", "research_log", "approved_on", "approved_by", "approval_log", "drafted_on"}
    assert {k: v for k, v in v1["study"].items() if k not in keep} == {
        k: v for k, v in v2["study"].items() if k not in keep | {"supersedes", "supersedes_sha256", "v1_approval_log", "change_from_v1"}
    }
    stage1, stage2 = dict(v1["stage_1_screening"]), dict(v2["stage_1_screening"])
    assert stage1.pop("sample_generation").startswith("pending") and "generate_cnn_global_screening_sample" in stage2.pop("sample_generation")
    assert stage1 == stage2
    gates1, gates2 = dict(v1["execution_gates"]), dict(v2["execution_gates"])
    assert gates1.pop("owner_study_approval") is True
    approved = gates2.pop("owner_study_approval")
    assert gates1 == gates2 and not any(gates2.values())
    assert approved == (v2["study"]["status"] != "draft_pending_owner_approval")


def test_the_sample_is_the_generator_output_and_valid():
    v2 = _load(V2)
    assert v2["configurations"] == sample()
    space = CnnSearchSpace()
    for configuration in v2["configurations"]:
        point = {k: v for k, v in configuration.items() if k != "id"}
        assert space.decode(space.encode(point)) == point and space.parameter_count(point) > 0


def test_the_runner_reads_v2_and_keeps_its_gates():
    study = load_study(V2, ROOT)
    assert study.model == "cnn" and len(study.identities) == 30
    assert [c["id"] for c in study.screening_configurations(ROOT)] == [f"c{i:02d}" for i in range(64)]
    assert study.output_root == ROOT / "outputs/cnn_global_recon_study_v2"
    if _load(V2)["study"]["status"] == "draft_pending_owner_approval":
        with pytest.raises(ValueError, match="not approved"):
            study.gate("screening_enabled", None)
    with pytest.raises(ValueError, match="frozen space"):
        study.search_space()
