import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "configs/cnn_global_recon_study_v2.yaml"
V3 = ROOT / "configs/cnn_global_recon_study_v3.yaml"
CHANGED = {"study", "space", "stage_2_search", "matched_cnn_rule_d3", "execution", "pending", "execution_gates"}


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v3_supersedes_v2_and_changes_only_d3_the_axis_the_space_and_paths():
    v2, v3 = _load(V2), _load(V3)
    assert v3["study"]["supersedes_sha256"] == hashlib.sha256(V2.read_bytes()).hexdigest()
    assert {k: v for k, v in v2.items() if k not in CHANGED} == {k: v for k, v in v3.items() if k not in CHANGED}
    assert {k: v for k, v in v3["space"].items() if k != "stem_residual_blocks"} == v2["space"]
    assert v3["space"]["stem_residual_blocks"].startswith("[0, 1, 2]")
    stage_2 = {k: v for k, v in v3["stage_2_search"].items() if k not in {"frozen_space", "frozen_space_source"}}
    assert stage_2 == v2["stage_2_search"]
    d3_v2, d3_v3 = dict(v2["matched_cnn_rule_d3"]), dict(v3["matched_cnn_rule_d3"])
    assert "stem_residual_blocks" in d3_v3.pop("architecture") and d3_v2.pop("architecture")
    assert d3_v2 == d3_v3
    keep = {"output_root", "tracking_uri", "stage_1_outputs"}
    assert {k: v for k, v in v3["execution"].items() if k not in keep} == {
        k: v for k, v in v2["execution"].items() if k not in keep
    }
    assert set(v3["execution_gates"]) == set(v2["execution_gates"])


def test_the_draft_loads_keeps_the_v2_sample_and_opens_nothing():
    v3 = _load(V3)
    study = load_study(V3, ROOT)
    assert study.model == "cnn" and study.output_root == ROOT / "outputs/cnn_global_recon_study_v3"
    assert study.screening_configurations(ROOT) == load_study(V2, ROOT).screening_configurations(ROOT)
    if v3["study"]["status"] == "draft_pending_e16_readouts":
        assert "frozen_space" not in v3["stage_2_search"]
        assert all(text.startswith("PENDING") for text in v3["stage_2_search"]["frozen_space_source"].values())
        with pytest.raises(ValueError, match="frozen space"):
            study.search_space()
        assert not any(v3["execution_gates"].values())
        with pytest.raises(ValueError, match="not approved"):
            study.gate("search_enabled", None)
