"""R-441 scale measures on the best checkpoints of the stem normalization pilot (N0, F1; R-485).

CPU only, training rows only, no training. For every fold job of the completed plan it loads
the best checkpoint, rebuilds the arm's CapsProm, and scores all rows of the contract-v2
training file with `measure` of `diagnose_g3_stem_relu.py` (stem, primary capsules, routing).
For N0 arms it also reports the running variance of the fixed-scale stem normalization: the
raw stem scale that N0 divides out. No test file is opened.

Usage (from the pilot's snapshot folder, with this script and diagnose_g3_stem_relu.py beside
each other):
    python diagnose_stem_norm_pilot_scale.py OUTPUT_DIR RESULT_JSON
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, "src")
from diagnose_g3_stem_relu import measure  # noqa: E402

from capsprom.final_fit_pilot import FOLDS  # noqa: E402
from capsprom.modeling_pilot_q import fit_config, lock_capsule  # noqa: E402
from capsprom.models.capsprom import CapsProm  # noqa: E402
from capsprom.neural_training import encode_one_hot  # noqa: E402
from capsprom.recon_global import config_key  # noqa: E402
from capsprom.stem_norm_pilot import COLLAPSE_MCC, arm_capsule  # noqa: E402


def main() -> None:
    torch.set_num_threads(16)
    output, result_path = Path(sys.argv[1]), Path(sys.argv[2])
    plan = json.loads((output / "plan_state.json").read_text(encoding="utf-8"))
    datasets = {d["dataset_id"]: d for d in plan["datasets"]}
    results = json.loads(result_path.read_text()) if result_path.is_file() else []
    done = {(r["arm"], r["dataset_id"], r["seed"], r["fold"]) for r in results}
    rows: dict[str, torch.Tensor] = {}
    for unit in plan["units"]:
        dataset, arm, seed = datasets[unit["dataset_id"]], unit["arm"], int(unit["seed"])
        capsule = arm_capsule(lock_capsule(dataset["lock"]), arm)
        if dataset["dataset_id"] not in rows:
            rows.clear()  # one dataset's rows in memory at a time; the plan is grouped by block
            with open(dataset["files"]["train_path"], encoding="utf-8") as handle:
                sequences = [r["sequence"] for r in csv.DictReader(handle)]
            rows[dataset["dataset_id"]] = encode_one_hot(sequences, capsule.sequence_length)
        key = config_key(fit_config(dataset["lock"], arm, seed))
        for fold in FOLDS:
            if (arm, unit["dataset_id"], seed, fold) in done:
                continue
            path = (
                output
                / "units"
                / unit["key"]
                / "jobs"
                / key
                / unit["dataset_id"]
                / f"fold-{fold}"
                / "best.pt"
            )
            model = CapsProm(capsule)
            model.load_state_dict(
                torch.load(path, map_location="cpu", weights_only=False)["model_state"]
            )
            model.eval()
            entry = measure(model, rows[unit["dataset_id"]])
            job = unit["jobs"][f"fold{fold}"]
            entry.update(arm=arm, dataset_id=unit["dataset_id"], seed=seed, fold=fold,
                         best_validation_mcc=job["best_validation_mcc"], best_epoch=job["best_epoch"],
                         collapsed=float(job["best_validation_mcc"]) < COLLAPSE_MCC)  # fmt: skip
            if capsule.stem_normalization == "batch_fixed":
                variance = model.stem_normalization.running_var
                entry["stem_running_var_median"] = variance.median().item()
                entry["stem_running_rms"] = variance.mean().sqrt().item()
            results.append(entry)
            print(arm, unit["dataset_id"], seed, fold, json.dumps(entry), flush=True)
        tmp = result_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(results, indent=1))
        tmp.replace(result_path)  # atomic after each unit, so a restart resumes
    print("done", len(results))


if __name__ == "__main__":
    main()
