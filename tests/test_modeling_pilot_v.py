from capsprom.modeling_pilot_v import divergent_exclusions, positive_tss


def test_positive_tss_places_single_loci_and_reports_the_rest():
    loci = {
        "a": [("c1", 100, 181, "+")],
        "b": [("c1", 100, 181, "-")],
        "amb": [("c1", 0, 81, "+"), ("c1", 500, 581, "+")],
    }
    placed, unplaced = positive_tss([("a", 60), ("b", 60), ("amb", 60), ("none", 60)], loci)
    assert placed == {"a": ("c1", 160, "+"), "b": ("c1", 120, "-")}
    assert unplaced == ["amb", "none"]


def test_divergent_exclusions_needs_opposite_strand_same_contig_within_window():
    tss = {
        "p": ("c1", 1000, "+"),
        "q": ("c1", 1018, "-"),  # opposite strand, 18 bp: divergent partner of p
        "same": ("c1", 980, "+"),  # same strand as p, 20 bp away: not a partner; q is 38 bp away
        "far": ("c1", 2000, "+"),
        "far_partner": ("c1", 2026, "-"),  # 26 bp: outside the window
        "other_contig": ("c2", 1000, "+"),
        "edge": ("c1", 5000, "+"),
        "edge_partner": ("c1", 4975, "-"),  # exactly 25 bp: inside
    }
    train = ["p", "same", "far", "other_contig", "edge", "unplaced"]
    assert divergent_exclusions(train, tss) == ["edge", "p"]
    # a partner outside the training rows still excludes; only training positives are listed
    assert divergent_exclusions(["q"], tss) == ["q"]
