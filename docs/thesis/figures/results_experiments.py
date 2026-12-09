"""Results of Experiments 1 to 4 and the negative-control reading (chapter 8; Template C): three figures.

Usage (repository root): python docs/thesis/figures/results_experiments.py
Inputs: the returned test reports pinned by configs/confirmatory_contrasts_v2.yaml, the two
confirmatory contrast reports, and the recon-panel readouts. Test MCC, strategy A, median
over seeds per dataset; nothing here is used for selection.
"""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tables"))
from plot_style import FULL_WIDTH_IN, GRID, INK, MODEL, MUTED, NAVY, apply_style, save  # noqa: E402

REPO = HERE.parents[2]
contract = yaml.safe_load((REPO / "configs/confirmatory_contrasts_v2.yaml").read_text())
inputs = {k: json.loads((REPO / v["path"]).read_text()) for k, v in contract["inputs"].items()}
c1 = json.loads((REPO / "outputs/confirmatory_contrasts_v1/report.json").read_text())["contrasts"]
c2 = json.loads((REPO / "outputs/confirmatory_contrasts_v2/report.json").read_text())["contrasts"]
training = yaml.safe_load((REPO / "configs/prokaryotic_orig_common_training_v2.yaml").read_text())
SNAP = REPO / "outputs/remote_snapshots"
sys.path.insert(0, str(REPO / "src"))
from capsprom.confirmatory_contrasts import dataset_clusters  # noqa: E402

CLUSTER, PRIMARY = dataset_clusters(contract, REPO)
recon = {}
for f in ("capsprom_g3_local_final_v3/test_recon_return/recon_panel_reading_v1/report_g3_g1.json",
          "capsprom_g2a_local_final_v1/test_recon_return/recon_panel_reading_v1/report_g2a.json",
          "g0_local_grid_v2/test_recon_return/report_g0.json"):
    recon.update(json.loads((SNAP / f).read_text())["models"])

CAPS, CNN, MATCHED, CLASSIC = (MODEL[k] for k in ("tuned CapsProm", "CNNProm", "parameter-matched CNN",
                                                    "classical baselines"))
SOURCE = {"cdbprom": "CDBProm", "cnnprom": "CNNProm", "ipro": "iPro-MP"}


def organism(collection):
    words = collection.split("-")
    words = words[3:] if words[0] == "ipro" else words[1:]
    if words[0] == "ecoli":
        return r"\textit{E. coli} $\sigma^{70}$"
    if words[0] == "bacillus" and words[1:2] == ["subtilis"] and collection.startswith("cnnprom"):
        return r"\textit{B. subtilis}"
    genus, rest = words[0].capitalize(), words[1:]
    species = rest[0] if rest else ""
    if species in ("sp", ""):
        return rf"\textit{{{genus}}} sp."
    return rf"\textit{{{genus[0]}. {species}}}"


def g1_mcc(d):
    for name in ("g1_table2_ecoli", "g1_table2_bacillus", "g1_usual"):
        if d in inputs[name]["datasets"]:
            return inputs[name]["datasets"][d]["strategies"]["A"]["seed_median"]["mcc"]
    raise KeyError(d)


rows = []
for entry in training["data"]["established"]["datasets"]:
    if entry["analysis_scope"] != "primary":
        continue
    c = entry["collection_id"]
    d = c + ".orig-common-v1"
    g0 = inputs["g0_test"]["datasets"][d]["families"]
    src = f"iPro-MP {c.split('-')[2]}" if c.startswith("ipro") else SOURCE[c.split("-")[0]]
    rows.append({"label": f"{src}, {organism(c)}", "d": d,
                 "lr": g0["logistic_regression"]["seeds"]["42"]["mcc"], "xgb": g0["xgboost"]["seed_median"]["mcc"],
                 "g1": g1_mcc(d), "g2a": inputs["g2a"]["datasets"][d]["strategies"]["A"]["seed_median"]["mcc"],
                 "g3": inputs["g3_v3"]["datasets"][d]["strategies"]["A"]["seed_median"]["mcc"]})
assert len(rows) == 30, len(rows)
# Numbers the text states (chapter 8): medians of Table tab:results-local-comparison.
assert round(float(np.median([r["g3"] for r in rows])), 3) == 0.822
assert round(float(np.median([r["g1"] for r in rows])), 3) == 0.798


def panel_title(ax, letter, title):
    ax.set_title(rf"{{\fontsize{{10}}{{12}}\selectfont\textbf{{{letter}}}}}\enspace\textbf{{{title}}}",
                 color=NAVY, fontsize=9, loc="left")


