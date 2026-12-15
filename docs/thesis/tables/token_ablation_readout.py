"""Descriptive readout of the token-representation ablation (E9, thesis Exp 6): G3 refit v3 against
the three token arms, each at the same 36 locks and seeds.

Same unit, seeds, pins and statistics as the routing ablation readout (routing_ablation_readout.py),
read without a p-value (M-16, R-867). Strategy A is the primary reading; strategy C is reported
beside it. Writes outputs/token_ablation_readout_v1.json (not committed).
"""

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routing_ablation_readout import CONTRACT, ROOT, V3, seeds  # noqa: E402

from capsprom.confirmatory_contrasts import contrast, dataset_clusters  # noqa: E402
from capsprom.data.loading import sha256_file  # noqa: E402

# returned reports (R-952), each written by its own test release
ARMS = {
    "a1": ("capsprom_g3_token_ablation_a1_v1", "6f70a424", "b091d66c9508d748d3903f57945f97987325f2bce165898290e04f0f45702c53"),
    "a2": ("capsprom_g3_token_ablation_a2_v2", "b349b311", "83a1753288f390ed9d063e6efcb105a249086da445af3b12a30b0f7ab7ac02be"),
    "a3": ("capsprom_g3_token_ablation_a3_v1", "865e6d62", "a8b35a5a123534d082cdd60cd1911f919020c58c9b4ccb4af3a0adbf9710f17c"),
}


def report_path(folder: str) -> Path:
    return ROOT / f"outputs/remote_snapshots/{folder}/test_return/test/test_report.json"


def main():
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    assert sha256_file(V3) == contract["inputs"]["g3_v3"]["sha256"]
    v3 = json.loads(V3.read_text())
    clusters, primary = dataset_clusters(contract, ROOT)
    result = {}
    for arm, (folder, contract_prefix, digest) in ARMS.items():
        path = report_path(folder)
        assert sha256_file(path) == digest, f"{arm}: the returned report differs from the one read here"
        arm_report = json.loads(path.read_text())
        assert arm_report["contract_sha256"].startswith(contract_prefix)
        spec = {"experiment": f"E9 {arm.upper()}", "thesis_experiment": "Exp 6", "family": "descriptive (M-16)",
                "model_a": "g3_v3", "model_b": arm, "alpha": 1.0}
        result[arm] = {"report_sha256": digest}
        for label in ("A", "C"):
            scores = {"g3_v3": seeds(v3, label), arm: seeds(arm_report, label)}
            r = contrast(f"e9_{arm}_{label}", spec, scores, clusters, primary, contract["seeds"],
                         contract["uncertainty"])  # fmt: skip
            for key in ("alpha", "rejected"):
                r.pop(key)
            r["summary"].pop("wilcoxon_two_sided_p", None)  # descriptive: no p-value is read (M-16)
            r["mcc_zero_seed_runs"] = {m: sum(abs(v) < 1e-12 for d in primary for v in sc[d].values())
                                       for m, sc in scores.items()}  # fmt: skip
            result[arm][label] = r
    out = ROOT / "outputs/token_ablation_readout_v1.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for arm in ARMS:
        for label in ("A", "C"):
            s = result[arm][label]["summary"]
            print(arm, label, {k: s[k] for k in s if "p" != k[-1:]}, result[arm][label]["cluster_interval"],
                  result[arm][label]["mcc_zero_seed_runs"])  # fmt: skip


if __name__ == "__main__":
    main()
