"""Training release of the dynamic-routing capsule dimension pilot: hashes, sources, and one gate (R-729)."""

import json
from pathlib import Path

import pytest
import yaml

from capsprom.data.loading import sha256_file
from capsprom.final_fit_pilot import check_pilot_release

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "configs" / "capsprom_dynamic_dimension_pilot_v1_release_v1.yaml"


def test_release_targets_this_contract_and_opens_one_gate(tmp_path) -> None:
    release = yaml.safe_load(RELEASE.read_text(encoding="utf-8"))
    scope = release["scope"]
    for key in ("pilot_config", "training_contract", "materialization_record", "g3_lock_record"):
        assert sha256_file(ROOT / scope[key]) == scope[f"{key}_sha256"], key
    pilot = yaml.safe_load((ROOT / scope["pilot_config"]).read_text(encoding="utf-8"))
    assert scope["maximum_fits"].startswith(f"{pilot['design']['fits']['total']} ")
    record = json.loads((ROOT / scope["materialization_record"]).read_text(encoding="utf-8"))["datasets"]
    sources = release["transfer"]["sources"]
    assert list(sources) == pilot["data"]["trio"] + pilot["data"]["new"]
    for dataset, files in sources.items():
        for kind in ("train", "fold_manifest"):
            assert files[kind] == {k: record[dataset][kind][k] for k in ("file", "sha256")}, (dataset, kind)
    digest = scope["pilot_config_sha256"]
    path = RELEASE
    if release["release"]["status"] == "draft":
        with pytest.raises(ValueError, match="does not open training"):
            check_pilot_release(path, digest)
        release["execution_gates"]["training_enabled"] = True
        path = tmp_path / "authorized.yaml"
        path.write_text(yaml.safe_dump(release), encoding="utf-8")
    assert check_pilot_release(path, digest)
    with pytest.raises(ValueError, match="different pilot config"):
        check_pilot_release(path, "0" * 64)
    release["execution_gates"]["test_evaluation_enabled"] = True
    (tmp_path / "both.yaml").write_text(yaml.safe_dump(release), encoding="utf-8")
    with pytest.raises(ValueError, match="another gate"):
        check_pilot_release(tmp_path / "both.yaml", digest)
