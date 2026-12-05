"""Prepare, run, measure, and decide SparseCapsProm content-pooling stage 2 (R-622).

Training is blocked by the contract's training_enabled gate unless an exact release is given
with --release. Every fold job reads only the contract-v2 materialized training file; no test
row is read. `content` trains nothing: it rescores each fold's validation rows from its best
checkpoint and writes content.json beside the plan; `decide` reads it if present.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.modeling_pilot_q import materialized_inputs, prepare_plan, run_queue
from capsprom.sparse_content_stage2 import content, decide, load_pilot, make_stage2_fit
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/sparse_content_stage2_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run", "content", "decide"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--device", choices=["cpu", "cuda"])
    args = parser.parse_args()
    pilot = load_pilot(ROOT / args.config, ROOT)
    output = pilot.output_root
    if args.command == "prepare":
        plan = prepare_plan(pilot, materialized_inputs(pilot, ROOT), output)
        result = {
            "units": len(plan["units"]),
            "datasets": [d["dataset_id"] for d in plan["datasets"]],
        }
    elif args.command == "run":
        result = {"ran": run_queue(pilot, ROOT, output, release_path=args.release, limit=args.limit,
                                   fit_factory=make_stage2_fit, device=args.device)}  # fmt: skip
    elif args.command == "content":
        result = content(pilot, ROOT, output, device=args.device or "cpu")
        write_json_atomic(output / "content.json", result)
        result = {"units": len(result["units"]), "written": str(output / "content.json")}
    else:
        plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
        path = output / "content.json"
        report = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        result = decide(plan, pilot.config, report, output)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
