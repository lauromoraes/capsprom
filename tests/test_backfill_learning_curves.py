import json

import pytest

pytest.importorskip("mlflow")

from mlflow import MlflowClient  # noqa: E402

from capsprom.data.loading import sha256_file  # noqa: E402
from scripts.backfill_learning_curves import backfill  # noqa: E402


def _state(folder, epochs):
    folder.mkdir(parents=True)
    path = folder / "state.json"
    path.write_text(json.dumps({"history": [{"epoch": e, "training_loss": 1.0 / e} for e in range(1, epochs + 1)]}))
    return path


def test_runs_are_matched_by_artifact_or_file_hash_and_logged_once(tmp_path):
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    client = MlflowClient(tracking_uri=uri)
    experiment = client.create_experiment("e", artifact_location=(tmp_path / "artifacts").as_uri())
    by_artifact = client.create_run(experiment, tags={"mlflow.runName": "a"}).info.run_id
    client.log_artifact(by_artifact, str(_state(tmp_path / "logged", 3)), "provenance")
    by_checkpoint = client.create_run(experiment, tags={"mlflow.runName": "b"}).info.run_id
    _state(tmp_path / "out/final/d/seed-1", 4)
    (tmp_path / "out/final/d/seed-1/final.pt").write_bytes(b"weights")
    client.log_param(by_checkpoint, "checkpoint_sha256", sha256_file(tmp_path / "out/final/d/seed-1/final.pt"))
    client.create_run(experiment, tags={"mlflow.runName": "c"})

    assert backfill(uri, tmp_path / "out", apply=False) == {"matched": 2, "unmatched": 1}
    assert client.get_metric_history(by_artifact, "training_loss") == []

    counts = backfill(uri, tmp_path / "out", apply=True)
    assert counts["points_logged"] == 3 + 4
    assert [m.step for m in client.get_metric_history(by_checkpoint, "training_loss")] == [1, 2, 3, 4]
    assert backfill(uri, tmp_path / "out", apply=True)["points_logged"] == 0


def test_runs_are_matched_by_fit_key_unless_two_folders_end_with_it(tmp_path):
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    client = MlflowClient(tracking_uri=uri)
    experiment = client.create_experiment("e", artifact_location=(tmp_path / "artifacts").as_uri())
    unique = client.create_run(experiment, tags={"capsprom.fit_key": "abc/d1/fold-0"}).info.run_id
    client.create_run(experiment, tags={"capsprom.fit_key": "abc/d1/fold-1"})
    _state(tmp_path / "out/study/jobs/abc/d1/fold-0", 2)
    _state(tmp_path / "out/study/jobs/abc/d1/fold-1", 2)
    _state(tmp_path / "out/copy/jobs/abc/d1/fold-1", 2)

    counts = backfill(uri, tmp_path / "out", apply=True)

    assert counts == {"matched": 1, "ambiguous": 1, "points_logged": 2}
    assert [m.step for m in client.get_metric_history(unique, "training_loss")] == [1, 2]
