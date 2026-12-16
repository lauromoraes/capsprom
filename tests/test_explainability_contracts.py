"""Pins and gates of the XA1 and XA2 contracts (capsule internals, corrected attribution)."""

from pathlib import Path

import pytest
import yaml

from capsprom.data.loading import sha256_file

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = ["configs/capsule_internals_xa1_v1.yaml", "configs/corrected_attribution_xa2_v1.yaml"]


@pytest.mark.parametrize("path", CONTRACTS)
def test_contract_pins_its_sources_and_opens_no_gate(path):
    contract = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    head = contract["contract"]
    assert sha256_file(ROOT / head["specification"]) == head["specification_sha256"]
    assert sha256_file(ROOT / head["protocol"]) == head["protocol_sha256"]
    assert sha256_file(ROOT / contract["data"]["training_contract"]) == contract["data"]["training_contract_sha256"]
    for name, model in contract["models"].items():
        if isinstance(model, dict) and "contract_sha256" in model:
            assert sha256_file(ROOT / model["contract"].split()[0]) == model["contract_sha256"], name
    assert contract["models"]["seeds"] == [13, 29, 42]
    assert not any(contract["execution_gates"].values())


def test_xa2_step_rule_and_table2_pins():
    contract = yaml.safe_load((ROOT / CONTRACTS[1]).read_text(encoding="utf-8"))
    assert contract["attribution"]["step_candidates"] == [32, 64, 128]
    pins = contract["models"]["cnnprom"]["table2_sha256"]
    assert sha256_file(ROOT / "configs/g1_local_cnnprom_table2_ecoli_v1.yaml") == pins["ecoli"]
    assert sha256_file(ROOT / "configs/g1_local_cnnprom_table2_bacillus_v1.yaml") == pins["bacillus"]


RELEASES = [("configs/capsule_internals_xa1_v1_release_v1.yaml", "xa1", "inner_reading_enabled"),
            ("configs/corrected_attribution_xa2_v1_calibration_release_v1.yaml", "xa2-calibration", "calibration_enabled")]


@pytest.mark.parametrize("path,stage,gate", RELEASES)
def test_authorized_release_pins_its_contract_and_opens_its_gate_alone(path, stage, gate, tmp_path):
    from capsprom import xa_run
    from capsprom.recon_global import check_release

    release = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    contract_path, contract_gate = xa_run.STAGES[stage]
    assert contract_gate == gate and release["scope"]["stage"] == stage
    sha = sha256_file(ROOT / contract_path)
    assert release["scope"]["contract_sha256"] == sha
    assert release["release"]["status"] == "authorized"
    assert [g for g, open_ in release["execution_gates"].items() if open_] == [gate]
    check_release(ROOT / path, "contract_sha256", sha, gate)
    release["execution_gates"][gate] = False
    closed = tmp_path / "release.yaml"
    closed.write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(Exception):
        check_release(closed, "contract_sha256", sha, gate)
    e11 = yaml.safe_load((ROOT / "configs/substitution_sensitivity_v2_stage_1a_release_v1.yaml").read_text(encoding="utf-8"))
    for name, entries in release["scope"]["models"].items():
        assert entries == e11["scope"]["models"][name]
    assert len(release["scope"]["datasets"]) == 36 and len(release["scope"]["implementation_readings"]) == 8


def test_xa1_release_v2_recomputes_release_v1_and_opens_its_gate():
    from capsprom.recon_global import check_release

    first, second = (ROOT / f"configs/capsule_internals_xa1_v1_release_v{n}.yaml" for n in (1, 2))
    v1, v2 = (yaml.safe_load(p.read_text(encoding="utf-8")) for p in (first, second))
    a, b = v1["scope"], v2["scope"]
    assert b["recompute_from"] == a["output"] != b["output"]
    assert b["recompute_release_sha256"] == sha256_file(first)
    for key in ("contract_sha256", "stage", "seeds", "datasets", "models", "unperturbed_mcc_tolerance"):
        assert b[key] == a[key], key
    assert b["implementation_readings"][:-1] == a["implementation_readings"]
    assert v2["release"]["status"] == "authorized" and v2["execution_gates"] == {"inner_reading_enabled": True}
    check_release(second, "contract_sha256", b["contract_sha256"], "inner_reading_enabled")


