"""Print the rows of Table tab:results-local-comparison (chapter 8): per-dataset test MCC of Experiments 1, 2 and 4.

Inputs are the returned test reports and the confirmatory contrast report pinned by
configs/confirmatory_contrasts_v1.yaml (R-855); run from the repository root.
"""

import json
from pathlib import Path

import yaml

ROOT = Path(".")
contract = yaml.safe_load((ROOT / "configs/confirmatory_contrasts_v2.yaml").read_text())  # v1 inputs plus the matched CNN
inputs = {k: json.loads((ROOT / v["path"]).read_text()) for k, v in contract["inputs"].items()}
contrast = json.loads((ROOT / "outputs/confirmatory_contrasts_v1/report.json").read_text())["contrasts"]
training = yaml.safe_load((ROOT / "configs/prokaryotic_orig_common_training_v2.yaml").read_text())

SOURCE = {"cdbprom": "CDBProm", "cnnprom": "CNNProm", "ipro": "iPro-MP"}


def organism(collection: str) -> str:
    words = collection.split("-")
    if words[0] == "ipro":  # ipro-mp-NN-genus-species-strain...
        words = words[3:]
    else:
        words = words[1:]
    if words and words[0] == "ecoli":
        return r"\textit{E. coli} $\sigma^{70}$"
    if words and words[0] == "bacillus" and words[1:2] == ["subtilis"] and collection.startswith("cnnprom"):
        return r"\textit{B. subtilis}"
    genus, rest = words[0].capitalize(), words[1:]
    species = rest[0] if rest else ""
    if species in ("sp", ""):
        return rf"\textit{{{genus}}} sp."
    return rf"\textit{{{genus[0]}. {species}}}"


def g1_mcc(dataset: str) -> float:
    for name in ("g1_table2_ecoli", "g1_table2_bacillus", "g1_usual"):
        if dataset in inputs[name]["datasets"]:
            return inputs[name]["datasets"][dataset]["strategies"]["A"]["seed_median"]["mcc"]
    raise KeyError(dataset)


rows = []
for entry in training["data"]["established"]["datasets"]:
    if entry["analysis_scope"] != "primary":
        continue
    d = entry["collection_id"] + ".orig-common-v1"
    g0 = inputs["g0_test"]["datasets"][d]["families"]
    best = inputs["g0_grid"]["locks"][d]["best_member"]
    g3 = inputs["g3_v3"]["datasets"][d]["strategies"]["A"]["seed_median"]
    lr = g0["logistic_regression"]["seeds"]["42"]["mcc"]  # deterministic, one seed
    xgb = g0["xgboost"]["seed_median"]["mcc"]
    c = entry["collection_id"]
    src = f"iPro-MP {c.split('-')[2]}" if c.startswith("ipro") else SOURCE[c.split("-")[0]]
    rows.append((src, organism(entry["collection_id"]),
                 lr, xgb, "LR" if best == "logistic_regression" else "XGB", g1_mcc(d),
                 inputs["g2a"]["datasets"][d]["strategies"]["A"]["seed_median"]["mcc"], g3["mcc"],
                 contrast["e3"]["dataset_effects"][d], contrast["e5"]["dataset_effects"][d]))  # fmt: skip

lines = []
for src, org, lr, xgb, best, g1, g2a, g3, e3, e5 in rows:
    lr_s, xgb_s = (rf"\textbf{{{v:.3f}}}" if tag == best else f"{v:.3f}" for v, tag in ((lr, "LR"), (xgb, "XGB")))
    lines.append(f"{src} & {org} & {lr_s} & {xgb_s} & {g1:.3f} & {g2a:.3f} & {g3:.3f} & ${e3:+.3f}$ & ${e5:+.3f}$ \\\\")

print("\n".join(lines))

