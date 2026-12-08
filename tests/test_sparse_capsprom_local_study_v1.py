"""Draft contract of the SparseCapsProm 36-dataset search: pins, parity with stage 3, closed gates."""

from pathlib import Path

import yaml

from capsprom.efficient_local import load_efficient_study

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "configs" / "sparse_capsprom_local_study_v1.yaml"
STAGE3 = ROOT / "configs" / "sparse_capsprom_search_study_v1.yaml"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_the_loader_accepts_the_36_datasets_and_the_pins() -> None:
    study = load_efficient_study(STUDY, ROOT)
    assert len(study.datasets) == 36 and study.model_name == "sparsecapsprom"
    config = _load(STUDY)
    assert set(config["data"]["sensitivity_datasets"]) < set(study.datasets)
    assert len(config["data"]["sensitivity_datasets"]) == 6


def test_the_search_lock_and_training_equal_stage_3() -> None:
    study, stage3 = _load(STUDY), _load(STAGE3)
    for block in ("model", "search", "training", "lock"):
        assert study[block] == stage3[block], block
    assert set(stage3["data"]["datasets"]) < set(study["data"]["datasets"])


def test_the_draft_opens_no_execution() -> None:
    study = _load(STUDY)
    assert study["study"]["status"] == "draft_awaiting_owner_design_approval"
    assert set(study["study"]["owner_decisions"]) == {"S1", "S2", "S3", "S4", "S5", "S6"}
    assert study["execution_gates"] == {"owner_study_approval": False, "search_enabled": False,
                                        "test_evaluation_enabled": False}
    assert study["execution"]["output_root"] == f"outputs/{STUDY.stem}"
