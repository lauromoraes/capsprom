"""Generate the class-capsule orientation figure for the thesis.

For each test record the trained tuned CapsProm produces two class capsules. This
figure drops their lengths, which the promoter score already reports, and shows how
far each record's capsule direction sits from the mean direction of the same capsule
over the panel. Quantities and scope follow specs/representation_projection_protocol_v2.md.

Usage: python class_capsule_orientation.py
"""
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt

from plot_style import FULL_WIDTH_IN, GRAY, INK, apply_style, save

HERE = Path(__file__).resolve().parent
JOBS = (HERE.parents[2] / "outputs/remote_snapshots/class_capsule_representation_xa3_v1"
                          "/test/jobs/tuned_capsprom")
SEEDS = [13, 29, 42, 71, 101, 137, 173, 211, 251, 293]
SHOWN_SEED = 42  # fixed before the arrays existed
PANELS = [(r"CDBProm \textit{Anabaena} sp.", "cdbprom-anabaena-sp.orig-common-v1"),
          (r"iPro-MP 15 \textit{P. putida}", "ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1")]
CAPSULE = {"promoter": "#00897B", "non-promoter": "#8E5FC2"}  # class pair of the figure spec


def angles(dataset, seed):
    """Length and angle to the capsule's own mean direction, per record and capsule."""
    path = JOBS / dataset / f"seed-{seed}-final/representation.npz"
    vectors = np.load(path)["representation"].astype(float)
    out = {}
    for index, name in ((0, "non-promoter"), (1, "promoter")):
        length = np.linalg.norm(vectors[:, index, :], axis=1)
        unit = vectors[:, index, :] / length[:, None]
        mean_direction = unit.mean(0)
        mean_direction /= np.linalg.norm(mean_direction)
        out[name] = (length, np.degrees(np.arccos(np.clip(unit @ mean_direction, -1, 1))))
    return out


apply_style()
fig = plt.figure(figsize=(FULL_WIDTH_IN, 4.3))
gs = fig.add_gridspec(1, 2, wspace=0.26, left=0.115, right=0.985, top=0.925, bottom=0.56)

for col, (title, dataset) in enumerate(PANELS):
    ax = fig.add_subplot(gs[0, col])
    measured = angles(dataset, SHOWN_SEED)
    for name, colour in CAPSULE.items():
        length, angle = measured[name]
        ax.scatter(length, angle, s=1.6, c=colour, alpha=0.55, linewidths=0, rasterized=True)
    ax.set_ylim(0, 180)
    ax.set_yticks([0, 45, 90, 135, 180])
    ax.set_xlim(0, 1)
    ax.grid(axis="y")
    ax.set_axisbelow(True)
    ax.set_xlabel(r"Capsule length $\lVert \mathbf{v}_c \rVert$")
    if col == 0:
        ax.set_ylabel(r"Angle to the mean direction ($^\circ$)")
    ax.set_title(title, fontsize=9, color=INK, pad=4)
    ax.text(-0.19 if col == 0 else -0.10, 1.16, r"\textbf{%s}" % "AB"[col],
            transform=ax.transAxes, fontsize=10, color=INK, va="top")
    for name, xy in (("promoter", (0.97, 0.80)), ("non-promoter", (0.97, 0.56))):
        ax.text(*xy, name, transform=ax.transAxes, ha="right", va="center",
                fontsize=7, color=CAPSULE[name])

ax = fig.add_axes([0.155, 0.095, 0.828, 0.30])  # own left: the row labels are wide
rows = []
for title, dataset in PANELS:
    for name in ("promoter", "non-promoter"):
        rows.append((title, name, [float(np.median(angles(dataset, s)[name][1])) for s in SEEDS]))
ypos = [3.9, 3.0, 1.3, 0.4]  # a gap between the two panels, for their names
for y, (title, name, medians) in zip(ypos, rows):
    ax.hlines(y, min(medians), max(medians), color=CAPSULE[name], linewidth=0.9)
    ax.plot(medians, [y] * len(medians), "o", ms=2.6, color=CAPSULE[name],
            alpha=0.6, markeredgewidth=0)
    ax.plot(np.median(medians), y, "|", ms=9, color=INK, markeredgewidth=1.0)
for i in (0, 2):
    ax.text(0.3, ypos[i] + 0.52, rows[i][0], fontsize=7.5, color=GRAY, va="bottom")
ax.set_yticks(ypos)
ax.set_yticklabels([name for _, name, _ in rows], fontsize=7)
ax.set_ylim(-0.3, 4.9)
ax.set_xlabel(r"Median angle to the mean direction, one point per seed ($^\circ$)")
ax.set_xlim(0, 36)
ax.grid(axis="x")
ax.set_axisbelow(True)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.text(-0.115, 1.17, r"\textbf{C}", transform=ax.transAxes, fontsize=10, color=INK, va="top")

save(fig, "class_capsule_orientation")
