import gzip

import numpy as np

from capsprom.eda import eligible_scope as es
from capsprom.eda import panel_analysis as pa


def test_information_content_spans_zero_to_two_bits() -> None:
    frequencies = np.array([[1.0, 0, 0, 0], [0.25, 0.25, 0.25, 0.25]])
    assert np.allclose(es.information_content(frequencies), [2.0, 0.0])


def test_auroc_handles_perfect_reverse_and_tied_scores() -> None:
    labels = np.array([0, 0, 1, 1])
    assert es.auroc(np.array([0.1, 0.2, 0.8, 0.9]), labels) == 1.0
    assert es.auroc(np.array([0.9, 0.8, 0.2, 0.1]), labels) == 0.0
    assert es.auroc(np.array([0.5, 0.5, 0.5, 0.5]), labels) == 0.5


def test_cpg_observed_to_expected() -> None:
    assert np.allclose(es.cpg_observed_to_expected(["CGCG", "AAAA"]), [2 * 4 / (2 * 2), 0.0])


def test_expected_cross_split_fraction() -> None:
    assert es.expected_cross_split_fraction([1, 1, 1], 0.2) == 0.0
    # Two records in one group: each test record has its partner in training with p 0.8.
    assert np.isclose(es.expected_cross_split_fraction([2], 0.2), 0.8)


def test_trimer_differences_sign() -> None:
    codes = pa.encode(["AAAAA", "CCCCC"])
    differences = es.trimer_differences(codes, np.array([1, 0]))
    names = pa.kmer_names(3)
    assert differences[names.index("AAA")] == 1.0
    assert differences[names.index("CCC")] == -1.0


def test_cds_intervals_merge_and_cover_windows(tmp_path) -> None:
    gff = tmp_path / "a.gff.gz"
    rows = [
        "c1\tx\tCDS\t11\t20\t.\t+\t0\t.",
        "c1\tx\tCDS\t15\t30\t.\t-\t0\t.",
        "c1\tx\tgene\t1\t100\t.\t+\t.\t.",
        "c1\tx\tCDS\t51\t60\t.\t+\t0\t.",
    ]
    with gzip.open(gff, "wt", encoding="utf-8") as handle:
        handle.write("##gff-version 3\n" + "\n".join(rows) + "\n")
    intervals = es.read_cds_intervals(gff)
    assert intervals["c1"] == ([10, 50], [30, 60])
    assert es.coding_fraction(intervals["c1"], 0, 10) == 0.0
    assert es.coding_fraction(intervals["c1"], 20, 60) == 20 / 40
    assert es.coding_fraction(intervals["c1"], 12, 18) == 1.0


def test_genbank_cds_parser_handles_complement_join_and_wrapped_locations(tmp_path) -> None:
    gb = tmp_path / "a.gb"
    gb.write_text(
        "LOCUS       NC_1\n"
        "VERSION     NC_1.2\n"
        "FEATURES             Location/Qualifiers\n"
        "     gene            1..100\n"
        "     CDS             complement(join(11..20,\n"
        "                     31..40))\n"
        '                     /gene="x"\n'
        "     CDS             <51..>60\n"
        '                     /gene="y"\n'
        "ORIGIN\n",
        encoding="utf-8",
    )
    assert es.read_cds_intervals_genbank(gb) == {"NC_1.2": ([10, 30, 50], [20, 40, 60])}


def test_spacer_lengths_reads_the_best_pair_and_drops_ties() -> None:
    background = "C" * 40
    seventeen = "CC" + "TTGACA" + "G" * 17 + "TATAAT" + "C" * 9  # -35 ends 17 bp before -10
    tied = "CC" + "TTGACA" + "G" * 2 + "TTGACA" + "G" * 9 + "TATAAT" + "C" * 9  # spacers 17 and 9
    codes = pa.encode([seventeen, background, tied])
    lengths = es.spacer_lengths(codes, minus_10=(25, 30), spacers=(8, 22))
    assert lengths.tolist() == [17, -1, -1]
