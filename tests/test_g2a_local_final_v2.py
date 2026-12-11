"""Matched CNN (G2a) v2, the lock's own learning rate: configs/capsprom_g2a_local_final_v2.yaml."""

import json
from pathlib import Path

import yaml

from capsprom import g3_final
from capsprom.canonical_neural import _canonical_training_config
from capsprom.recon_global import model_contract

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "configs/capsprom_g2a_local_final_v1.yaml"
V2 = ROOT / "configs/capsprom_g2a_local_final_v2.yaml"
LOCKS = ROOT / "manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json"
TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_v2_differs_from_v1_only_in_the_learning_rate():
    v1, v2 = _load(V1), _load(V2)
    for key in ("inherits", "matched_cnn", "model", "locks", "data", "epoch_selection", "final_fits", "plan"):
        assert v2[key] == v1[key], key
    assert {k: v for k, v in v2["changes_from_v1"].items() if k not in ("learning_rate", "unchanged")} == \
        {k: v for k, v in v1["changes_from_v1"].items() if k not in ("learning_rate", "unchanged")}
    assert v2["changes_from_v1"]["learning_rate"].startswith("1 x the lock's learning rate")
    assert [g for g, open_ in v2["execution_gates"].items() if open_] == ["owner_contract_approval"]
    assert v2["execution"]["output_root"] == "outputs/capsprom_g2a_local_final_v2"


def test_the_adjust_gives_the_lock_rate_and_the_same_matched_cnn(tmp_path):
    locks = json.loads(LOCKS.read_text(encoding="utf-8"))["datasets"]
    for lock in list(locks.values())[:4]:
        base = _canonical_training_config(model_contract("capsprom", lock["config"], TRAINING), 13, tmp_path)
        a1 = g3_final.training_adjust(_load(V1))(base)
        a2 = g3_final.training_adjust(_load(V2))(base)
        assert a2.model_name == a1.model_name == "cnnprom_layered"
        assert abs(a2.learning_rate - base.learning_rate) < 1e-12
        assert abs(a1.learning_rate - 2 * base.learning_rate) < 1e-12
        assert a2.batch_size == a1.batch_size
        assert {k: v for k, v in vars(a2).items() if k != "learning_rate"} == {k: v for k, v in vars(a1).items() if k != "learning_rate"}
