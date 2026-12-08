"""Backup slide: CapsProm variants tried at the tuned lock, marked on the tuned CapsProm overview.

1 RC weight sharing in stem and primary capsules (src/capsprom/models/capsprom_rc.py; pilots R, U)
2 primary-capsule pruning, 3 orthogonal votes, 4 full OrthCaps head (src/capsprom/models/capsprom_orth.py; pilot W)
Outcomes from the readouts (inner validation folds only): R-430 / R-565 (RC) and R-591 (pilot W).

Usage: python capsprom_variants_backup.py
"""
import re
import sys
from pathlib import Path

TALK = Path(__file__).resolve().parent
REPO = TALK.parents[3]
sys.argv[1:] = []  # the tuned generator reads argv[1] as its slide folder
sys.path.insert(0, str(REPO / "docs" / "thesis" / "figures"))
from capsprom_tuned_architecture import *  # noqa: E402,F403  (its overview() and the series style)

w = (REPO / "configs" / "modeling_pilot_w_v1.yaml").read_text(encoding="utf-8")
assert re.search(r"theta: 0\.9 ", w) and 'orthogonal_map="householder"' in w and "entmax 1.5" in w
r = (REPO / "configs" / "modeling_pilot_r_v1.yaml").read_text(encoding="utf-8")
assert "applied as W and RC(W)" in r and "applied as V and RC(V)" in r

VARIANTS = [  # badge position (x, dy from its row centre, row), name, outcome
    ((158, -27, 1), "RC weight sharing in stem and primary capsules", "not promoted"),
    ((286, -25, 1), "pruning of near-duplicate primary capsules", "not kept"),
    ((100, -24, 2), "orthogonal vote matrices **W**_{$ij$}", "not kept"),
    ((242, 20, 2), "2 + 3, entmax-1.5 pooling in place of routing", "not kept"),
]

H = 300
begin(W, H, "CapsProm variants tried at the tuned lock")
TOP = 12
end = overview(TOP)
for n, ((x, dy, row), _, _) in enumerate(VARIANTS, 1):
    badge(x, (TOP + 44 if row == 1 else TOP + 150) + dy, n, color=INK)
add(f'<line x1="14" y1="{end + 2}" x2="386" y2="{end + 2}" stroke="{PANEL_LINE}" stroke-width="0.8"/>')
for n, (_, name, outcome) in enumerate(VARIANTS, 1):
    y = end + 18 + 15 * (n - 1)
    badge(20, y - 4, n, color=INK)
    mt(32, y, name, size=T)
    mt(386, y, outcome, size=T, anchor="end", color=GRAY, style="italic")
save(TALK, "capsprom_variants_backup", W, H, "CapsProm variants tried at the tuned lock")
