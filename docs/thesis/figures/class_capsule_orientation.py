"""Generate the class-capsule orientation figure for the thesis.

For each test record the trained tuned CapsProm produces two class capsules. This
figure drops their lengths, which the promoter score already reports, and asks what
their directions do. The reference direction is the mean direction of the records in
the longest length quartile: the mean over all records is dragged by short capsules,
whose direction is poorly determined, and panel C shows how much that matters.
Quantities and scope follow specs/representation_orientation_reading_v3.md.

Usage: python class_capsule_orientation.py
"""
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

from plot_style import FULL_WIDTH_IN, GRAY, INK, MUTED, apply_style, save

HERE = Path(__file__).resolve().parent
JOBS = (HERE.parents[2] / "outputs/remote_snapshots/class_capsule_representation_xa3_v1"
                          "/test/jobs/tuned_capsprom")
SEEDS = [13, 29, 42, 71, 101, 137, 173, 211, 251, 293]
SHOWN_SEED = 42
PERMUTATIONS = 1000
PANELS = [(r"CDBProm \textit{Anabaena} sp.", "cdbprom-anabaena-sp.orig-common-v1"),
          (r"iPro-MP 15 \textit{P. putida}", "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1")]
CAPSULE = {"promoter": "#00897B", "non-promoter": "#8E5FC2"}
INDEX = {"non-promoter": 0, "promoter": 1}


def unit(a):
    return a / np.linalg.norm(a)


def read(dataset, seed):
    f = np.load(JOBS / dataset / f"seed-{seed}-final/representation.npz")
    return f["representation"].astype(float), f["label"].astype(int), f["stored_score"]


def measure(dataset, seed, name, rng):
    """Directions of one class capsule, read against the longest quartile's direction."""
    vectors, labels, _ = read(dataset, seed)
    v = vectors[:, INDEX[name], :]
    length = np.linalg.norm(v, axis=1)
    u = v / length[:, None]
    longest = length > np.quantile(length, 0.75)
    references = {"longest quartile": unit(u[longest].mean(0)),
                  "length-weighted": unit((u * length[:, None]).mean(0)),
                  "mean direction": unit(u.mean(0))}
    angle = np.degrees(np.arccos(np.clip(u @ references["longest quartile"], -1, 1)))
    medians = {k: float(np.median(np.degrees(np.arccos(np.clip(u @ r, -1, 1)))))
               for k, r in references.items()}

    def gap(group):                      # angle between the mean directions of two groups
        a, b = u[longest][group == 1], u[longest][group == 0]
        if len(a) == 0 or len(b) == 0:
            return float("nan")
        return float(np.degrees(np.arccos(np.clip(unit(a.mean(0)) @ unit(b.mean(0)), -1, 1))))

    y = labels[longest]
    null = [gap(rng.permutation(y)) for _ in range(PERMUTATIONS)]
    return length, angle, medians, gap(y), float(np.nanpercentile(null, 95))


apply_style()
fig = plt.figure(figsize=(FULL_WIDTH_IN, 4.15))
top = fig.add_gridspec(1, 2, wspace=0.26, left=0.115, right=0.985, top=0.955, bottom=0.615)

for col, (title, dataset) in enumerate(PANELS):
    ax = fig.add_subplot(top[0, col])
    for name, colour in CAPSULE.items():
        length, angle, _, _, _ = measure(dataset, SHOWN_SEED, name, np.random.default_rng(42))
        ax.scatter(length, angle, s=1.6, c=colour, alpha=0.55, linewidths=0, rasterized=True)
    ax.set_ylim(0, 180)
    ax.set_yticks([0, 45, 90, 135, 180])
    ax.set_xlim(0, 1)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.set_xlabel(r"Capsule length $\lVert \mathbf{v}_c \rVert$")
    if col == 0:
        ax.set_ylabel(r"Angle to the reference ($^\circ$)")
    ax.set_title(title, fontsize=9, color=INK, pad=4)
    ax.text(-0.19 if col == 0 else -0.10, 1.14, r"\textbf{%s}" % "AB"[col],
            transform=ax.transAxes, fontsize=10, color=INK, va="top")
    for name, xy in (("promoter", (0.97, 0.80)), ("non-promoter", (0.97, 0.56))):
        ax.text(*xy, name, transform=ax.transAxes, ha="right", va="center",
                fontsize=7, color=CAPSULE[name])

