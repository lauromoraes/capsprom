import hashlib
import json
from pathlib import Path

import pytest
import yaml

from capsprom.recon_global import config_key, load_study
from scripts.analyze_e15_residual_pilot import CONTRACT, analyze

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / CONTRACT
PILOT = yaml.safe_load(PATH.read_text(encoding="utf-8"))
SCREENING = yaml.safe_load((ROOT / PILOT["inherits"]["residual_screening"]).read_text(encoding="utf-8"))
STAGE_1 = ROOT / PILOT["inherits"]["stage_1_plan"]


def test_pins_and_trio():
    inherits = PILOT["inherits"]
    for key in ("residual_screening", "e15_study", "training_contract", "dependency_manifest"):
        assert hashlib.sha256((ROOT / inherits[key]).read_bytes()).hexdigest() == inherits[f"{key}_sha256"]
    trio = PILOT["pilot_trio"]
    assert PILOT["pilot_identities"] == [trio["small"], trio["medium"], trio["large"]]
    assert "Ecoli" not in " ".join(PILOT["pilot_identities"])  # local_only_regulondb, never on homegpu01


def test_arms_are_the_screening_arms_plus_two_learning_rates():
    pilot, screening = PILOT["configurations"], SCREENING["configurations"]
    assert [c for c in pilot if "-lr" not in c["id"]] == screening
    for c in (c for c in pilot if "-lr" in c["id"]):
        base_id, _, rate = c["id"].rpartition("-")
        base = next(s for s in screening if s["id"] == base_id)
        factor = {"lr0.5": 0.5, "lr2": 2.0}[rate]
        assert {**c, "id": base_id, "learning_rate": base["learning_rate"]} == base
        assert c["learning_rate"] == pytest.approx(base["learning_rate"] * factor, rel=1e-3)
    assert PILOT["stage_1_screening"]["planned_fits"].startswith(f"{len(pilot) * 3} ")


def test_it_loads_on_the_three_identities_and_opens_nothing():
    study = load_study(PATH, ROOT)
    assert list(study.identities) == PILOT["pilot_identities"]
    assert sum(study.weights.values()) == pytest.approx(1.0)
    assert not any(v for k, v in PILOT["execution_gates"].items() if k != "owner_study_approval")
    with pytest.raises(ValueError, match="closed"):
        study.gate("screening_enabled", None)


def test_an_unknown_pilot_identity_is_refused(tmp_path):
    contract = {**PILOT, "pilot_identities": ["cnnprom-prokaryotic-Ecoli.recon-genomic-v3x"]}
    path = tmp_path / PATH.name
    path.write_text(yaml.safe_dump(contract), encoding="utf-8")
    with pytest.raises(ValueError, match="pilot_identities"):
        load_study(path, ROOT)


def test_readout_reports_and_flags():
    if not STAGE_1.exists():
        pytest.skip("the returned E15 stage-1 plan is local data, not in git")
    data = STAGE_1.read_bytes()
    stage_1 = json.loads(data)
    study = load_study(PATH, ROOT)
    configs = study.screening_configurations(ROOT)
    base = {(j["point_id"], j["dataset_id"]): j["best_validation_mcc"] for j in stage_1["jobs"]}
    shift = {"res1": 0.0, "res2": -0.05, "lr0.5": 0.02, "lr2": -0.1}
    jobs = []
    for c in configs:
        tag = c["id"].split("-")[-1] if "-" in c["id"] else "b0"
        for d in study.identities:
            jobs.append({"point_id": c["id"], "dataset_id": d, "status": "completed",
                         "best_validation_mcc": base[(c["id"].split("-")[0], d)] + shift.get(tag, 0.0)})  # fmt: skip
    jobs[-1].update(status="failed", best_validation_mcc=None)
    identity = config_key({"configurations": configs, "identities": list(study.identities), "fold": 0})
    report = analyze({"identity": identity, "jobs": jobs}, stage_1, data, ROOT)
    assert all(v == 0 for v in report["b0_against_stage_1"].values()) and len(report["b0_against_stage_1"]) == 6
    assert report["against_b0"]["s20-res2 " + study.identities[0]] == pytest.approx(-0.05)
    assert any(f.startswith("failed:") for f in report["flags_for_the_owner"])
    assert any("learning-rate hint: s20-res2-lr0.5" in f for f in report["flags_for_the_owner"])
    with pytest.raises(ValueError, match="does not belong"):
        analyze({"identity": "x", "jobs": jobs}, stage_1, data, ROOT)


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    path = ROOT / "configs/capsprom_global_recon_residual_pilot_v1_release_v1.yaml"
    release = yaml.safe_load(path.read_text(encoding="utf-8"))
    study = load_study(PATH, ROOT)
    scope = release["scope"]
    assert scope["study_contract_sha256"] == study.sha256
    assert scope["residual_screening_sha256"] == PILOT["inherits"]["residual_screening_sha256"]
    assert scope["training_contract_sha256"] == PILOT["inherits"]["training_contract_sha256"]
    record = ROOT / scope["materialization_record"]
    assert hashlib.sha256(record.read_bytes()).hexdigest() == scope["materialization_record_sha256"]
    assert set(PILOT["pilot_identities"]) <= set(json.loads(record.read_text(encoding="utf-8"))["datasets"])
    assert scope["maximum_fits"].startswith(f"{len(PILOT['configurations']) * len(study.identities)} ")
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
