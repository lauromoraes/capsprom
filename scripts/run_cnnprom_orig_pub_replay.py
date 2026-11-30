"""Run the CNNProm orig-pub replay (configs/cnnprom_orig_pub_replay_v1.yaml, M-1, R-343/R-348).

  split:  writes one index manifest per dataset and seed (split_materialization_enabled).
  train:  fits each (dataset, seed) on its train and validation rows (training_enabled);
          --max-fits bounds the fits of this call.
  test:   scores the test rows with each best checkpoint and writes report.json
          (test_evaluation_enabled; the contract runs it only after the G1 and G3 tests).
  report: prints the plan's job counts; reads no test row.

Each stage needs its gate open in the contract or a --release that opens it alone.
Results are not comparable with the common protocol and feed no choice.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import cnnprom_orig_pub as replay_module

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/cnnprom_orig_pub_replay_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> dict[str, object]:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("split", "train", "test", "report"))
    parser.add_argument("--contract", type=Path, default=CONTRACT)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--max-fits", type=int)
    parser.add_argument("--output-root", type=Path)
    args = parser.parse_args(argv)
    replay = replay_module.load_replay(root / args.contract, root, args.output_root)
    if args.stage == "split":
        plan = replay_module.materialize_splits(replay, args.release)
    elif args.stage == "train":
        plan = replay_module.run_training(replay, release_path=args.release, max_jobs=args.max_fits)
    elif args.stage == "test":
        result: dict[str, object] = replay_module.run_test(replay, release_path=args.release)
        print(json.dumps(result, indent=2))
        return result
    else:
        plan = replay_module.load_or_create_plan(replay)
    counts: dict[str, int] = {}
    for job in plan["jobs"]:
        counts[job["status"]] = counts.get(job["status"], 0) + 1
    result = {"replay_contract_sha256": replay.sha256, "jobs": counts, "output_root": str(replay.output_root)}
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    main()