rows = [(title, name) for title, _ in PANELS for name in ("promoter", "non-promoter")]
datasets = {title: ds for title, ds in PANELS}
stats = {(t, n): [measure(datasets[t], s, n, np.random.default_rng(42)) for s in SEEDS]
         for t, n in rows}
ypos = [3.9, 3.0, 1.3, 0.4]
REFS = ["longest quartile", "length-weighted", "mean direction"]
MARKERS = {"longest quartile": "o", "length-weighted": "s", "mean direction": "D"}

ax = fig.add_axes([0.155, 0.235, 0.40, 0.215])
for y, key in zip(ypos, rows):
    for ref in REFS:
        values = [m[ref] for _, _, m, _, _ in stats[key]]
        ax.plot(np.median(values), y, MARKERS[ref], ms=3.4, color=CAPSULE[key[1]],
                markeredgewidth=0)
    ax.hlines(y, min(np.median([m[r] for _, _, m, _, _ in stats[key]]) for r in REFS),
              max(np.median([m[r] for _, _, m, _, _ in stats[key]]) for r in REFS),
              color=CAPSULE[key[1]], linewidth=0.6, zorder=0)
ax.set_yticks(ypos)
ax.set_yticklabels([n for _, n in rows], fontsize=7)
for i in (0, 2):
    ax.text(0.5, ypos[i] + 0.52, rows[i][0], fontsize=7.5, color=GRAY, va="bottom")
ax.set_ylim(-0.3, 4.9)
ax.set_xlim(0, 30)
ax.grid(axis="x")
ax.set_axisbelow(True)
ax.set_xlabel(r"Median angle ($^\circ$), by reference direction")
ax.text(-0.30, 1.30, r"\textbf{C}", transform=ax.transAxes, fontsize=10, color=INK, va="top")
for ref, x in zip(REFS, (0.155, 0.300, 0.445)):
    fig.lines.append(plt.Line2D([x], [0.052], marker=MARKERS[ref], ms=3.4, color=MUTED,
                                transform=fig.transFigure, linestyle="none"))
    fig.text(x + 0.012, 0.052, ref, fontsize=6.5, color=MUTED, va="center")

ax = fig.add_axes([0.655, 0.235, 0.33, 0.215])
for y, key in zip(ypos, rows):
    observed = [g for _, _, _, g, _ in stats[key]]
    null95 = [p for _, _, _, _, p in stats[key]]
    ax.plot(observed, [y]*len(observed), "o", ms=2.6, color=CAPSULE[key[1]], alpha=0.65,
            markeredgewidth=0)
    ax.plot(np.median(null95), y, "|", ms=9, color=INK, markeredgewidth=1.0)
ax.set_yticks(ypos)
ax.set_yticklabels([n for _, n in rows], fontsize=7)
for i in (0, 2):
    ax.text(0.1, ypos[i] + 0.52, rows[i][0], fontsize=7.5, color=GRAY, va="bottom")
ax.set_ylim(-0.3, 4.9)
ax.set_xlim(0, 7)
ax.grid(axis="x")
ax.set_axisbelow(True)
ax.set_xlabel(r"Angle between class mean directions ($^\circ$)")
ax.text(-0.22, 1.30, r"\textbf{D}", transform=ax.transAxes, fontsize=10, color=INK, va="top")
fig.text(0.655, 0.052, r"$\mid$ 95th percentile of the permuted class labels",
         fontsize=6.5, color=MUTED, va="center")

save(fig, "class_capsule_orientation")
