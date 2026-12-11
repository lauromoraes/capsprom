import csv
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from capsprom import tracking
from capsprom.runner import write_predictions


class _Client:
    def __init__(self, runs):
        self.runs, self.created = runs, []

    def search_runs(self, experiments, filter_string):
        return self.runs

    def create_run(self, experiment_id, tags):
        self.created.append(tags)
        return SimpleNamespace(info=SimpleNamespace(run_id="new"))


def _run(run_id, **tags):
    return SimpleNamespace(info=SimpleNamespace(run_id=run_id), data=SimpleNamespace(tags=tags))


def test_a_run_of_another_parent_or_contract_is_not_reused():
    pytest.importorskip("fcntl")
    from capsprom.canonical_neural import _get_or_create_mlflow_run

    def get(client, **extra):
        return _get_or_create_mlflow_run(client, "1", run_name="k", identity_tag="capsprom.job_key",
                                         identity_value="k", extra_tags=extra)  # fmt: skip

    old = _run("old", **{"mlflow.parentRunId": "p1", "capsprom.final_contract_sha256": "a",
                         "capsprom.release_sha256": "r1"})  # fmt: skip
    assert get(_Client([old]), **{"mlflow.parentRunId": "p1", "capsprom.release_sha256": "r2"}) == "old"
    with pytest.raises(ValueError, match="parentRunId=p1"):
        get(_Client([old]), **{"mlflow.parentRunId": "p2"})
    with pytest.raises(ValueError, match="final_contract_sha256=a"):
        get(_Client([old]), **{"capsprom.final_contract_sha256": "b"})
    client = _Client([])
    assert get(client, **{"mlflow.parentRunId": "p2"}) == "new" and client.created


def test_the_git_commit_comes_from_the_code_checkout(monkeypatch, tmp_path):
    pytest.importorskip("torch")
    commands = []
    monkeypatch.setattr(tracking, "_first_line", lambda command: commands.append(command) or "x")
    monkeypatch.chdir(tmp_path)
    tracking.log_run_environment(SimpleNamespace(set_tag=lambda *args: None), "run", "cpu")

    assert ("git", "-C", str(tracking.PACKAGE_DIR), "rev-parse", "HEAD") in commands


def test_predictions_are_written_whole_and_leave_no_temporary(tmp_path):
    path = tmp_path / "predictions.csv"
    write_predictions(path, ["a", "b"], [1, 0], [0.9, 0.5], [1, 0])

    with path.open(newline="") as handle:
        assert list(csv.reader(handle)) == [["row_id", "y_true", "y_score", "y_pred"],
                                            ["a", "1", "0.9", "1"], ["b", "0", "0.5", "0"]]  # fmt: skip
    assert [p.name for p in tmp_path.iterdir()] == ["predictions.csv"]


def test_the_cli_loads_no_heavy_library_until_a_command_needs_it():
    src = Path(__file__).resolve().parents[1] / "src"
    code = "import sys, capsprom.cli; print(sorted({'torch', 'mlflow', 'sklearn'} & set(sys.modules)))"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                            env={"PYTHONPATH": str(src), "PATH": ""})  # fmt: skip

    assert result.stdout.strip() == "[]"
