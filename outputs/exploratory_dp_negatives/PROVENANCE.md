# Exploratory negative-condition rounds (recovered scripts and raw rows)

Recovered 2026-12-09 from the scratchpad of the session that ran them
(`AppData/Local/Temp/claude/s/725295166422/scratchpad`), a temporary directory
that held the only copy; the scratchpad copies were removed once these were
verified byte for byte. The rounds are exploratory, not versioned runs.

The scripts and this note are tracked. The three `round*.csv` files are result
rows, so they stay untracked under `.gitignore`; their digests are recorded
below and in `SHA256SUMS` so a later copy can be checked against them.

All four script hashes match the ones recorded in the research log.

| file | sha256 prefix | research log |
| --- | --- | --- |
| `dp_negatives.py` | `3c545ed8` | R-564 |
| `dp_negatives2.py` | `bee3a4cd` | R-582 |
| `dp_negatives3.py` | `ab92bf66` | R-583 |
| `dp_negatives4_cnn.py` | `a970d960` | R-721 |
| `round2_raw.csv` | `f0e99fc6` | raw rows of R-582 |
| `round3_cross.csv` | `f0e37d65` | raw rows of R-583 |
| `round4_cnn.csv` | `96a3cffe` | raw rows of R-721 |

`SHA256SUMS` carries the full digests; check with `sha256sum -c SHA256SUMS`.

Each script takes the grouped build v3 root as argv[1] and an output directory
as argv[2], reads the train partition only, and asserts that the test partition
is never read.

The `dp_selfcomp` construction in `dp_negatives2.py`, for the record: the window
is cut into 20 blocks by `np.linspace(0, len(s), 21).astype(int)` (for 81 nt,
19 blocks of 4 nt and a last block of 5 nt); 8 blocks are kept, drawn per
sequence; the other 12 are refilled base by base, each base drawn uniformly with
replacement from the whole positive sequence. Composition is therefore preserved
in expectation, not exactly. One `random.Random(seed)` is shared across all
sequences and across both derived conditions, so the draw order depends on row
order.