def contrasts_figure():
    spec = [  # (label, contrast, comparator color, marker)
        ("vs CNNProm\n(Experiment 2)", c1["e3"], CNN, "s"),
        ("vs matched CNN\n(Experiment 3)", c2["e4"], MATCHED, "D"),
        ("vs classical\n(Experiment 4)", c1["e5"], CLASSIC, "^"),
    ]
    assert round(spec[0][1]["summary"]["median_effect"], 3) == 0.033
    assert round(spec[1][1]["summary"]["median_effect"], 3) == 0.017
    assert round(spec[2][1]["summary"]["median_effect"], 3) == 0.327
    assert [round(x, 3) for x in spec[0][1]["cluster_interval"]] == [0.021, 0.041]
    assert [round(x, 3) for x in spec[1][1]["cluster_interval"]] == [0.010, 0.025]
    assert [round(x, 3) for x in spec[2][1]["cluster_interval"]] == [0.248, 0.390]
    fig, axes = plt.subplots(1, 2, figsize=(FULL_WIDTH_IN, 2.1), layout="constrained",
                             gridspec_kw={"width_ratios": [1.45, 1]})
    rng = np.random.default_rng(7)
    for ax, part, letter, title in ((axes[0], spec[:2], "A", "Neural comparators"),
                                    (axes[1], spec[2:], "B", "Classical baseline")):
        for y, (label, con, color, marker) in enumerate(reversed(part)):
            eff = np.array(list(con["cluster_effects"].values()))
            jitter = rng.uniform(-0.17, 0.17, eff.size)
            ax.scatter(eff, y + jitter, s=11, marker=marker, facecolor="white", edgecolor=color, linewidth=0.7,
                       alpha=0.75, zorder=2)
            med, (lo, hi) = con["summary"]["median_effect"], con["cluster_interval"]
            ax.errorbar(med, y, xerr=[[med - lo], [hi - med]], fmt="|", markersize=14, markeredgewidth=1.6,
                        color=INK, ecolor=INK, elinewidth=1.0, capsize=3, zorder=3)
            s = con["summary"]
            ax.text(0.98, y + 0.27, rf"\textit{{median}} ${med:+.3f}$\textit{{; {s['wins']} of {s['cluster_count']} positive}}",
                    transform=ax.get_yaxis_transform(), ha="right", va="bottom", fontsize=7, color=MUTED)
        ax.set_yticks(range(len(part)), [p[0] for p in reversed(part)])
        ax.set_ylim(-0.45, len(part) - 0.2)
        ax.axvline(0, color=MUTED, linewidth=0.6, zorder=1)
        ax.grid(axis="x")
        ax.set_axisbelow(True)
        ax.tick_params(axis="y", length=0)
        ax.set_xlabel(r"$\Delta$MCC (tuned CapsProm $-$ comparator)" if letter == "A" else r"$\Delta$MCC")
        panel_title(ax, letter, title)
    axes[0].set_xlim(-0.02, 0.14)
    axes[1].set_xlim(-0.05, 0.75)
    assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
    save(fig, "results_contrasts")


def local_mcc_figure():
    order = sorted(rows, key=lambda r: r["g3"])
    fig, ax = plt.subplots(figsize=(FULL_WIDTH_IN, 5.0), layout="constrained")
    y = np.arange(len(order))
    series = [("lr", "logistic regression", CLASSIC, "^", True), ("xgb", "XGBoost", CLASSIC, "v", True),
              ("g1", "CNNProm", CNN, "s", False), ("g2a", "parameter-matched CNN", MATCHED, "D", False),
              ("g3", "tuned CapsProm", CAPS, "o", False)]
    for r_y, r in zip(y, order):
        vals = [r[k] for k, *_ in series]
        ax.plot([min(vals), max(vals)], [r_y, r_y], color=GRID, linewidth=0.8, zorder=1)
    for key, name, color, marker, hollow in series:
        ax.scatter([r[key] for r in order], y, s=16 if key == "g3" else 13, marker=marker, label=name,
                   facecolor="white" if hollow else color, edgecolor=color, linewidth=0.8, zorder=3)
    ax.set_yticks(y, [r["label"] for r in order])
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.7, len(order) - 0.3)
    ax.set_xlim(-0.05, 1.0)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_xlabel("Test MCC (median over seeds)")
    fig.legend(loc="outside upper center", ncol=5, handletextpad=0.2, columnspacing=0.9)
    assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
    save(fig, "results_local_mcc")


