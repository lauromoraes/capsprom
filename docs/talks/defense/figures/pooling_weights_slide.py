"""Slide: pooling weights of the attention-pooling CapsProm (softmax) and SparseCapsProm (entmax-1.5)
on the same axes, so the sparsity shows without text.

Both rows apply their transform to the same illustrative logits over the primary capsules i of one
class j; the values are not measured. A result slide can swap them for weights read from a pilot T
checkpoint (CapsPromEfficient.record_weights / last_weights, shape [B, J, N]).

Usage: python pooling_weights_slide.py
Writes pooling_weights_slide_step1.pdf (softmax row only) and pooling_weights_slide.pdf (both rows).
"""
import math
import sys

sys.dont_write_bytecode = True
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "docs" / "thesis" / "figures"))
from architecture_series import *  # noqa: E402,F403

# illustrative logits: two promoter-element peaks (-35 and -10 boxes) over a flat background
N = 24
Z = [0.6 * (0.4 * math.sin(1.7 * i) + 2.6 * math.exp(-((i - 6) / 1.3) ** 2) + 3.2 * math.exp(-((i - 15) / 1.1) ** 2))
     for i in range(N)]


def softmax(z):
    e = [math.exp(v - max(z)) for v in z]
    return [v / sum(e) for v in e]


def entmax15(z):
    """alpha = 1.5: p_i = [z_i/2 - tau]_+^2 with sum 1; tau by bisection."""
    lo, hi = max(z) / 2 - 1, max(z) / 2
    for _ in range(100):
        tau = (lo + hi) / 2
        lo, hi = (tau, hi) if sum(max(0, v / 2 - tau) ** 2 for v in z) > 1 else (lo, tau)
    p = [max(0, v / 2 - tau) ** 2 for v in z]
    return [v / sum(p) for v in p]


SOFT, SPARSE = softmax(Z), entmax15(Z)
assert abs(sum(SOFT) - 1) < 1e-9 and abs(sum(SPARSE) - 1) < 1e-9
assert all(p > 0 for p in SOFT) and sum(p == 0 for p in SPARSE) >= N // 2  # dense vs mostly exact zeros

X0, STEP, BAR, HMAX = 150, 9.5, 7, 66  # same x positions and height scale in both rows
SCALE = HMAX / max(SOFT + SPARSE)


def row(base, p, name, rule):
    text(20, base - 22, name, size=T, weight="bold")
    mt(20, base - 8, rule, size=T, color=GRAY)
    for i, v in enumerate(p):
        x = X0 + i * STEP
        if v > 0:
            rect(x, base - v * SCALE, BAR, v * SCALE, fill=GRAY, stroke="none", rx=0)
        else:  # exact zero: an empty tick on the baseline
            rect(x, base - 1, BAR, 1, fill=BOX_LINE, stroke="none", rx=0)
    add(f'<line x1="{X0 - 3}" y1="{base + 0.5}" x2="{X0 + N * STEP}" y2="{base + 0.5}" stroke="{BOX_LINE}" stroke-width="0.8"/>')


def draw(both):
    H = 200 if both else 112
    begin(W, H, "Pooling weights, softmax and entmax-1.5")
    mt(X0 - 6, 22, "$a$_{$ji$}", size=T, anchor="end", color=GRAY)
    row(86, SOFT, "attention pooling", "softmax over $i$")
    if both:
        row(174, SPARSE, "SparseCapsProm", "entmax-1.5 over $i$")
    y = H - 6
    mt(X0 + N * STEP, y, "primary capsules $i$ →", size=T, anchor="end", color=GRAY)
    name = "pooling_weights_slide" if both else "pooling_weights_slide_step1"
    save(HERE, name, W, H, "Pooling weights, softmax and entmax-1.5")


draw(False)
draw(True)
