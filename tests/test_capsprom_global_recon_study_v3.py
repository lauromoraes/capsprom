import hashlib
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study
from capsprom.search_spaces import CapsPromSearchSpace

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "configs/capsprom_global_recon_study_v2.yaml"
V3 = ROOT / "configs/capsprom_global_recon_study_v3.yaml"


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v3_supersedes_v2_and_changes_only_the_residual_axis_paths_and_header():
    v2, v3 = _load(V2), _load(V3)
    assert hashlib.sha256(V2.read_bytes()).hexdigest() == v3["study"]["supersedes_sha256"]
    for block in set(v2) | set(v3):
        if block not in {"study", "stage_2_search", "execution", "pending", "execution_gates"}:
            assert v2[block] == v3[block], block
    stage_2 = {k: v for k, v in v3["stage_2_search"].items() if k != "frozen_space_source"}
    space = dict(stage_2.pop("frozen_space"))
    residual = space.pop("stem_residual_blocks", [0])
    assert residual[0] == 0 and set(residual) <= {0, 1, 2}  # the values of R-416
    assert space == v2["stage_2_search"]["frozen_space"]
    assert stage_2 == {k: v for k, v in v2["stage_2_search"].items() if k not in {"frozen_space", "frozen_space_source"}}
    source = v3["stage_2_search"]["frozen_space_source"]
    assert {k: source[k] for k in v2["stage_2_search"]["frozen_space_source"]} == v2["stage_2_search"]["frozen_space_source"]
    assert {k: v for k, v in v3["execution"].items() if k not in {"output_root", "tracking_uri"}} == {
        k: v for k, v in v2["execution"].items() if k not in {"output_root", "tracking_uri"}
    }
    assert set(v3["execution_gates"]) == set(v2["execution_gates"])


def test_the_draft_loads_with_a_valid_space_and_opens_nothing():
    v3 = _load(V3)
    study = load_study(V3, ROOT)
    assert isinstance(study.search_space(), CapsPromSearchSpace)
    assert study.output_root == ROOT / "outputs/capsprom_global_recon_study_v3"
    if v3["study"]["status"] == "draft_pending_residual_readout":
        assert "stem_residual_blocks" not in v3["stage_2_search"]["frozen_space"]
        assert v3["stage_2_search"]["frozen_space_source"]["residual"].startswith("PENDING")
        assert not any(v3["execution_gates"].values())
        with pytest.raises(ValueError, match="not approved"):
            study.gate("search_enabled", None)
