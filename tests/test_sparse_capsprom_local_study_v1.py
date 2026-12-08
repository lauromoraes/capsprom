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
    assert study["study"]["status"] == "design_approved_execution_blocked"
    assert set(study["study"]["owner_decisions"]) == {"S1", "S2", "S3", "S4", "S5", "S6"}
    assert study["execution_gates"] == {"owner_study_approval": True, "search_enabled": False,
                                        "test_evaluation_enabled": False}
    assert study["execution"]["output_root"] == f"outputs/{STUDY.stem}"


def test_the_two_host_releases_partition_the_36_datasets_and_open_only_search() -> None:
    from capsprom.recon_global import check_release

    datasets = _load(STUDY)["data"]["datasets"]
    parts = {}
    for host in ("bioserver03", "homegpu01"):
        path = ROOT / "configs" / f"sparse_capsprom_local_study_v1_search_release_{host}_v1.yaml"
        release = _load(path)
        assert release["scope"]["study_contract_sha256"] == load_efficient_study(STUDY, ROOT).sha256
        assert release["scope"]["host"].startswith(host)
        parts[host] = release["scope"]["datasets"]
        assert parts[host] == [d for d in datasets if d in parts[host]]  # contract order
        assert release["execution_gates"] == {"search_enabled": True} and release["release"]["status"] == "authorized"
        check_release(path, "study_contract_sha256", release["scope"]["study_contract_sha256"], "search_enabled")
    assert sorted(parts["bioserver03"] + parts["homegpu01"]) == sorted(datasets)
    assert "cnnprom-ecoli-sigma70.orig-common-v1" in parts["bioserver03"]  # S4, RegulonDB


def test_a_host_release_runs_only_its_own_datasets() -> None:
    import importlib.util

    import pytest

    spec = importlib.util.spec_from_file_location("run_els", ROOT / "scripts" / "run_efficient_local_study.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    release = ROOT / "configs" / "sparse_capsprom_local_study_v1_search_release_homegpu01_v1.yaml"
    base = ["search", "--study", str(STUDY), "--release", str(release), "--device", "cpu"]
    for extra in ([], ["--dataset", "cnnprom-ecoli-sigma70.orig-common-v1"]):  # none, or a bioserver03 dataset
        with pytest.raises(ValueError, match="names its datasets"):
            module.main(base + extra, root=ROOT)
