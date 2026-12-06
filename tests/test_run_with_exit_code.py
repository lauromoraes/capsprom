import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "run_with_exit_code.sh"
BASH = shutil.which("bash")


@pytest.mark.skipif(BASH is None or not Path("/bin/sh").exists(), reason="needs a POSIX bash")
@pytest.mark.parametrize("code", [0, 3])
def test_persists_the_command_exit_code(tmp_path, code):
    exit_file = tmp_path / "exit_code"
    result = subprocess.run([BASH, str(SCRIPT), str(exit_file), "--", "sh", "-c", f"exit {code}"])
    assert result.returncode == code
    assert exit_file.read_text() == f"{code}\n"
    assert not (tmp_path / "exit_code.tmp").exists()


@pytest.mark.skipif(BASH is None or not Path("/bin/sh").exists(), reason="needs a POSIX bash")
def test_refuses_a_call_without_separator(tmp_path):
    result = subprocess.run([BASH, str(SCRIPT), str(tmp_path / "exit_code"), "true"], capture_output=True)
    assert result.returncode == 2
    assert not (tmp_path / "exit_code").exists()
