"""Report MCC at a common prevalence, so panels of different class ratios compare.

Reads a descriptive metrics file holding ``Sens``, ``Spec`` and ``Prev`` per
dataset and model, and prints the reported MCC beside the MCC the same
sensitivity and specificity would give at ``TARGET_PREVALENCE``.
"""

import json
import statistics
import sys
from pathlib import Path

from capsprom.evaluation import mcc_at_prevalence

TARGET_PREVALENCE = 0.5
DEFAULT_PATH = Path("outputs/descriptive_test_metrics_v1.json")


def report(path: Path, target: float = TARGET_PREVALENCE) -> None:
    metrics = json.loads(path.read_text(encoding="utf-8"))
    print(f"{path} | MCC at prevalence {target}\n")
    print(f"{'model':<14}{'reported':>10}{'adjusted':>10}{'shift':>9}   (medians)")
    deviations = []
    for model, panels in metrics.items():
        reported, adjusted = [], []
        for panel in panels.values():
            reported.append(panel["MCC"])
            adjusted.append(mcc_at_prevalence(panel["Sens"], panel["Spec"], target))
            if abs(panel["Prev"] - target) < 1e-3:
                # Already at the target, so the adjustment is a no-op and any
                # difference is the cost of rebuilding MCC from aggregated rates.
                deviations.append(abs(adjusted[-1] - reported[-1]))
        shift = statistics.median(adjusted) - statistics.median(reported)
        print(
            f"{model:<14}{statistics.median(reported):10.3f}"
            f"{statistics.median(adjusted):10.3f}{shift:+9.3f}"
        )
    if deviations:
        print(
            f"\nReconstruction error over {len(deviations)} model-panel pairs already at "
            f"the target: "
            f"max {max(deviations):.4f}. A shift smaller than this is not readable."
        )


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH)