def negative_control_figure():
    spec = [("tuned CapsProm", "g3_v3", CAPS, "o", False), ("parameter-matched CNN", "g2a", MATCHED, "D", False),
            ("CNNProm", "g1", CNN, "s", False), ("classical baseline", "g0_best", CLASSIC, "^", True)]
    expected = {"g3_v3": 0.054, "g2a": 0.043, "g1": 0.050, "g0_best": 0.227}
    fig, ax = plt.subplots(figsize=(FULL_WIDTH_IN, 2.1), layout="constrained")
    rng = np.random.default_rng(11)
    for y, (name, key, color, marker, hollow) in enumerate(reversed(spec)):
        p = recon[key]["primary_mcc_drop"]
        assert round(p["median_effect"], 3) == expected[key], (key, p["median_effect"])
        by_cluster = {}
        for d, v in p["dataset_drops"].items():
            by_cluster.setdefault(CLUSTER[d], []).append(v)
        drops = np.array([np.median(v) for v in by_cluster.values()])
        assert drops.size == p["cluster_count"] == 24
        assert round(float(np.median(drops)), 6) == round(p["median_effect"], 6)
        ax.scatter(drops, y + rng.uniform(-0.17, 0.17, drops.size), s=11, marker=marker, facecolor="white",
                   edgecolor=color, linewidth=0.7, zorder=2)
        med, (lo, hi) = p["median_effect"], p["interval"]
        ax.errorbar(med, y, xerr=[[med - lo], [hi - med]], fmt="|", markersize=14, markeredgewidth=1.6,
                    color=INK, ecolor=INK, elinewidth=1.0, capsize=3, zorder=3)
        ax.annotate(rf"${med:.3f}$\textit{{; {p['drops_positive']} of {p['cluster_count']} clusters drop}}",
                    (hi, y + 0.3), xytext=(4, 2), textcoords="offset points", ha="left", va="bottom", fontsize=7,
                    color=MUTED)
    ax.set_yticks(range(len(spec)), [s[0] for s in reversed(spec)])
    ax.tick_params(axis="y", length=0)
    ax.set_ylim(-0.6, len(spec) - 0.3)
    ax.axvline(0, color=MUTED, linewidth=0.6, zorder=1)
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_xlabel(r"MCC drop (MCC with source negatives $-$ MCC with genomic negatives)")
    assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
    save(fig, "results_negative_control")


def other_metrics_figure():
    """Per-dataset differences in descriptive metrics (Table tab:results-other-metrics); no interval, no test."""
    metrics = json.loads((REPO / "outputs/descriptive_test_metrics_v1.json").read_text())
    rows_ = [("AUROC", "AUROC"), ("AUPRC", "AUPRC"), ("Sens", "Sensitivity"), ("Spec", "Specificity"),
             ("F1", "F1"), ("BAcc", "Balanced accuracy"), ("MCC", "MCC")]
    # Ranking metrics at the top, threshold metrics below with a gap between the groups.
    ypos = {key: -(i + (0.6 if i >= 2 else 0)) for i, (key, _) in enumerate(rows_)}
    expected = {("CNNProm", "AUROC"): 0.003, ("CNNProm", "Sens"): 0.016, ("CNNProm", "Spec"): 0.011,
                ("CNNProm", "F1"): 0.020, ("CNNProm", "BAcc"): 0.016, ("Matched CNN", "AUPRC"): -0.002,
                ("Matched CNN", "Sens"): 0.011, ("Matched CNN", "Spec"): 0.005}
    fig, axes = plt.subplots(1, 2, figsize=(FULL_WIDTH_IN, 2.9), layout="constrained", sharey=True, sharex=True)
    rng = np.random.default_rng(13)
    caps = metrics["CapsProm"]
    assert len(caps) == 30
    for ax, (other, title, color, marker), letter in zip(
            axes, [("CNNProm", "vs CNNProm", CNN, "s"), ("Matched CNN", "vs matched CNN", MATCHED, "D")], "AB"):
        for key, _ in rows_:
            diff = np.array([caps[d][key] - metrics[other][d][key] for d in caps])
            med = float(np.median(diff))
            if (other, key) in expected:
                assert round(med, 3) == expected[(other, key)], (other, key, med)
            y = ypos[key]
            ax.scatter(diff, y + rng.uniform(-0.2, 0.2, diff.size), s=10, marker=marker, facecolor="white",
                       edgecolor=color, linewidth=0.7, alpha=0.75, zorder=2)
            ax.plot([med, med], [y - 0.32, y + 0.32], color=INK, linewidth=1.6, zorder=3)
            ax.text(0.99, y, f"{int((diff > 0).sum())}/30", transform=ax.get_yaxis_transform(), ha="right",
                    va="center", fontsize=7, color=MUTED)
        ax.axvline(0, color=MUTED, linewidth=0.6, zorder=1)
        ax.axhline(-1.8, color=GRID, linewidth=0.6, zorder=1)
        ax.grid(axis="x")
        ax.set_axisbelow(True)
        ax.tick_params(axis="y", length=0)
        panel_title(ax, letter, title)
        ax.set_xlabel(r"Difference, tuned CapsProm $-$ comparator")
    axes[0].set_yticks(list(ypos.values()), [label for _, label in rows_])
    axes[0].set_xlim(-0.04, 0.135)
    axes[0].set_ylim(min(ypos.values()) - 0.5, 0.5)
    assert abs(fig.get_size_inches()[0] - FULL_WIDTH_IN) < 1e-9
    save(fig, "results_other_metrics")


if __name__ == "__main__":
    apply_style()
    contrasts_figure()
    local_mcc_figure()
    negative_control_figure()
    other_metrics_figure()
