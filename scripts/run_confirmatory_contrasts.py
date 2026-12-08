"""Run the confirmatory contrasts of protocol v6 on returned test reports (configs/confirmatory_contrasts_v1.yaml)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from capsprom.confirmatory_contrasts import run


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, default=Path("configs/confirmatory_contrasts_v1.yaml"))
    parser.add_argument("--release", type=Path)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    report = run(args.contract, args.root, args.release)
    for name, entry in report["contrasts"].items():
        s = entry["summary"]
        print(json.dumps({"contrast": name, "alpha": entry["alpha"], "rejected": entry["rejected"],
                          "median": s["median_effect"], "p": s.get("wilcoxon_two_sided_p"),
                          "interval": entry["cluster_interval"]}))  # fmt: skip


if __name__ == "__main__":
    main()
