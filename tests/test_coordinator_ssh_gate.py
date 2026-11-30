import shutil
import subprocess
from pathlib import Path

import pytest

GATE = Path(__file__).parents[1] / "scripts/coordinator_ssh_gate.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash is required")


def _run(tmp_path: Path, request: str | None) -> subprocess.CompletedProcess[str]:
    env = {"PATH": "/usr/bin:/bin", "CAPSPROM_GATE_LOG": str(tmp_path / "gate.log")}
    if request is not None:
        env["SSH_ORIGINAL_COMMAND"] = request
    return subprocess.run(
        ["bash", str(GATE), "homegpu01"], env=env, capture_output=True, text=True, check=False
    )


def test_ping_is_allowed_and_logged(tmp_path: Path) -> None:
    result = _run(tmp_path, "ping")

    assert result.returncode == 0
    assert result.stdout.strip() == "capsprom-coordinator ok worker=homegpu01"
    assert "\thomegpu01\tallowed\tping" in (tmp_path / "gate.log").read_text()


@pytest.mark.parametrize("request_", [None, "", "bash", "ls /", "ping; rm -rf ~", "ping && id"])
def test_anything_else_is_refused_and_logged(tmp_path: Path, request_: str | None) -> None:
    result = _run(tmp_path, request_)

    assert result.returncode == 126
    assert result.stdout == ""
    assert "\thomegpu01\trefused\t" in (tmp_path / "gate.log").read_text()
