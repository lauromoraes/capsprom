import os
import shutil
import subprocess
from pathlib import Path

import pytest

GATE = Path(__file__).parents[1] / "scripts/coordinator_ssh_gate.sh"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="bash on POSIX")


def _run(tmp_path: Path, request: str | None, worker: str = "homegpu01") -> subprocess.CompletedProcess[str]:
    fake = tmp_path / "python"
    fake.write_text('#!/bin/bash\necho "PYTHONPATH=$PYTHONPATH ARGS=$*"\n')
    fake.chmod(0o755)
    env = {
        "PATH": "/usr/bin:/bin",
        "CAPSPROM_GATE_LOG": str(tmp_path / "gate.log"),
        "CAPSPROM_COORDINATOR_PYTHON": str(fake),
        "CAPSPROM_COORDINATOR_CODE": "/code/src",
        "CAPSPROM_COORDINATOR_ROOT": "/coord",
    }
    if request is not None:
        env["SSH_ORIGINAL_COMMAND"] = request
    return subprocess.run(["bash", str(GATE), worker], env=env, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("request_", [
    "ping", "snapshot camp-1", "claim camp-1 capsprom-py313-torch2130-cu126", "heartbeat camp-1 abc123",
    "release camp-1 abc123", "close camp-1 abc123", "return camp-1 abc123 fold0",
])
def test_worker_commands_reach_the_coordinator_with_fixed_root_and_worker(tmp_path: Path, request_: str) -> None:
    result = _run(tmp_path, request_)

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (
        f"PYTHONPATH=/code/src ARGS=-s -m capsprom.distributed.coordinator --root /coord --worker homegpu01 {request_}"
    )
    assert "\thomegpu01\tallowed\t" in (tmp_path / "gate.log").read_text()


@pytest.mark.parametrize("request_", [
    None, "", "bash", "ls /", "ping; rm -rf ~", "ping && id", "register camp --spec x.json", "status camp",
    "set-status camp open", "claim camp", "claim camp env extra", "return camp ../x fold0", "claim camp $(id)",
    "ping  ", "snapshot camp/../x", "claim camp --root=/tmp", "claim camp -h", "heartbeat camp --help",
])
def test_anything_else_is_refused_and_logged(tmp_path: Path, request_: str | None) -> None:
    result = _run(tmp_path, request_)

    assert result.returncode == 126
    assert result.stdout == ""
    assert "\thomegpu01\trefused\t" in (tmp_path / "gate.log").read_text()


def test_a_bad_worker_name_is_refused(tmp_path: Path) -> None:
    assert _run(tmp_path, "ping", worker="x;y").returncode == 126
