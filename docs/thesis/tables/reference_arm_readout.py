"""Descriptive readout of the reference arm (E5, thesis Exp 4 exploratory part): G3 refit v3 against
the published CapsProm reference form, both under the G3 refit v3 protocol.

Same unit, seeds, pins and statistics as the routing ablation readout (routing_ablation_readout.py),
read without a p-value (M-16, R-865). Writes outputs/reference_arm_readout_v1.json (not committed).
"""

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from routing_ablation_readout import CONTRACT, ROOT, V3, seeds  # noqa: E402

from capsprom.confirmatory_contrasts import contrast, dataset_clusters  # noqa: E402
from capsprom.data.loading import sha256_file  # noqa: E402

REF = ROOT / "outputs/remote_snapshots/capsprom_g3_reference_arm_v1/test_return/outputs/capsprom_g3_reference_arm_v1/test/test_report.json"
REF_SHA = "4ec45a88e63a22b0484cde25db270ef67af40c7feb5c6213c39554d8d75303e1"  # returned report (R-876)


def main():
    contract = yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))
    assert sha256_file(V3) == contract["inputs"]["g3_v3"]["sha256"]
    assert sha256_file(REF) == REF_SHA
    v3, ref = json.loads(V3.read_text()), json.loads(REF.read_text())
    assert ref["contract_sha256"].startswith("504a12ba") and ref["release_sha256"].startswith("305607aa")
    clusters, primary = dataset_clusters(contract, ROOT)
    spec = {"experiment": "E5", "thesis_experiment": "Exp 4 (exploratory)", "family": "descriptive (M-16)",
            "model_a": "g3_v3", "model_b": "reference", "alpha": 1.0}
    result = {"reference_report_sha256": REF_SHA}
    for label in ("A", "C"):
        scores = {"g3_v3": seeds(v3, label), "reference": seeds(ref, label)}
        r = contrast(f"e5_{label}", spec, scores, clusters, primary, contract["seeds"], contract["uncertainty"])
        for key in ("alpha", "rejected"):
            r.pop(key)
        r["summary"].pop("wilcoxon_two_sided_p", None)  # descriptive: no p-value is read (M-16)
        r["mcc_zero_seed_runs"] = {m: sum(abs(v) < 1e-12 for d in primary for v in sc[d].values()) for m, sc in scores.items()}
        result[label] = r
    out = ROOT / "outputs/reference_arm_readout_v1.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    for label in ("A", "C"):
        s = result[label]["summary"]
        print(label, {k: s[k] for k in s if "p" != k[-1:]}, result[label]["cluster_interval"], result[label]["mcc_zero_seed_runs"])


if __name__ == "__main__":
    main()
