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
