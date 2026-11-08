import random
import struct

from capsprom.data.exact_mapping import find_exact
from capsprom.data.genome_scan import ExactScanner, contig_codes, scan_genome, status_for
from capsprom.data.twobit import TwoBitGenome

_TWOBIT = {"T": 0, "C": 1, "A": 2, "G": 3}


def _write_twobit(path, contigs, n_blocks):
    """Minimal twoBit writer: N blocks are stored as T in packed DNA, as UCSC does."""

    names = list(contigs)
    header = struct.pack("<IIII", 0x1A412743, 0, len(names), 0)
    index_size = sum(1 + len(n) + 4 for n in names)
    offset = len(header) + index_size
    records, index = [], b""
    for name in names:
        sequence = contigs[name]
        blocks = n_blocks.get(name, [])
        record = struct.pack("<I", len(sequence)) + struct.pack("<I", len(blocks))
        record += b"".join(struct.pack("<I", s) for s, _ in blocks) + b"".join(struct.pack("<I", z) for _, z in blocks)
        record += struct.pack("<I", 1) + struct.pack("<II", 0, 3)  # one soft-mask block
        record += struct.pack("<I", 0)
        padded = sequence + "T" * (-len(sequence) % 4)
        packed = bytes(
            (_TWOBIT.get(padded[i], 0) << 6) | (_TWOBIT.get(padded[i + 1], 0) << 4) | (_TWOBIT.get(padded[i + 2], 0) << 2) | _TWOBIT.get(padded[i + 3], 0)
            for i in range(0, len(padded), 4)
        )
        index += bytes([len(name)]) + name.encode() + struct.pack("<I", offset)
        records.append(record + packed)
        offset += len(record) + len(packed)
    path.write_bytes(header + index + b"".join(records))


def _genome(tmp_path):
    rng = random.Random(3)
    contigs = {f"chr{i}": "".join(rng.choice("ACGT") for _ in range(3001 + i)) for i in range(3)}
    query = contigs["chr0"][100:160]
    contigs["chr1"] = contigs["chr1"][:500] + query + contigs["chr1"][560:]
    reverse = query.translate(str.maketrans("ACGT", "TGCA"))[::-1]
    contigs["chr2"] = contigs["chr2"][:900] + reverse + contigs["chr2"][960:]
    contigs["chr2"] = contigs["chr2"][:2000] + "ACGTACGT" * 5 + contigs["chr2"][2040:]
    n_blocks = {"chr1": [(1200, 50)]}
    blocked = contigs["chr1"][1180:1240]  # spans the N block, so it must not match
    path = tmp_path / "toy.2bit"
    _write_twobit(path, contigs, n_blocks)
    with_n = dict(contigs)
    with_n["chr1"] = contigs["chr1"][:1200] + "N" * 50 + contigs["chr1"][1250:]
    return path, with_n, query, blocked


def test_contig_codes_match_fetch(tmp_path):
    path, contigs, _, _ = _genome(tmp_path)
    with TwoBitGenome(path) as genome:
        for name in contigs:
            codes = contig_codes(genome, name)
            decoded = "".join("ACGTN"[c] for c in codes.tolist())
            assert decoded == genome.fetch(name, 0, genome.sequence_size(name)).upper() == contigs[name]


def test_scanner_agrees_with_find_exact(tmp_path):
    path, contigs, query, blocked = _genome(tmp_path)
    rng = random.Random(9)
    queries = [query, contigs["chr2"][2000:2040], contigs["chr0"][2950:3001], "".join(rng.choice("ACGT") for _ in range(60))]
    with TwoBitGenome(path) as genome:
        scanner, candidates = scan_genome(genome, queries + [blocked.replace("N", "A")], k=16)
    for item in queries:
        expected = tuple(hit for hit in find_exact(item, contigs) if hit.match_class == "exact")
        assert scanner.loci(item) == expected
    assert {hit.contig for hit in scanner.loci(query)} == {"chr0", "chr1", "chr2"}
    assert scanner.loci(query)[2].strand == "-"
    assert scanner.loci(blocked.replace("N", "A")) == ()
    assert sum(candidates.values()) >= 3


def test_scanner_chunk_boundaries():
    rng = random.Random(5)
    genome = "".join(rng.choice("ACGT") for _ in range(500))
    query = genome[95:140]
    from capsprom.data.genome_scan import encode

    for chunk in (7, 64, 100, 1000):
        scanner = ExactScanner([query], k=12)
        scanner.scan("c", encode(genome), chunk=chunk)
        assert [(hit.start, hit.strand) for hit in scanner.loci(query)] == [(95, "+")]


def test_status_for():
    assert status_for(1, "inferred", False) == ("inconsistent", ["assembly_inferred"])
    assert status_for(1, "verified", True) == ("verified", ["label_conflict"])
    assert status_for(2, "inferred", False) == ("ambiguous", ["multiple_loci"])
    assert status_for(0, "verified", False) == ("unmapped", ["no_candidate"])
