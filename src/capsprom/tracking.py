"""Tracking-store path resolution shared by experiment runners."""

from functools import cache
from importlib.metadata import version
from pathlib import Path
import platform
import subprocess
from typing import Any

from .config import ExperimentConfig

PACKAGE_DIR = Path(__file__).resolve().parent


def resolve_tracking_uri(config: ExperimentConfig) -> str:
    raw = config.tracking.tracking_uri
    if raw.startswith("sqlite:///") and not raw.startswith("sqlite:////"):
        relative_path = Path(raw.removeprefix("sqlite:///"))
        database_path = (config.path.parent.parent / relative_path).resolve()
        database_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{database_path.as_posix()}"
    if "://" in raw or raw.startswith("file:"):
        return raw
    path = Path(raw)
    if not path.is_absolute():
        path = config.path.parent.parent / path
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve().as_uri()


@cache
def _first_line(command: tuple[str, ...]) -> str:
    """First output line of a command, read once per process."""

    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return "unavailable"
    return result.stdout.strip().splitlines()[0] if result.stdout.strip() else "unavailable"


def log_run_environment(client: Any, run_id: str, device: str) -> None:
    """Record where a run executed; a resumed job keeps the last host's values."""

    import torch

    libraries = ["torch", "numpy", "scikit-learn", "xgboost", "mlflow"]
    gpu = torch.cuda.get_device_name(0) if device.startswith("cuda") and torch.cuda.is_available() else None
    tags = {
        "capsprom.device": gpu or device,
        "capsprom.driver": _first_line(
            ("nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader")
        ),
        "capsprom.cuda_runtime": str(torch.version.cuda),
        "capsprom.python": platform.python_version(),
        "capsprom.library_versions": " ".join(f"{name}=={version(name)}" for name in libraries),
        # Ask the checkout that holds this code, not the job's working directory.
        "capsprom.git_commit": _first_line(("git", "-C", str(PACKAGE_DIR), "rev-parse", "HEAD")),
    }
    for name, value in tags.items():
        client.set_tag(run_id, name, value)


HISTORY_TAG = "capsprom.history_epochs"


def log_history(client: Any, run_id: str, state_path: Path) -> int:
    """Log the per-epoch history of a training state file as MLflow metrics, step=epoch.

    Every finite numeric field of a row becomes a metric of the same name; NaN and
    infinite values are left out. The run is tagged with the number of epochs logged,
    and a run already tagged with this history's length is skipped, so a retried job or
    a second backfill adds no duplicate points. Returns the number of points logged.
    """

    import json
    import math
    import time

    from mlflow.entities import Metric

    history = json.loads(Path(state_path).read_text(encoding="utf-8")).get("history", [])
    if not history or client.get_run(run_id).data.tags.get(HISTORY_TAG) == str(len(history)):
        return 0
    timestamp = int(time.time() * 1000)
    metrics = [
        Metric(key, float(value), timestamp, int(row["epoch"]))
        for row in history
        for key, value in row.items()
        if key != "epoch" and isinstance(value, int | float) and not isinstance(value, bool)
        and math.isfinite(value)
    ]
    for start in range(0, len(metrics), 1000):  # MLflow's per-call limit
        client.log_batch(run_id, metrics=metrics[start : start + 1000])
    client.set_tag(run_id, HISTORY_TAG, str(len(history)))
    return len(metrics)
