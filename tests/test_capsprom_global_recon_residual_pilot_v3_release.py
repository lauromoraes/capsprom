"""Training release of the bn_branch rate pilot (R-814): hashes, one gate, and the runner."""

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


def test_authorized_release_opens_training_alone(tmp_path):
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    digest = release["scope"]["contract_sha256"]
    assert release["release"]["status"] == "authorized"
    assert release["execution_gates"] == {
        "training_enabled": True,
        "test_evaluation_enabled": False,
    }
    assert check_release(RELEASE, "contract_sha256", digest, "training_enabled")
    with pytest.raises(ValueError, match="different contract"):
        check_release(RELEASE, "contract_sha256", "0" * 64, "training_enabled")
    release["execution_gates"]["test_evaluation_enabled"] = True
    (tmp_path / "both.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        check_release(tmp_path / "both.yaml", "contract_sha256", digest, "training_enabled")


def test_the_runner_accepts_it_up_to_the_data(tmp_path):
    from capsprom import residual_pilot_v3

    def stop(pilot, root, adjusts, *, release_path, device, max_fits=None):
        raise RuntimeError("reached the loop")

    with pytest.raises(RuntimeError, match="reached the loop"):
        residual_pilot_v3.run(
            ROOT / "configs/capsprom_global_recon_residual_pilot_v3.yaml",
            ROOT,
            release_path=RELEASE,
            output_root=tmp_path,
            run_arms=stop,
        )
