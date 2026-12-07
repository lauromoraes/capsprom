"""Training release of the F3 counterfactual (R-779): hashes, one gate, and the runner accepts it."""

from pathlib import Path

import pytest
import yaml

from capsprom.data.loading import sha256_file
from capsprom.recon_global import check_release

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "configs/capsprom_f3_counterfactual_v1_release_v1.yaml"


def test_release_targets_this_contract_and_opens_one_gate(tmp_path):
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("contract", "precedent", "training_contract", "materialization_record"):
        assert sha256_file(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    contract = yaml.safe_load((ROOT / scope["contract"]).read_text(encoding="utf-8"))
    assert contract["execution"]["output_root"] == scope["run_folder"]
    assert release["execution_gates"] == {
        "training_enabled": True,
        "test_evaluation_enabled": False,
    }
    assert check_release(RELEASE, "contract_sha256", scope["contract_sha256"], "training_enabled")
    with pytest.raises(ValueError, match="different contract"):
        check_release(RELEASE, "contract_sha256", "0" * 64, "training_enabled")
    release["execution_gates"]["test_evaluation_enabled"] = True
    (tmp_path / "both.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        check_release(
            tmp_path / "both.yaml", "contract_sha256", scope["contract_sha256"], "training_enabled"
        )
