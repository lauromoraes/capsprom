"""Descriptive readout of the routing ablation (E8 v2, thesis Exp 5): G3 refit v3 against the U arm.

Same unit, seeds, pins and statistics as the confirmatory contrasts (paired per seed, median per
dataset, median per dependency cluster, cluster bootstrap), read without a p-value (M-16, R-864).
Strategy A is the primary reading; strategy C and the rule (ii) sensitivity are reported beside it.
Writes outputs/routing_ablation_readout_v1.json (not committed).
"""

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from capsprom.confirmatory_contrasts import contrast, dataset_clusters  # noqa: E402
from capsprom.data.loading import sha256_file  # noqa: E402

CONTRACT = ROOT / "configs/confirmatory_contrasts_v2.yaml"
V3 = ROOT / "outputs/remote_snapshots/capsprom_g3_local_final_v3/test_return/outputs/capsprom_g3_local_final_v3/test/test_report.json"
U = ROOT / "outputs/remote_snapshots/capsprom_g3_routing_ablation_v2/test_return/test/test_report.json"
U_SHA = "1ccc6f48beda766c13ac898480f0a5cec2167aea4621b629d4cc5d394a5faba6"  # returned report (R-871)


def seeds(report, strategy, block="strategies"):
    out = {}
    for dataset, entry in report["datasets"].items():
        node = entry[block][strategy] if block == "strategies" else entry["rule_ii"]["strategies"][strategy]
        out[dataset] = {int(s): float(v["mcc"]) for s, v in node["seeds"].items()}
    return out


def main():
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    assert sha256_file(V3) == contract["inputs"]["g3_v3"]["sha256"]
    assert sha256_file(U) == U_SHA
    v3, u = json.loads(V3.read_text()), json.loads(U.read_text())
    assert u["contract_sha256"].startswith("1955cb0e") and u["release_sha256"].startswith("19518782")  # final_plan_sha256 there is a content digest, not the file pin
    clusters, primary = dataset_clusters(contract, ROOT)
    spec = {"experiment": "E8", "thesis_experiment": "Exp 5", "family": "descriptive (M-16)",
            "model_a": "g3_v3", "model_b": "u", "alpha": 1.0}
    result = {"u_report_sha256": sha256_file(U)}
    for label, strategy in (("A", "A"), ("C", "C")):
        scores = {"g3_v3": seeds(v3, strategy), "u": seeds(u, strategy)}
        r = contrast(f"e8_{label}", spec, scores, clusters, primary, contract["seeds"], contract["uncertainty"])
        for key in ("alpha", "rejected"):
            r.pop(key)
        r["summary"].pop("wilcoxon_two_sided_p", None)  # descriptive: no p-value is read (M-16)
        degenerate = {m: sum(abs(v) < 1e-12 for d in primary for v in sc[d].values()) for m, sc in scores.items()}
        r["mcc_zero_seed_runs"] = degenerate
        result[label] = r
    out = ROOT / "outputs/routing_ablation_readout_v1.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for label in ("A", "C"):
        s = result[label]["summary"]
        print(label, {k: s[k] for k in s if "p" != k[-1:]}, result[label]["cluster_interval"], result[label]["mcc_zero_seed_runs"])


if __name__ == "__main__":
    main()
