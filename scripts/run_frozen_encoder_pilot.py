"""Run the frozen-encoder capsule head pilot (configs/frozen_encoder_capsule_head_pilot_v1.yaml).

  extract:  embeds the training rows of each trio identity with the frozen DNABERT-6 of the register
            into one cache per dataset; needs --release (an authorized release opening training alone)
  run:      trains the pending fits of the plan on the caches, linear_probe first; needs --release
  readout:  R3, R1 and R4 on the returned plan; R2 when --comparator-root holds the primary-scale
            pilot's returned plans
  diagnose: capsule geometry of every capsule_head best checkpoint, on CPU; trains nothing
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import frozen_encoder_pilot as pilot_module

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = Path("configs/frozen_encoder_capsule_head_pilot_v1.yaml")


def main(argv: list[str] | None = None, root: Path = ROOT) -> object:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-root", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("extract", "run"):
        sub = commands.add_parser(name)
        sub.add_argument("--release", type=Path, required=True)
        sub.add_argument("--device", default="cuda")
    commands.choices["run"].add_argument("--limit", type=int)
    commands.add_parser("readout").add_argument("--comparator-root", type=Path)
    commands.add_parser("diagnose")
    args = parser.parse_args(argv)
    pilot = pilot_module.load_pilot(root / CONTRACT, root)
    output_dir = args.output_root or root / pilot["execution"]["output_root"]
    if args.command == "extract":
        result: object = pilot_module.extract(pilot, root, output_dir, release_path=root / args.release, device=args.device)
    elif args.command == "run":
        result = pilot_module.run(pilot, output_dir, release_path=root / args.release, device=args.device, limit=args.limit)
    elif args.command == "readout":
        result = pilot_module.read(pilot, output_dir, args.comparator_root)
    else:
        result = pilot_module.diagnose(pilot, output_dir)
    print(json.dumps(result, indent=2, default=str))
    return result


if __name__ == "__main__":
    main()
