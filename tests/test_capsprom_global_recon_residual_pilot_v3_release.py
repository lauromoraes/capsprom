"""Training release of the bn_branch rate pilot (R-814): hashes, a drafted gate, and the runner."""

from pathlib import Path

import pytest
import yaml

from capsprom.data.loading import sha256_file
from capsprom.recon_global import check_release

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "configs/capsprom_global_recon_residual_pilot_v3_release_v1.yaml"


def test_release_pins_the_approved_contract_and_its_sources():
    scope = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))["scope"]
    for key in ("contract", "precedent", "training_contract", "materialization_record"):
        assert sha256_file(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    contract = yaml.safe_load((ROOT / scope["contract"]).read_text(encoding="utf-8"))
    assert contract["contract"]["status"] == "design_approved_execution_blocked"
    assert scope["run_folder"].endswith(Path(contract["execution"]["output_root"]).name)
    assert scope["maximum_fits"].startswith("37 ")


def test_drafted_release_opens_no_gate_until_authorized(tmp_path):
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    digest = release["scope"]["contract_sha256"]
    assert release["release"]["status"] == "drafted_pending_authorization"
    assert release["execution_gates"] == {
        "training_enabled": False,
        "test_evaluation_enabled": False,
    }
    with pytest.raises(ValueError, match="does not open"):
        check_release(RELEASE, "contract_sha256", digest, "training_enabled")
    release["execution_gates"]["training_enabled"] = True  # as the authorization will set it
    (tmp_path / "authorized.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    assert check_release(
        tmp_path / "authorized.yaml", "contract_sha256", digest, "training_enabled"
    )
