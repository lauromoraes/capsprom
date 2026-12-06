"""Generate the dataset construction figure: from published sources to grouped partitions.

Sister figure of dependency_cluster_scheme.py. Labels are in English, like the thesis text;
the caption lives in dataset_construction_flow.tex (float and caption). Drawing helpers: schematic_svg.py.

Usage: python dataset_construction_flow.py
"""
from pathlib import Path

from schematic_svg import *  # noqa: F403  (drawing helpers and palette)

HERE = Path(__file__).resolve().parent
W, H = 640, 652
PW = 620  # panel width
L_NAVY = L_GRAY  # navy light fill of the spec

begin(W, H, "CapsProm: dataset construction, from sources to partitions")


def window_glyph(x, y, w, tss_frac, left, right, color):
    """A window bar with the TSS tick at its declared index."""
    rect(x, y, w, 8, fill="#FFFFFF", stroke=color, sw=1.1, rx=1)
    tx = round(x + w * tss_frac, 1)
    add(f'<line x1="{tx}" y1="{y - 5}" x2="{tx}" y2="{y + 13}" stroke="{RED}" stroke-width="1.6"/>')
    text(tx, y - 8, "TSS", size=BODY, anchor="middle", color=RED, weight="bold")
    text(x, y + 23, left, anchor="start", color=GRAY)
    text(x + w, y + 23, right, anchor="end", color=GRAY)


# ---------------------------------------------------------------- legend
data_flow([(14, 20), (44, 20)])
text(50, 24, "Record flow")
rect(164, 13, 14, 14, fill=L_TEAL, stroke=TEAL, rx=2)
text(184, 24, "Prokaryotes, 81 bp")
rect(304, 13, 14, 14, fill=L_NAVY, stroke=NAVY, rx=2)
text(324, 24, "Eukaryotes, 251 bp")
add(f'<line x1="10" y1="36" x2="630" y2="36" stroke="{PANEL_LINE}" stroke-width="1"/>')

# ---------------------------------------------------------------- panel A
panel(44, 282, "A", "From published sources to records", width=PW)
Y81, Y251 = 126, 228  # lane centres

box(18, 76, 130, 100, "Prokaryotes", ["CNNProm: 2", "CDBProm: 11", "iPro-MP: 23", "**36 datasets**"],
    fill=L_TEAL, stroke=TEAL)
box(18, 188, 130, 80, "Eukaryotes", ["CNNProm: 5", "human, mouse (2),", "*Arabidopsis* (2)"],
    fill=L_NAVY, stroke=NAVY)

box(162, 76, 106, 192, "Acquisition", ["published files", "SHA-256 checked", "", "**Harmonization**",
                                        "table per collection", "literal source", "label"])
# Mapping reads every harmonized record; cleaning runs afterwards, at the start of the build
# (map_coordinates.py, then rebuild_rows in build_grouped_domain_window_v4.py).
box(282, 76, 106, 192, "Mapping", ["exact search on", "both strands of the", "reference", "assembly", "",
                                    "TSS anchor", "verified"])
box(402, 76, 106, 192, "Cleaning", ["declared length", "label collisions", "within-class",
                                     "duplicates", "A, C, G and T only", "", "record removed,", "never cropped"])

rect(522, 76, 100, 100, fill=L_TEAL, stroke=TEAL, rx=4)
text(572, 94, "81-bp window", size=HEAD, weight="bold", anchor="middle")
window_glyph(534, 136, 76, 60 / 80, "−60", "+20", TEAL)
rect(522, 188, 100, 80, fill=L_NAVY, stroke=NAVY, rx=4)
text(572, 206, "251-bp window", size=HEAD, weight="bold", anchor="middle")
window_glyph(534, 238, 76, 200 / 250, "−200", "+50", NAVY)

for y in (Y81, Y251):
    for x1, x2 in ((148, 162), (268, 282), (388, 402), (508, 522)):
        data_flow([(x1, y), (x2, y)])


