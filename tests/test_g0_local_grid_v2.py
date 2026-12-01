"""Pins, grid, reference, and closed gates of the G0 v2 contract (R-367, approved R-368)."""

import dataclasses
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom import g0_grid

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = yaml.safe_load((ROOT / "configs/g0_local_grid_v2.yaml").read_text(encoding="utf-8"))
V1 = yaml.safe_load((ROOT / "configs/g0_local_grid_v1.yaml").read_text(encoding="utf-8"))
RETURNED_V1_LEDGER = ROOT / "outputs/g0_local_grid_v1/outputs/grid/ledger.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pins_match_the_files_and_v1():
    inherits = CONTRACT["inherits"]
    for key in ("training_contract", "materialization_record", "evaluation_protocol"):
        assert _sha(ROOT / inherits[key]) == inherits[f"{key}_sha256"], key
        assert inherits[key] == V1["inherits"][key]
    reference = inherits["g0_reference"]
    assert _sha(ROOT / reference["contract"]) == reference["contract_sha256"]
    assert _sha(ROOT / "configs/g0_local_grid_v1_grid_release_v1.yaml") == reference["release_sha256"]
    assert CONTRACT["features"] == V1["features"]


def test_grid_extends_c_downwards_and_keeps_xgboost_from_v1():
    models = CONTRACT["models"]
    configs = g0_grid.grid_configurations(models)
    assert [c.params["C"] for c in configs] == [0.0001, 0.001, 0.01, 0.1, 1, 10]
    assert set(V1["models"]["logistic_regression"]["grid"]["C"]) < {c.params["C"] for c in configs}
    assert models["logistic_regression"]["fixed"] == V1["models"]["logistic_regression"]["fixed"]
    assert models["logistic_regression"]["lock_tolerance"] == 0.0
    assert "grid" not in models["xgboost"] and models["xgboost"]["fixed"] == V1["models"]["xgboost"]["fixed"]


def test_approved_with_every_execution_gate_closed_and_the_test_not_read():
    gates = dict(CONTRACT["execution_gates"])
    assert gates.pop("owner_study_approval") is True and CONTRACT["study"]["approval_log"] == "R-368"
    assert not any(gates.values())
    assert CONTRACT["domains"]["test_partitions_read_by_the_grid"] is False
    assert CONTRACT["selection"]["test_used_for_selection"] is False


@pytest.mark.skipif(not RETURNED_V1_LEDGER.exists(), reason="the returned v1 ledger is not on this machine")
def test_the_pinned_reference_is_the_returned_v1_ledger_and_gives_the_v1_xgboost_locks():
    reference = CONTRACT["inherits"]["g0_reference"]
    assert _sha(RETURNED_V1_LEDGER) == reference["ledger_sha256"]
    ledger = json.loads(RETURNED_V1_LEDGER.read_text(encoding="utf-8"))
    assert ledger["contract_sha256"] == reference["contract_sha256"] and ledger["test_partitions_read"] is False
    datasets = {d: files for d, files in ledger["datasets"].items()}
    grid = g0_grid.G0Grid(
        contract_sha256="v2", datasets=datasets, scopes=dict.fromkeys(datasets, "primary"),
        configs=tuple(g0_grid.grid_configurations(CONTRACT["models"])), fixed={}, features={}, run_seeds=(),
        output_root=Path("unused"), root=ROOT, lock_tolerance={"logistic_regression": 0.0, "xgboost": 0.005},
        reference_ledger=RETURNED_V1_LEDGER, reference_ledger_sha256=reference["ledger_sha256"],
        reference_contract_sha256=reference["contract_sha256"],
    )  # fmt: skip
    assert g0_grid.reference_ledger(grid)["fits_completed"] == 2880
    report = json.loads((RETURNED_V1_LEDGER.parent / "report.json").read_text(encoding="utf-8"))
    v1 = dataclasses.replace(grid, configs=tuple(g0_grid.grid_configurations(V1["models"])),
                             lock_tolerance=dict.fromkeys(g0_grid.FAMILIES, 0.005))  # fmt: skip
    for dataset, entry in g0_grid.locks(v1, ledger).items():
        assert entry["families"]["xgboost"]["config"] == report["locks"][dataset]["families"]["xgboost"]["config"]


def test_grid_release_pins_the_contract_and_opens_only_the_grid(tmp_path):
    path = ROOT / "configs/g0_local_grid_v2_grid_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("g0_contract", "training_contract", "materialization_record"):
        assert _sha(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    assert scope["reference_ledger_sha256"] == CONTRACT["inherits"]["g0_reference"]["ledger_sha256"]
    assert list(release["execution_gates"]) == ["prokaryotic_grid_enabled"]
    contract = ROOT / "configs/g0_local_grid_v2.yaml"
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open"):
            g0_grid.gate(contract, "prokaryotic_grid_enabled", path)
    release["execution_gates"]["prokaryotic_grid_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert g0_grid.gate(contract, "prokaryotic_grid_enabled", opened)
    with pytest.raises(ValueError, match="does not open"):
        g0_grid.gate(contract, "final_fits_enabled", opened)
    with pytest.raises(ValueError, match="different contract"):
        g0_grid.gate(ROOT / "configs/g0_local_grid_v1.yaml", "prokaryotic_grid_enabled", opened)


def test_final_release_pins_the_grid_and_reference_and_opens_only_the_final_fits(tmp_path):
    path = ROOT / "configs/g0_local_grid_v2_final_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("g0_contract", "training_contract", "materialization_record", "grid_release"):
        assert _sha(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    assert scope["reference_ledger_sha256"] == CONTRACT["inherits"]["g0_reference"]["ledger_sha256"]
    returned = ROOT / "outputs/remote_snapshots/g0_local_grid_v2/outputs/grid/ledger.json"
    if returned.exists():
        assert _sha(returned) == scope["grid_ledger_sha256"]
    assert list(release["execution_gates"]) == ["final_fits_enabled"]
    contract = ROOT / "configs/g0_local_grid_v2.yaml"
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open"):
            g0_grid.gate(contract, "final_fits_enabled", path)
    release["execution_gates"]["final_fits_enabled"] = True
    opened = tmp_path / "release.yaml"
    opened.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert g0_grid.gate(contract, "final_fits_enabled", opened)
    with pytest.raises(ValueError, match="does not open"):
        g0_grid.gate(contract, "prokaryotic_grid_enabled", opened)
    with pytest.raises(ValueError, match="different contract"):
        g0_grid.gate(ROOT / "configs/g0_local_grid_v1.yaml", "final_fits_enabled", opened)
