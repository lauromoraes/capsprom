"""Log the per-epoch learning curves of finished runs into their MLflow store, without retraining.

    python scripts/backfill_learning_curves.py --tracking-uri sqlite:///<out>/mlflow.db \
        --state-root <out> [--apply]

A run is matched to its training state file, exactly, by the first of:
1. its own `provenance/state.json` artifact;
2. a parameter whose value is the SHA-256 of a `state.json` under --state-root;
3. a parameter whose value is the SHA-256 of a checkpoint (`*.pt`) under --state-root, whose
   folder holds a `state.json`.
Unmatched runs are listed and left alone. Without --apply nothing is written. Logging uses
`capsprom.tracking.log_history`, which skips runs that already hold the same history.
"""

from __future__ import annotations

import argparse
import tempfile
from collections import Counter
from pathlib import Path

from mlflow import MlflowClient

from capsprom.data.loading import sha256_file
from capsprom.tracking import log_history


def index_states(root: Path) -> dict[str, Path]:
    """SHA-256 of every state.json and checkpoint under root -> the state file it stands for."""

    found: dict[str, Path] = {}
    for state in root.rglob("state.json"):
        found[sha256_file(state)] = state
        for checkpoint in state.parent.glob("*.pt"):
            found.setdefault(sha256_file(checkpoint), state)
    return found


def backfill(tracking_uri: str, state_root: Path | None, apply: bool) -> Counter:
    client = MlflowClient(tracking_uri=tracking_uri)
    states = index_states(state_root) if state_root else {}
    counts: Counter = Counter()
    with tempfile.TemporaryDirectory() as temporary:
        for experiment in client.search_experiments():
            for run in client.search_runs([experiment.experiment_id], max_results=50_000):
                run_id, state = run.info.run_id, None
                try:
                    if "provenance/state.json" in {a.path for a in client.list_artifacts(run_id, "provenance")}:
                        state = Path(client.download_artifacts(run_id, "provenance/state.json", temporary))
                except Exception:  # an artifact location of another host
                    state = None
                if state is None:
                    state = next((states[v] for v in run.data.params.values() if v in states), None)
                if state is None:
                    counts["unmatched"] += 1
                    print(f"unmatched {experiment.name} {run.data.tags.get('mlflow.runName', run_id)}")
                    continue
                counts["matched"] += 1
                if apply:
                    counts["points_logged"] += log_history(client, run_id, state)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tracking-uri", required=True)
    parser.add_argument("--state-root", type=Path)
    parser.add_argument("--apply", action="store_true", help="write to the store (default: dry run)")
    args = parser.parse_args()
    print(dict(backfill(args.tracking_uri, args.state_root, args.apply)))


if __name__ == "__main__":
    main()
