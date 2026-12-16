"""G3 dimension screening, stage S1 (configs/g3_dimension_screening_v1.yaml): prepare, run, decide.

prepare writes the plan once, with the trainable-parameter count of every cell and of each
dataset's anchor. run needs an authorized release; it reruns the anchor equivalence check first and
stops on a mismatch. decide reads the anchor cells from the pinned v3 plan and applies the
parsimony rule. No command reads a test partition.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.g3_dimension_screening import anchor_jobs, decide, load_screening, prepare_plan, run
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/g3_dimension_screening_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "decide"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cuda")
    args = parser.parse_args()
    screening = load_screening(ROOT / args.config, ROOT)
    if args.command == "prepare":
        plan = prepare_plan(screening, ROOT)
        result = {"units": len(plan["units"]), "anchors": plan["anchors"], "check": plan["check"]}
    elif args.command == "run":
        result = run(
            screening, ROOT, release_path=args.release, limit=args.limit, device=args.device
        )
    else:
        plan = json.loads((screening.output_root / "plan_state.json").read_text(encoding="utf-8"))
        result = decide(screening, plan, anchor_jobs(screening, ROOT))
        write_json_atomic(screening.output_root / "decide.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
