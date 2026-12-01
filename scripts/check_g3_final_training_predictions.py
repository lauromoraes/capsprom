"""Do the G3 local final fits predict both classes on their training rows? (R-440)

CPU only, training rows only, no training. For every strategy-A final checkpoint (36 locks x
10 seeds) it scores all rows of the contract-v2 training file the fit was trained on and
reports the predicted-positive fraction, training MCC, and mean class-capsule norms. A
collapsed model predicts one class for every row (fraction 0 or 1, MCC 0). Rows were seen in
training, so the MCC describes fit, never performance. No test file is opened.

Usage (in the G3 search run folder): python check_g3_final_training_predictions.py LOCKS OUT
"""

from __future__ import annotations

import csv
import glob
import json
import sys
from pathlib import Path

from sklearn.metrics import matthews_corrcoef

TRAINING = {"runner_contract_version": 7, "device": "cpu", "maximum_epochs": 50, "patience": 15}


def summarize(labels: list[int], predictions: list[int]) -> dict:
    positive = sum(predictions) / len(predictions)
    return {
        "rows": len(labels),
        "predicted_positive_fraction": positive,
        "training_mcc": float(matthews_corrcoef(labels, predictions)),
        "constant": positive in (0.0, 1.0),
    }


def main() -> None:
    import torch

    torch.set_num_threads(8)
    sys.path.insert(0, "src")
    from capsprom.canonical_neural import _canonical_training_config
    from capsprom.models.capsprom import binary_capsule_predictions
    from capsprom.neural_training import build_neural_model, encode_one_hot
    from capsprom.recon_global import model_contract

    locks = json.loads(Path(sys.argv[1]).read_text())["datasets"]
    out = Path(sys.argv[2])
    results = {}
    for dataset, lock in locks.items():
        (path,) = glob.glob(
            f"data/interim/prokaryotic_orig_common_training_v2/{dataset}/*-train.csv"
        )
        with open(path) as handle:
            data = list(csv.DictReader(handle))
        sequences, labels = [r["sequence"] for r in data], [int(r["label"]) for r in data]
        for checkpoint in sorted(
            glob.glob(f"outputs/capsprom_g3_local_final_v1/final/{dataset}/seed-*/best.pt")
        ):
            seed = int(checkpoint.split("seed-")[1].split("/")[0])
            settings = _canonical_training_config(
                model_contract("capsprom", lock["config"], TRAINING), seed, Path(checkpoint).parent
            )
            model = build_neural_model(settings)
            model.load_state_dict(
                torch.load(checkpoint, map_location="cpu", weights_only=False)["model_state"]
            )
            model.eval()
            predictions, norms = [], []
            with torch.no_grad():
                for i in range(0, len(sequences), 512):
                    x = encode_one_hot(sequences[i : i + 512], settings.capsule.sequence_length)
                    scores = model(x).scores
                    predictions += binary_capsule_predictions(scores)[1].tolist()
                    norms.append(scores)
            norms = torch.cat(norms)
            entry = summarize(labels, [int(p) for p in predictions])
            entry["capsule_norm_mean"] = norms.mean(dim=0).tolist()
            results.setdefault(dataset, {})[seed] = entry
            print(dataset, seed, json.dumps(entry), flush=True)
        out.write_text(json.dumps(results, indent=1))
    print(
        "done",
        sum(len(v) for v in results.values()),
        "constant",
        sum(e["constant"] for v in results.values() for e in v.values()),
    )


if __name__ == "__main__":
    main()
