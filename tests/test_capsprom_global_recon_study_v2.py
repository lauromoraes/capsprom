import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import load_study
from capsprom.search_spaces import CapsPromSearchSpace
from scripts.analyze_e15_screening_rule_a import inside
from scripts.analyze_e15_stride_screening import reference_point

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "configs/capsprom_global_recon_study_v1.yaml"
V2 = ROOT / "configs/capsprom_global_recon_study_v2.yaml"
STRIDE = ROOT / "configs/capsprom_global_recon_stride_screening_v1.yaml"
STAGE_1 = ROOT / "outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json"


def _load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v2_supersedes_v1_and_changes_only_the_space_paths_and_header():
    v1, v2 = _load(V1), _load(V2)
    assert hashlib.sha256(V1.read_bytes()).hexdigest() == v2["study"]["supersedes_sha256"]
    for block in set(v1) | set(v2):
        if block not in {"study", "stage_2_search", "execution", "pending"}:
            assert v1[block] == v2[block], block
    added = {"frozen_space", "frozen_space_source", "trial_0_resolved"}
    assert {k: v for k, v in v2["stage_2_search"].items() if k not in added} == v1["stage_2_search"]
    assert v2["execution_gates"]["owner_study_approval"] is True
    assert not any(v for k, v in v2["execution_gates"].items() if k != "owner_study_approval")


def test_the_frozen_space_holds_the_admitted_screened_points_and_not_the_reference():
    study = load_study(V2, ROOT)
    space = study.search_space()
    assert isinstance(space, CapsPromSearchSpace) and study.search_settings().starting_configs == ()
    fields = _load(V2)["stage_2_search"]["frozen_space"]
    for config in _load(STRIDE)["configurations"]:  # s20 and s47 at stride 1, 2, 3
        point = {k: v for k, v in config.items() if k != "id"}
        assert inside(point, fields) == []
        assert space.decode(space.encode(point)) == point
    assert inside(reference_point(ROOT), fields) == [
        "convolution_kernel", "primary_channels", "routing_iterations", "learning_rate", "batch_size"]  # fmt: skip
    assert study.output_root == ROOT / "outputs/capsprom_global_recon_study_v2"


def test_the_frozen_space_is_the_rule_a_space_with_the_admitted_strides():
    if not STAGE_1.exists():
        pytest.skip("the returned E15 stage-1 plan is local data, not in git")
    from scripts.analyze_e15_screening_rule_a import analyze

    report = analyze(json.loads(STAGE_1.read_text(encoding="utf-8")), ROOT)
    expected = report["proposed_frozen_space"] | {"primary_strides": [1, 2, 3]}
    assert _load(V2)["stage_2_search"]["frozen_space"] == expected