# ---------------------------------------------------------------- panel B
# Panel B is laid out in its original coordinates and moved up by 52 units.
add('<g transform="translate(0,-52)">')
panel(346, 696, "B", "Homology groups, grouped split and dataset variants", width=PW)

box(18, 386, 100, 56, "Records", ["cleaned,", "per dataset"])
data_flow([(118, 414), (132, 414)])

rect(132, 380, 180, 152, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(222, 397, "Homology groups", size=HEAD, weight="bold", anchor="middle")
lines(222, 413, ["edges within the dataset:", "MMseqs2: id. and cov. ≥ 0.80", "Hamming ≤ ⌊0.20·L⌋, both strands",
                 "genome overlap"], anchor="middle", color=GRAY)
# Toy graph: three connected components, one colour each.
nodes = {"a": (170, 478), "b": (186, 466), "c": (190, 488), "d": (222, 470), "e": (238, 484),
         "f": (226, 490), "g": (262, 472), "h": (276, 488)}
edges = [("a", "b"), ("b", "c"), ("a", "c"), ("d", "e"), ("e", "f"), ("g", "h")]
for u, v in edges:
    (x1, y1), (x2, y2) = nodes[u], nodes[v]
    add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{GRAY}" stroke-width="1"/>')
for k, (x, y) in nodes.items():
    col = GRAY  # groups differ by position; teal, orange and purple have reserved roles
    add(f'<circle cx="{x}" cy="{y}" r="4.2" fill="{col}"/>')
lines(222, 510, ["group = connected component", "(at most 20% of the dataset)"], anchor="middle", color=GRAY)

data_flow([(312, 456), (326, 456)])
rect(326, 380, 150, 152, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(401, 397, "Grouped split", size=HEAD, weight="bold", anchor="middle")
rect(339, 406, 124, 16, fill="#F7E4E4", stroke=RED, sw=0.9, rx=2)
text(401, 418, "test: 20% of the groups", anchor="middle", color=RED, weight="bold")
text(401, 440, "training: 5 inner folds", anchor="middle", color=GRAY)
folds(339, 448, "D", NAVY, L_GRAY)
lines(401, 482, ["seed 42; no edge", "links different", "partitions or folds"], anchor="middle", color=GRAY)

data_flow([(476, 418), (490, 418)])
data_flow([(476, 494), (490, 494)])
box(490, 380, 132, 70, "Published", ["source-provided negatives", "local training,", "fine-tuning and test"])
box(490, 458, 132, 74, "Reconstructed", ["positives + genomic", "GC-matched", "negatives"])

# The audit runs last, on both variants of every dataset.
data_flow([(556, 532), (556, 546)])
rect(18, 546, 604, 40, fill="#FFFFFF", stroke=BOX_LINE, rx=4)
text(28, 562, "**Independent audit**, per dataset and variant: separate code recomputes provenance, exact loci "
              "and pairs", color=INK)
text(28, 577, "across partitions or groups, reading no model output. **Eligibility:** alphabet, collisions, "
              "class semantics, organism, TSS anchor.", color=INK)

lines(18, 604, ["**Genomic GC-matched negatives** (81 bp): same assembly, contig and strand as the positive; "
                "|ΔGC| ≤ 4 bases;",
                "more than 100 bp from any known TSS and outside the source-provided negatives. Each inherits "
                "its positive's group",
                "and partition and is swapped until no edge links partitions. Uses: pre-training, "
                "leave-one-cluster-out test and",
                "global configuration on reconstructed data."],
      color=GRAY)
lines(18, 664, ["**251 bp:** primary reading on reconstructed datasets, both classes re-read from hg38, mm10 and "
                "TAIR10; published",
                "datasets alongside, on the common records; GC-matched negatives at 251 bp are planned. The two "
                "domains are never combined."],
      color=GRAY)

add("</g>")

save(HERE, "dataset_construction_flow", W, H, "CapsProm: dataset construction")