def test_xa2_test_maps_release_keeps_the_calibrated_models_and_opens_its_gate_alone():
    from capsprom import xa_run
    from capsprom.recon_global import check_release

    calibration, draft = (ROOT / f"configs/corrected_attribution_xa2_v1_{n}_release_v1.yaml" for n in ("calibration", "test_maps"))
    a, release = (yaml.safe_load(p.read_text(encoding="utf-8")) for p in (calibration, draft))
    b = release["scope"]
    contract_path, gate = xa_run.STAGES[b["stage"]]
    assert gate == "test_maps_enabled" and b["contract_sha256"] == sha256_file(ROOT / contract_path)
    for key in ("seeds", "datasets", "models"):
        assert b[key] == a["scope"][key], key
    assert b["steps"] == 32 and b["steps_source"]["calibration_release_sha256"] == sha256_file(calibration)
    assert b["unperturbed_tolerance"] == 1e-5 and "contract_deviation" in b
    assert b["output"] != a["scope"]["output"] and release["release"]["status"] == "authorized"
    assert [g for g, open_ in release["execution_gates"].items() if open_] == [gate]
    check_release(draft, "contract_sha256", b["contract_sha256"], gate)


def test_xa2_test_maps_release_v2_changes_only_the_check_and_the_output_and_opens_its_gate_alone():
    from capsprom import xa_run
    from capsprom.recon_global import check_release

    path = ROOT / "configs/corrected_attribution_xa2_v1_test_maps_release_v2.yaml"
    v1, v2 = (yaml.safe_load((ROOT / f"configs/corrected_attribution_xa2_v1_test_maps_release_v{n}.yaml").read_text(encoding="utf-8"))
              for n in (1, 2))  # fmt: skip
    changed = {k for k in v1["scope"] | v2["scope"] if v1["scope"].get(k) != v2["scope"].get(k)}
    assert changed == {"unperturbed_tolerance", "contract_deviation", "output", "run_folder", "command"}
    assert v2["scope"]["unperturbed_tolerance"] == 5e-3
    assert v2["release"]["status"] == "authorized"  # R-953, the deviation approved by name
    gate = xa_run.STAGES[v2["scope"]["stage"]][1]
    assert [g for g, open_ in v2["execution_gates"].items() if open_] == [gate]
    check_release(path, "contract_sha256", v2["scope"]["contract_sha256"], gate)


def test_xa3_contract_pins_its_sources_and_its_release_draft_matches():
    contract = yaml.safe_load((ROOT / "configs/class_capsule_representation_xa3_v1.yaml").read_text(encoding="utf-8"))
    assert sha256_file(ROOT / contract["data"]["training_contract"]) == contract["data"]["training_contract_sha256"]
    for name in ("tuned_capsprom", "matched_cnn"):
        model = contract["models"][name]
        assert sha256_file(ROOT / model["contract"]) == model["contract_sha256"], name
    assert not any(contract["execution_gates"].values())
    release = yaml.safe_load((ROOT / "configs/class_capsule_representation_xa3_v1_test_release_v1.yaml").read_text(encoding="utf-8"))
    scope = release["scope"]
    assert scope["datasets"] == contract["data"]["datasets"] and scope["seeds"] == contract["models"]["seeds"]
    assert scope["unperturbed_tolerance"] == contract["extraction"]["unperturbed_tolerance"]
    e11 = yaml.safe_load((ROOT / "configs/substitution_sensitivity_v2_stage_1a_release_v1.yaml").read_text(encoding="utf-8"))
    assert scope["models"] == {name: e11["scope"]["models"][name] for name in scope["models"]}
