"""Run one job of one unit through its campaign runner, in its own process.

The worker writes a local `plan_state.json` in which only the target job is pending: jobs
before it carry their accepted entries and jobs after it are masked as completed. The
runner's `run_unit` therefore runs exactly one job, with its own gate and atomic state.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable

from ..state import write_json_atomic

Runner = Callable[[Path, Path, Path, str, Path | None, str | None], Any]


def _pilot_q(config: Path, root: Path, out: Path, key: str, release: Path | None, device: str | None) -> Any:
    from .. import modeling_pilot_q as q

    return q.run_unit(q.load_pilot(config, root), root, out, key, release_path=release, device=device)


def _stem_norm_pilot(config: Path, root: Path, out: Path, key: str, release: Path | None, device: str | None) -> Any:
    from .. import modeling_pilot_q as q
    from .. import stem_norm_pilot as n

    return q.run_unit(n.load_pilot(config, root), root, out, key, release_path=release,
                      fit_factory=n.make_arm_fit, device=device)


def _pilot_p(config: Path, root: Path, out: Path, key: str, release: Path | None, device: str | None) -> Any:
    from .. import modeling_pilot as p

    return p.run_unit(config, root, out, key, release_path=release)


def _final_fit_pilot(config: Path, root: Path, out: Path, key: str, release: Path | None, device: str | None) -> Any:
    from .. import final_fit_pilot as f

    return f.run_unit(config, root, out, key, release_path=release)


def _synthetic(config: Path, root: Path, out: Path, key: str, release: Path | None, device: str | None) -> Any:
    """Protocol check only: writes a small result per pending job, no training and no data."""

    plan_path = out / "plan_state.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    unit = next(u for u in plan["units"] if u["key"] == key)
    for name, job in unit["jobs"].items():
        if job["status"] == "completed":
            continue
        job_dir = out / "units" / key / name
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / "result.json").write_text(json.dumps({"key": key, "job": name}) + "\n", encoding="utf-8")
        job.update({"status": "completed", "best_epoch": 1})
        write_json_atomic(plan_path, plan)
    return unit


RUNNERS: dict[str, Runner] = {
    "modeling_pilot_q": _pilot_q,
    "stem_norm_pilot": _stem_norm_pilot,
    "modeling_pilot": _pilot_p,
    "final_fit_pilot": _final_fit_pilot,
    "synthetic": _synthetic,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runner", choices=sorted(RUNNERS), required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--device")
    args = parser.parse_args(argv)
    RUNNERS[args.runner](args.config, args.root, args.output_dir, args.key, args.release, args.device)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
