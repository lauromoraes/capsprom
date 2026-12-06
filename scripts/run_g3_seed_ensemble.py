"""Run and read the seed-ensemble readout of the G3 refit inner folds (configs/g3_seed_ensemble_readout_v1.yaml; R-659).

`run` needs the release that opens scoring_enabled (--release). Inference only, on CPU; no
test row is read.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from capsprom.g3_seed_ensemble import checkpoint_predictor, load_readout, report, run
from capsprom.state import write_json_atomic

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path("configs/g3_seed_ensemble_readout_v1.yaml")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "readout"])
    parser.add_argument("--config", type=Path, default=CONFIG)
    parser.add_argument("--release", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    readout = load_readout(ROOT / args.config, ROOT)
    if args.command == "run":
        torch.set_num_threads(args.threads)
        result = {"datasets_scored": run(readout, ROOT, checkpoint_predictor(readout.stage),
                                         release_path=args.release, limit=args.limit)}  # fmt: skip
    else:
        state = json.loads(readout.state_path.read_text(encoding="utf-8"))
        result = report(readout, state)
        write_json_atomic(readout.output_root / "report.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
