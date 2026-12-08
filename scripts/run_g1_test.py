"""Test stage of the local G1 (CNNProm) contracts (capsprom.g1_test).

  fold-hashes: hash the inner-fold best checkpoints of a completed G1 plan into a manifest the
               test release pins; reads no evaluation file.
  test:        score the test panels with strategy A and sensitivity C and write the report; needs
               a release that opens external_test_enabled of the contract alone.

Run from the repository root with PYTHONPATH=src.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom import g1_test, g3_test, recon_test
from capsprom.state import write_json_atomic


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    hashes = commands.add_parser("fold-hashes")
    hashes.add_argument("--contract", type=Path, required=True)
    hashes.add_argument("--output-dir", type=Path, required=True)
    hashes.add_argument("--manifest", type=Path, required=True)
    test = commands.add_parser("test")
    test.add_argument("--contract", type=Path, required=True)
    test.add_argument("--release", type=Path)
    test.add_argument("--output-dir", type=Path, required=True)
    test.add_argument("--device", default="cuda")
    test.add_argument("--max-jobs", type=int)
    args = parser.parse_args(argv)
    root = Path.cwd()
    if args.command == "fold-hashes":
        manifest = g1_test.fold_checkpoint_hashes(args.contract, args.output_dir)
        write_json_atomic(args.manifest, manifest)
        result = {"contract": manifest["contract"], "checkpoints": len(manifest["checkpoints"])}
    else:
        stage = recon_test.apply(g1_test.load_g1_test_stage(args.contract, root, args.release, args.output_dir),
                                 root, args.release)
        import yaml

        contract = yaml.safe_load(args.contract.read_text(encoding="utf-8"))
        plan = g3_test.run_test_scoring(stage, g1_test.cnnprom_predictor(contract, device=args.device),
                                        max_jobs=args.max_jobs)  # fmt: skip
        counts: dict[str, int] = {}
        for job in plan["jobs"]:
            counts[job["status"]] = counts.get(job["status"], 0) + 1
        result = {"test_jobs": counts, "test_partitions_read": plan["test_partitions_read"]}
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
