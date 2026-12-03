# Data Research Log

Dated, append-only log of data procedures, decisions, problems, and
verifications (`specs/data_provenance_policy.md` §6). Times are UTC. Each entry
names the data version, the code state, and the records it produced. Findings
are referenced by their ID in `docs/provenance/findings_register.md`.

Code state notation: a commit hash, or `uncommitted on <base commit>` plus the
SHA-256 of the module that ran, when the change was not yet committed.

---

## R-001 · 2026-10-27 · Source inventory and publication comparison

- **Procedure.** Listed the datasets distributed by every evaluated study, then
  compared each publication's stated counts, windows, and sources with its
  released files and with `data/raw/`.
- **Decision.** Use upstream repositories, not `data/raw/`, as the basis for
  future datasets, because several releases disagree with their publications and
  `data/raw/` has no acquisition record.
- **Records.** `docs/dataset_reconstruction_sources.md`.
- **Code state.** Documentation only.
- **Findings.** F-016, F-018.

## R-002 · 2026-10-27 to 2026-10-28 · Acquisition v1 (retrospective entry)

- **Data version.** `configs/source_acquisition_v1.yaml`, SHA-256
  `8e08e61424534884d63bacc3742c7f13c115be1b1922ffb6016f501a17eb9d32`.
- **Scope decision (user).** Active sources (Bhandari, CDBProm, CNNProm,
  GraphPro), iPro-MP, EPD and BDGP, plus primary references (Promotech, EPDnew
  BED, UCSC genomes). The output goes into a new versioned directory; `data/raw/`
  stays intact.
- **Commands.**
  `PYTHONPATH=src .venv/bin/python scripts/acquire_sources.py --execute`, invoked
  more than once and resuming each time. `hg38.2bit` (835 MB) finished last, in a
  detached background invocation. How the files split across invocations was not
  recorded (F-006).
- **Timing.** The first and last per-file `acquired_at` are
  2026-10-27T23:40:08+00:00 and 2026-10-28T00:22:43+00:00.
- **Problem.** The first attempt failed with `CERTIFICATE_VERIFY_FAILED` for
  `aw.iimas.unam.mx`. A `tls_intermediate` pin was added to the config before any
  manifest was kept. The six files of that attempt were deleted together with its
  manifest, because the config hash changed (F-003).
- **Code state.** Uncommitted on `6bb5e4e`. Run records did not exist yet, so the
  tool versions of this run were not recorded (F-006).
- **Verification.** Every declared digest matched, and every GitHub blob matched
  its Git blob SHA-1 (F-001).
- **Records.** `data/acquired/source_acquisition_v1/acquisition_manifest.json`;
  report `docs/source_acquisition_v1_report.md`.

## R-003 · 2026-10-28 · Canonicalization v1

- **Data version.** `configs/source_canonicalization_v1.yaml`, SHA-256
  `eb5460a0c3322f508576ea8b10d6a741296e36238ea75e0a1326363264f89991`.
- **Command.** `PYTHONPATH=src .venv/bin/python scripts/canonicalize_sources.py`.
- **Decision.** Cleaning is limited to removing whitespace and uppercasing.
  Duplicates, collisions, length mismatches, and non-ACGT symbols are flagged,
  never removed, so later builds must treat them explicitly and visibly.
- **Verification.** All 64 collections pass (F-010).
- **Findings.** F-011 to F-015, F-017, F-019.
- **Records.** `data/canonical/source_canonicalization_v1/canonical_manifest.json`.

## R-004 · 2026-10-28 · Run records and re-verification

- **Procedure.** Extended `capsprom.data.acquisition`. Each executed run now
  appends a `runs[]` entry: start and end time, status, command, source filter,
  Python, platform, code commit and clean flag, module SHA-256, and user agent.
  Each newly downloaded file now records its `Last-Modified`, `ETag`,
  `Content-Length`, and `Content-Type` response headers.
- **Command.** `PYTHONPATH=src .venv/bin/python scripts/acquire_sources.py --execute`
  (detached, log `data/acquired/source_acquisition_v1/logs/reverify_20261028.log`).
- **Result.** Run 2026-10-28T20:39:32Z–20:40:59Z completed with 210 of 210 files
  `skipped_verified` and nothing downloaded. Code state: uncommitted on
  `6bb5e4e`, `acquisition.py` SHA-256 `a8e71e40…`.
- **Decision.** Re-verify instead of re-downloading. The files had already been
  verified, and a fresh download would replace acquisition timestamps that are
  evidence.
- **Limitation.** Files downloaded before this change have no recorded response
  headers. Their upstream dates come from R-005 instead.

## R-005 · 2026-10-28 · Upstream release metadata

- **Command.** `PYTHONPATH=src .venv/bin/python scripts/record_provenance.py source-metadata`.
- **Procedure.** Recorded the author and committer dates of every pinned GitHub
  commit, and sent a `HEAD` request for every URL source, observed at
  2026-10-28T20:42:04Z.
- **Records.** `manifests/provenance/source_acquisition_v1/source_release_metadata.json`.
- **Findings.** F-004, F-005.

## R-006 · 2026-10-28 · Legacy `data/raw/` inventory

- **Command.** `PYTHONPATH=src .venv/bin/python scripts/record_provenance.py legacy-inventory`.
- **Problem.** The first attempt raised `KeyError: 'source_class'`, because the
  iPro-MP legacy inputs derive classes from headers. Fixed by treating them as
  equivalent only when all classes match, then re-run.
- **Decision.** Accept only two kinds of date evidence: a dated record written at
  retrieval (`retrieved_utc`), and the first commit that recorded a file's hash.
  The second is reported as an upper bound (`no_later_than`). File modification
  times are never used. The inventory was re-run with these rules
  (observed 2026-10-28T20:49:25Z).
- **Records.** `manifests/provenance/source_acquisition_v1/legacy_raw_inventory.json`.
- **Results.** Of 190 files, 92 are byte-identical, 33 sequence-equivalent, and
  65 not reproduced. Dates: 126 unknown, 44 recorded, 20 upper bound
  (F-025 to F-028).

## R-007 · 2026-10-28 · Replay of the regenerated-v3 build from acquired files

- **Command.** `PYTHONPATH=src .venv/bin/python scripts/record_provenance.py replay-v3`.
- **Purpose.** Establish whether the 26 regenerated-v3 datasets, including the
  18 confirmatory datasets, are reproduced from the reference acquisition without
  changing any experiment.
- **Problem.** The first replay reported every intermediate FASTA as different.
  Inspection showed identical headers and sequences: the legacy files wrap at 60
  columns and the current writer at 80. GraphPro `Cpne` had also been renamed
  from `clostridium_phytofermentans` to `chlamydophila_pneumoniae` after v3 was
  built. The replay now compares FASTA by record, reports byte equality
  separately, and maps the rename explicitly.
- **Records.** `manifests/provenance/source_acquisition_v1/regenerated_v3_replay.json`
  (final replay observed 2026-10-28T20:50:06Z), with staging under ignored
  `data/interim/provenance_replay_regenerated_v3/`.
- **Results.** The train and test CSVs of 25 of the 26 datasets, including all 18
  confirmatory ones, are byte-identical. For GraphPro `Cpne`, the pooled rows are
  identical and only the partition differs (F-020 to F-022).
- **Decision.** No experiment is re-run. The confirmatory datasets are already
  reproduced from the reference collection, so their results stand with
  established lineage.

## R-008 · 2026-10-28 · Experiment records linked to datasets

- **Command.** `PYTHONPATH=src .venv/bin/python scripts/record_provenance.py experiment-links`.
- **Procedure.** Collected the dataset hashes that local experiment records store
  (`*_dataset_sha256`, `train_sha256`, `test_sha256`) and matched them against the
  replay-verified outputs of R-007.
- **Records.** `manifests/provenance/source_acquisition_v1/experiment_dataset_links.json`.
- **Results.** 287 of 298 run summaries are fully linked. The basic CapsProm
  campaign plan has 25 of 26 hashes linked. The unlinked records use builds that
  have not been replayed (F-023, F-024).

## R-009 · 2026-10-28 · Policy and documentation

- **Procedure.** Wrote the normative policy (`specs/data_provenance_policy.md`),
  the operations guide (`docs/data_pipeline_operations.md`), this log, the
  findings register, the lineage document, and the thesis section
  `docs/thesis/data_acquisition_provenance.tex`, all from the records above. The
  thesis built without undefined citations or references.
- **Code state.** Uncommitted on `6bb5e4e`. `make check` passed.

## R-010 · 2026-10-28 · Removal of an out-of-scope legacy directory

- **Procedure.** At the user's request, deleted one legacy `data/raw/`
  directory that held a single README (559 bytes, SHA-256 `a86373ec…`) and no
  sequence data. No acquisition config, canonical collection, processed dataset,
  split, cache, experiment record, test, or thesis citation referenced it. Its
  rows were removed from the current-state documents
  (`docs/dataset_reconstruction_sources.md`, `docs/provenance/dataset_lineage.md`,
  `docs/source_acquisition_v1_report.md`).
- **Command.** `PYTHONPATH=src .venv/bin/python scripts/record_provenance.py legacy-inventory`
  (observed 2026-10-28T22:05:11Z).
- **Verification.** The regenerated inventory equals the previous one with the
  removed file's entry and summary group dropped; every other entry, the config
  hashes, and the acquisition index are unchanged.
- **Records.** `manifests/provenance/source_acquisition_v1/legacy_raw_inventory.json`
  (SHA-256 `1de0c06d…`).
- **Results.** 189 files: 92 byte-identical, 33 sequence-equivalent, 64 not
  reproduced. Dates: 125 unknown, 44 recorded, 20 upper bound (F-030).
- **Not changed.** No dataset, partition, or experiment result depended on the
  file, so nothing was regenerated or invalidated. The off-machine backup on
  `bioserver04` (`local-archive-v1`) still holds a copy.
- **Code state.** Uncommitted on `6bb5e4e`.

## R-011 · 2026-10-27 to 2026-10-28 · CDBProm reference genomes v1

- **Procedure.** Downloaded the 11 NCBI assemblies declared in
  `configs/control_coordinate_feasibility_inventory_v1.yaml` (FASTA, GFF3,
  assembly report) and ran an exact, both-strand search of every CDBProm
  1,001 bp sequence (read-only on the raw files). Anabaena YBS01
  (GCF_009498015.1) mapped 0/2,517 positives and Salmonella strain 94
  (GCF_031197025.1) 834/981. Candidate strains were tested; only Nostoc sp.
  PCC 7120 (GCF_000009705.1) and S. Typhimurium SL1344 (GCF_000210855.2)
  mapped every sequence.
- **Decision (user).** Replace the two assemblies in the reference directory.
  The rejected accessions stay recorded in the manifest's `replaced` block.
- **Verification.** The FASTA SHA-256 of both new downloads equals the copies
  used for the full mapping.
- **Records.** `data/raw/references/cdbprom_genomes_v1/manifest.json`
  (SHA-256 `8d19ef4e…`).
- **Not done.** The publication's own accession list was not checked; no
  reference-genome config exists yet. The inventory config still lists three
  wrong accessions (CP034058.1, CP133487.1, AL939104.1).
- **Code state.** Scratch scripts outside the repository; uncommitted on `6bb5e4e`.

## R-012 · 2026-10-29 · Off-machine copy of the R-010 file

- **Verification.** Read-only check of `bioserver04` and `bioserver03`. The
  `bioserver04` `local-archive-v1` archives (`data`, `mlruns`, `outputs`,
  `mlflow.db`) were removed on 2026-10-28 with the user's authorization, so the
  copy noted in R-010 no longer exists. Neither host, nor the `capsprom-v4-*`
  snapshots, holds the file; only the two `local-archive-v1` manifests list
  its path and hash.
- **Code state.** Documentation only; uncommitted on `6bb5e4e`.

## R-013 · 2026-10-29 · Remote manifest lines removed

- **Procedure.** At the user's request, removed the single line for the R-010
  file (`data/raw/DeeProPre/README`, SHA-256 `a86373ec…`) from
  `bioserver04:~/backups/capsprom/local-archive-v1/manifest.sha256`
  (5,920 → 5,919 lines, SHA-256 `31a50153…`) and
  `manifest.sha256.pre-feature-removal-20261027` (6,536 → 6,535 lines,
  SHA-256 `2b787834…`), and from the local mirror
  `tmp/storage_archive_v1/manifest.sha256`. Each edit was checked to drop
  exactly one line; file modes and modification times were preserved.
- **Verification.** No remaining line in either remote manifest names the file.
  The 2026-10-28 `s3.log` on `bioserver04` still records a failed lookup of its
  path and was not edited.
- **Code state.** Documentation only; uncommitted on `6bb5e4e`.

## R-014 · 2026-10-29 · Provenance work committed

- **Procedure.** Committed the acquisition, canonicalization, and provenance
  code, configs, specs, documentation, and manifests recorded in R-001 to R-013
  as `44ad351` ("Acquire, canonicalize, and record provenance of source data"),
  on top of `99ebe13`, and pushed it to `origin` on branch
  `codex/estruturar-projeto-de-doutorado`. `data/acquired/` and
  `data/canonical/` remain untracked.
- **Verification.** `make check` passed before committing (ruff clean, 202
  tests). The `module_sha256` recorded in the acquisition manifest run record
  (`a8e71e40…`) equals the SHA-256 of `src/capsprom/data/acquisition.py` in
  `44ad351`. Committed SHA-256 values of the other modules:
  `canonical_sources.py` `0f3d1210…`, `provenance.py` `d7361f10…`,
  `scripts/record_provenance.py` `a1638824…`; no run record stores these, so
  their equality with the code that produced earlier records is not verified.
- **Effect on earlier entries.** Entries that say `uncommitted on 6bb5e4e` are
  not rewritten. For acquisition runs the code state they describe is `44ad351`;
  for the other modules it is `44ad351` only as far as the files were not edited
  after those runs, which no record establishes.
- **Code state.** `44ad351`.

## R-015 · 2026-10-29 · Reference identification and coordinate mapping protocol

- **Procedure.** Inspected the existing provenance records, data modules, and
  the first `original_header` per class of all 64 canonical collections
  (read-only), to design how references are identified and sequences located.
  Official conventions were checked against the UCSC coordinate blog, the SAM
  specification, and the Bowtie 2 manual.
- **Decision.** Location and label validation are separate. Declared
  coordinates are verified before any search. Every accepted candidate locus is
  kept, and records carry one of five statuses. Normalized coordinates are
  0-based half-open with named conversion rules. No mapping was run.
- **Data version.** `can-v1` (SHA-256 `eb5460a0…`).
- **Records.** `specs/reference_coordinate_mapping_protocol.md`,
  `docs/coordinate_mapping_gap_inventory.md`.
- **Not done.** The coordinate conventions of the Bhandari, Promotech 40-nt,
  and GraphPro headers are hypotheses until their pilots run. No aligner is
  installed.
- **Code state.** Documentation only; uncommitted on `aa7d437`.

## R-016 · 2026-10-29 · Length deviations, strand balance, and length-exclusion rule

- **Procedure.** Read-only counts over the canonical tables: lengths, strands,
  and exact reverse-complement pairs of Bhandari Human and Yeast positives, and
  non-100-nt CDBProm negatives. Reviewed how existing builders handle
  off-length records.
- **Results.** 33 short Bhandari windows, all on alternate contigs or at
  chromosome ends (F-031, F-032). Strands are balanced, with 1 and 3
  reverse-complement pairs (F-033). 51 CDBProm negatives are exactly 99 nt
  (F-034, F-035). Legacy builders drop or truncate off-length records without a
  per-reason count (F-036).
- **Decision.** Off-length records are excluded, never reshaped. The rule is
  declared per dataset, from the release declaration rather than the modal
  length, and every exclusion is counted with its reason
  (`specs/dataset_integrity_audit.md`, "Length exclusion"). Existing build
  outputs are not changed; the rule applies to new build versions.
- **Data version.** `can-v1` (SHA-256 `eb5460a0…`).
- **Code state.** Documentation only; scratch scripts outside the repository;
  uncommitted on `aa7d437`.

## R-017 · 2026-10-29 · Complete scan of length deviations

- **Procedure.** Read-only scan of `length_matches_expected` in all 64
  canonical collections. The off-length records not covered by R-016 were
  inspected by header, and the six short Bhandari random-genomic negatives were
  compared with whole scaffolds read from the acquired `hg38.2bit` through
  `capsprom.data.twobit.TwoBitGenome`.
- **Problem.** The known-deviation table written in R-016 came from a partial
  analysis (Bhandari Human and Yeast, CDBProm) and omitted 13 records in three
  collections.
- **Results.** 98 off-length records in 16 collections (F-040). The added
  cases: 5 nominal-Plant windows truncated on mm10 unplaced contigs (F-037);
  6 random-genomic negatives that equal entire hg38 unplaced scaffolds (F-038);
  2 GraphPro *L. interrogans* records of 82 nt with no documented reason
  (F-039).
- **Decision.** Completed the table in `specs/dataset_integrity_audit.md` and
  marked it as the complete list for `can-v1`. The rule itself is unchanged.
- **Data version.** `can-v1` (SHA-256 `eb5460a0…`); `hg38.2bit` from `acq-v1`.
- **Code state.** Scratch scripts outside the repository, on `af28ec9`.

## R-018 · 2026-10-29 · Generated deviation record, Bhandari range pilot, CDBProm drop check

- **Procedure.**
  1. Added `record_provenance.py length-deviations`, which writes
     `length_deviations.json` (record IDs and lengths only), and a test that
     fails when the spec's known-deviation table and the record disagree in
     either direction. The table's first column now lists collection IDs.
  2. Ran the B1 pilot of `specs/reference_coordinate_mapping_protocol.md` on
     Bhandari: the first 20 full-length records per strand by `sequence_sha1`
     rank in Human, Yeast, and nominal Plant, plus all 38 short records,
     extracted from the acquired UCSC 2bit files under both the 1-based closed
     and 0-based half-open readings.
  3. Compared the record counts of the regenerated-v3 CDBProm negative FASTA
     files with the canonical negatives.
- **Results.** 98 deviations in 16 collections, equal to the spec table. The
  1-based closed reading reproduces all 158 records, and the other reading none
  (F-041). The name coordinate is the start of the upstream region (F-042);
  TSS at index 700 remains a hypothesis (F-043). Short windows lost only
  upstream bases (F-044). Nominal-Plant pilot records come from mm10 (F-045).
  The v3 build dropped exactly the 51 short CDBProm negatives (F-046).
- **Data version.** `can-v1` (SHA-256 `eb5460a0…`); 2bit files from `acq-v1`.
- **Records.** `manifests/provenance/source_acquisition_v1/length_deviations.json`,
  `bhandari_range_pilot.json`.
- **Code state.** Deviation record: uncommitted on `bed443f`, committed with
  this entry. Pilot: scratch script outside the repository, SHA-256
  `1b7892d707ac9c40…`.

## R-019 · 2026-10-29 · Reference acquisition v1 and Bhandari TSS comparison

- **Procedure.**
  1. Created `configs/reference_acquisition_v1.yaml` (SHA-256 `cd6e3ac6…`)
     for the UCSC RefSeq transcript tables (genePred, with their SQL schema)
     of hg38 `ncbiRefSeqCurated`, sacCer3 `ncbiRefSeq`, and mm10
     `ncbiRefSeq`, the tracks named in the Bhandari headers. Ran
     `PYTHONPATH=src .venv/bin/python scripts/acquire_sources.py --config configs/reference_acquisition_v1.yaml --execute`;
     6 files downloaded and recorded, no declared digest (trust on first use).
     `source_acquisition_v1` was not changed.
  2. For every Bhandari Human, Yeast, and nominal-Plant record, derived the
     window TSS from the name coordinate (F-042) and compared it with the
     transcript start of the same `accession.version` on the same chromosome
     and strand.
- **Results.** Where the version is annotated, the TSS equals the transcript
  start in all Yeast records and in all but 4 Human and 2 nominal-Plant ones
  (F-047). Most Human and nominal-Plant records name versions that the current
  tables no longer hold (F-048), so their TSS stays unverified (F-050). Table
  dates in F-049; mitochondrial protein accessions in F-051.
- **Data version.** `can-v1` (SHA-256 `eb5460a0…`); `ref-acq-v1` (SHA-256
  `cd6e3ac6…`).
- **Records.** `manifests/provenance/reference_acquisition_v1/acquisition_manifest.json`,
  `manifests/provenance/source_acquisition_v1/bhandari_tss_refseq_comparison.json`.
- **Code state.** Acquisition with the committed `capsprom.data.acquisition`
  at `42628b8`; comparison by a scratch script outside the repository,
  SHA-256 `ac75e333dba3f5b7…`.

## R-020 · 2026-10-29 · Dated NCBI RefSeq releases and Bhandari TSS status

- **Procedure.**
  1. Created `configs/reference_acquisition_v2.yaml` (SHA-256 `5faffcbc…`),
     choosing by a date rule fixed before comparison: the latest NCBI annotation
     release of each declared assembly before the 2021-01-21 Drive archive
     (Human 109.20201120, mouse GRCm38 108.20200622). Acquired with published
     MD5 digests.
  2. The comparison refuted the rule (F-052). As an identification step, scanned
     every GRCh38 release 109.* listed on the NCBI FTP and both GRCm38 releases,
     downloaded to a scratch directory with MD5 checked, counting exact
     `accession.version` matches only (F-053).
  3. Created `configs/reference_acquisition_v3.yaml` (SHA-256 `a64e93bb…`) for
     the releases the scan identified (Human 109, mouse 108) and acquired them.
  4. Compared the window TSS with every acquired source and consolidated one
     status per record (F-055, F-056).
- **Decision.** The failed date rule stays recorded in `ref-acq-v2`; it is not
  edited. Release identification by version matches uses source metadata only.
  All candidates are reported.
- **Results.** TSS at index 700 holds for 58,816 of 61,546 Human records,
  46,817 of 106,520 nominal-Plant records, and all 6,125 Yeast records.
  6 records contradict it and 20 name a version found only at another locus.
  The rest are untestable with the releases available.
- **Data version.** `can-v1`; `ref-acq-v1`, `ref-acq-v2`, `ref-acq-v3`.
- **Records.** `manifests/provenance/reference_acquisition_v2/`, `…_v3/`;
  `manifests/provenance/source_acquisition_v1/bhandari_refseq_release_scan.json`,
  `bhandari_tss_ncbi_ar_dated_rule.json`, `bhandari_tss_ncbi_ar_identified.json`,
  `bhandari_tss_status.json`.
- **Code state.** Acquisition with the committed `capsprom.data.acquisition` at
  `c6bd1e0`. Scratch scripts outside the repository: release comparison
  `f0bf9f4c…`, version scan `2455b6ab…`, consolidation `0caa9cf5…`.

## R-021 · 2026-10-29 · Domain-specific sequence windows

- **Decision (user).** Eukaryotic datasets use 251 nt windows (-200..+50) and
  prokaryotic datasets 81 nt windows (-60..+20). Archaea count as prokaryotes.
- **Procedure.** Read the released lengths of every `can-v1` collection from
  `prov/canonical_manifest.json` and listed where code and specs fix 81 nt.
  Wrote `specs/sequence_window_policy.md` with the windows, the allowed
  derivations, the non-promoter rule, and the feasibility of each collection.
  Updated the dataset contract (`specs/project_spec.md`) and the 81 nt
  passages of the feature, GraphPro reconstruction, CapsProm, and MVP specs.
  Wrote `docs/legacy_data_archive_plan.md`; nothing was archived or deleted.
- **Results.** CNNProm eukaryotes are 251 nt natively; Bhandari (TSS index 700)
  and EPD 128 (index 499) can be cropped; GraphPro Human/Mouse, BDGP, CDBProm,
  and Promotech need further evidence. The regenerated-v3 builds crop CNNProm
  eukaryotes from 251 to 81 nt (F-057).
- **Data version.** `can-v1`; no new data.
- **Code state.** Documentation only, uncommitted on `d681bb6`.
- **Findings.** F-057.

## R-022 · 2026-10-29 · Data conditions and the Bhandari nominal Plant file

- **Procedure.**
  1. Defined two data conditions (released-filtered `orig`, reconstructed
     `recon`), the order in which an intervention is classed as
     reconstruction, metadata correction, or filtering, and the separate
     identifiers and ledgers each condition needs
     (`specs/dataset_condition_policy.md`).
  2. Read arXiv:2105.07659 v1 (PDF SHA-256
     `0a60e28b1a72d7429b347cac5a14b1d49cf9218aff1c5fc7d87a360dbabcb35c`,
     fetched 2026-10-29) for the plant-set description and the reported
     results (F-059). The PeerJ article page returned HTTP 403 and was not
     read.
  3. Read the acquired repository file `bhandari-github/Update` (F-060).
  4. Counted header chromosome names and mean GC content in the canonical
     Bhandari tables (F-058).
- **Decision.** `bhandari-nominal-plant` keeps its collection ID and file name.
  It may be used in the `orig` condition only with the explicit metadata
  correction *Mus musculus* `mm10`, and in the `recon` condition only as a
  mouse reconstruction; never as a plant set. Its published-protocol replay is
  `not_comparable` to the published *A. thaliana* results. Justification and
  pending evidence: `docs/bhandari_nominal_plant_assessment.md`. No dataset,
  partition, config, or gate was changed, and no training ran.
- **Data version.** `acq-v1`, `can-v1`.
- **Records.** `docs/bhandari_nominal_plant_assessment.md`.
- **Code state.** Documentation on `d681bb6`. Counts by a scratch script
  outside the repository, SHA-256 `5abbc8efc4afc03c…`, run with the project
  virtual environment.
- **Findings.** F-058 to F-063.

## R-023 · 2026-10-29 · Bhandari repository history, *A. thaliana* identification, full recreation

- **Procedure.**
  1. Listed the commit history of `nikitabhandari-dl/Dataset` through the
     GitHub API (P-2). Found three CSVs, deleted on 2021-01-21 (F-064).
  2. Created `configs/bhandari_history_acquisition_v1.yaml` for commit
     `c1c97ee`, the last tree holding them, and acquired 5 files (blob SHA-1
     verified; log `data/acquired/bhandari_history_acquisition_v1/logs/run_20261029T230848Z.log`).
  3. Checked UCSC for `araTha1` (P-3): HTTP 404 and API error (F-069); the
     Internet Archive CDX service was offline.
  4. Acquired the UCSC GenArk TAIR10.1 reference. `ref-acq-v4` failed on a
     stale hub digest for `chromAlias.txt`; `ref-acq-v5` was generated with an
     error (its `chrom.sizes` entry took the assembly-report URL) and is
     invalid; `ref-acq-v6` succeeded with 4 files. v4 and v5 are kept unchanged
     as records.
  5. Added `record_provenance.py bhandari-history` (history comparison, exact
     genome location, TSS check) and `bhandari-recreation` (P-1: every Drive
     Human, Yeast, and nominal-Plant record against its header coordinates),
     with tests on synthetic genomes. Ran both in one persistent `nohup setsid`
     job; log `data/interim/bhandari_history/logs/run_20261029T232216Z.log`.
- **Decision.** The historical repository file is a released file of the
  study, used unchanged under its own acquisition and never merged with the
  Drive release; the Drive file keeps its role as a mouse dataset. The
  notebook's first-N selection, which contradicts the text, is a declared
  assumption of any published-protocol replay.
- **Results.** F-064 to F-072. P-1: see the addendum below (F-073).
- **Data version.** `acq-v1`, `can-v1`, `bh-hist-v1`
  (`configs/bhandari_history_acquisition_v1.yaml`), `ref-acq-v6`.
- **Records.** `manifests/provenance/bhandari_history_acquisition_v1/history_comparison.json`,
  `manifests/provenance/source_acquisition_v1/bhandari_recreation.json`,
  acquisition manifests under `manifests/provenance/` (snapshots).
- **Code state.** Uncommitted on `3cc3618`; module SHA-256
  `f21bc01445c1bcbb…` (`provenance.py`) and `d10c2b4d79e8b574…`
  (`record_provenance.py`), as logged by the run.
- **Addendum (P-1).** The job finished at 2026-10-29T23:29:20Z with exit code
  0. Every Drive record is recreated exactly from its coordinates: Human
  61,546, Yeast 6,125, nominal Plant 106,520 (F-073).

## R-024 · 2026-10-29 · Test of F-067 against the earlier mitochondrial genome

- **Procedure.** Identified the earlier *A. thaliana* mitochondrial sequence
  with NCBI esummary (Y08501.2, 366,924 bp; NC_001284.2 suppressed, replaced by
  NC_037304.1). Acquired it under `configs/reference_acquisition_v7.yaml`
  (efetch FASTA, no upstream digest). Searched the 77 unlocated records
  (F-066) exactly on both strands, treating the genome as circular; as a
  control, searched the 36 records located on NC_037304.1.
- **Results.** 77/77 found exactly (26 `+`, 51 `-`); control 36/36 (F-074).
- **Data version.** `bh-hist-v1`, `ref-acq-v6`, `ref-acq-v7`.
- **Code state.** Scratch script outside the repository, SHA-256
  `7e5af12907e2335f…`, run with the project environment on `3cc3618`.
- **Findings.** F-074 (supersedes F-067).

## R-025 · 2026-10-29 · P-6 canonicalization of the historical files; *A. thaliana* TSS classification

- **Procedure (historical condition).**
  1. Added the `label_csv` input format to `capsprom.data.canonical_sources`:
     two-field `label,sequence` rows in which every label must equal the
     declared `source_label` (a header row or another class fails the build).
  2. Created `configs/bhandari_history_canonicalization_v1.yaml` for the three
     historical CSVs of `bh-hist-v1` and ran
     `scripts/canonicalize_sources.py --config configs/bhandari_history_canonicalization_v1.yaml`:
     3 built, all `pass`.
  3. Added `record_provenance.py bhandari-history-canonical`
     (`verify_label_csv_canonical`), which rebuilds each source file from its
     canonical rows and checks IDs, hashes, labels, and the comparison with the
     Drive tables (F-075).
- **Procedure (reconstructed condition, separate artifacts).**
  4. Created `configs/reference_acquisition_v8.yaml` (NCBI GCF_000001735.3 and
     .4 GFF) and `configs/reference_acquisition_v9.yaml` (Ensembl Plants 31
     TAIR10 GTF; BSD sum checked by hand against Ensembl `CHECKSUMS`).
  5. Added `record_provenance.py arabidopsis-tss` (`classify_window_tss`): per
     record, signed distance from the window TSS to the nearest annotated
     transcript 5' end in each of four annotations (F-076, F-077).
- **Incident.** While creating step 4, this session first wrote its config to
  `configs/reference_acquisition_v7.yaml`, which another session had already
  created and used (R-024). The other session's acquisition and manifest were
  not modified (the run against the wrong config failed before writing), but
  its untracked config text was overwritten. It was asked to restore it; until
  then `ref-acq-v7` has a manifest without its config.
- **Decision.** The canonical tables keep every historical record, sequence, and
  label as released; the TAIR10 coordinates and TSS classes are evidence of
  the reconstructed condition and are stored apart from them. No window is
  judged incorrect from a mismatch with a later annotation.
- **Data version.** `bh-hist-v1`; `bh-can-v1`
  (`configs/bhandari_history_canonicalization_v1.yaml`); `ref-acq-v6`, `v8`,
  `v9`.
- **Records.** `manifests/provenance/bhandari_history_canonicalization_v1/`
  (`canonical_manifest.json`, `canonical_verification.json`),
  `manifests/provenance/bhandari_arabidopsis_tss_v1/tss_classification.json`,
  acquisition manifest snapshots for `ref-acq-v8` and `v9`.
- **Code state.** Uncommitted on `3cc3618`; SHA-256 `54e7035d6269cc7e…` (`provenance.py`), `00ee52d9832d4500…` (`canonical_sources.py`), `4c9f914f8f7b2b62…` (`record_provenance.py`).
- **Findings.** F-075 to F-079.
- **Addendum (incident).** The session that wrote `ref-acq-v7` restored its
  config byte for byte; its SHA-256 equals the manifest's `config_sha256`
  (`d9d38d578e7c5c0c…`), checked here with `sha256sum`.

## R-026 · 2026-10-29 · Review of `Code.ipynb` and duplicate structure before the replay contract

- **Commit.** The data-condition and P-6 work was committed as `6e4922c`;
  files of other sessions (substitution sensitivity, pipeline figure) were left
  unstaged.
- **Review.** Every cell of `Code.ipynb` was read; defects and their effect on
  the published numbers are in F-080 and F-083. The legacy code is treated as a
  description of the published procedure, not as a correct implementation.
- **Counts.** Exact duplicates under the notebook's filters (F-081) and genomic
  overlap of the unique windows (F-082) were computed from the canonical
  collection and the `bhandari-history` loci with scratch scripts; nothing was
  written under `data/` and no dataset or partition was built.
- **Decisions by the researcher.** Random selection (not first-N) in the
  project's experiments; the current software stack for any replay, including
  legacy code. Recorded in `docs/bhandari_nominal_plant_assessment.md` §5.
- **Findings.** F-080 to F-083.
- **Addendum (2026-10-30, decisions by the researcher).** 10 seeds; 35,000
  records per class in `orig-pub`, all unique records in `orig-common` and
  cross-source work; a value is reproduced when it lies within the 10-seed
  range; leakage is measured at the length the model sees, after cropping.

## R-027 · 2026-10-30 · Alignment audit of train/test overlap; CNNProm negative construction

- **Question.** Does dependence beyond exact identity cross the regenerated-v3
  train/test split? Raised while deciding partition and inference policy.
- **Tool.** MMseqs2 static release `mmseqs-linux-avx2.tar.gz` (SHA-256
  `bd9b0234da5949ad…`, version `8cc5ce367b5638c4…`), downloaded with the
  researcher's authorisation from the official GitHub release and run in WSL
  Ubuntu 24.04. Not installed in the project environment.
- **Procedure.** For all 26 v3 pairs: `easy-search` test vs train,
  `--search-type 3 --strand 2 -k 11 -c 0.8 --cov-mode 0 --max-seqs 1000`, at
  `--min-seq-id` 0.80/0.90/0.95, plus `easy-cluster` of train+test. Scratch
  script SHA-256 `d01d6960d95b70b4…`; results JSON `a8671d48f6eb2523…`. Neither
  is kept in the repository. Follow-up scratch scripts mapped hits to raw
  CNNProm headers, coordinates, and clones, and counted Alu consensus 15-mers.
- **Corrections during the run.** Default k-mer size exceeded WSL memory; `-k 11`
  and `--split-memory-limit 3G` were used. `--search-type` is not accepted
  by `easy-cluster`.
- **Scope note.** 81-nt v3 windows, not the 251-nt eukaryotic window of the
  sequence window policy. Exploratory; nothing written under `data/`.
- **Findings.** F-084 to F-089. Thesis discussion:
  `docs/cnnprom_overlap_leakage_finding.md`. Pipeline stage defined in
  `specs/homology_grouping_protocol.md` and `configs/homology_grouping_v1.yaml`
  (design, not executed).
- **Addendum (2026-10-30, Hamming recall check).** Exact Hamming neighbours
  (≤8 and ≤16) were recomputed with the pigeonhole scheme of
  `near_duplicate_audit.py` and compared with the MMseqs2 hits; `-k 9` was
  run on the three pairs with misses. Finding F-090.

## R-028 · 2026-10-31 · Bacterial reference acquisition and exact-search pilot

- **Scope (researcher's choice).** Eligible bacterial collections first: 11
  CDBProm and CNNProm *E. coli* and *B. subtilis*. NCBI downloads authorised by
  the researcher.
- **Acquisition.** `configs/reference_acquisition_v10.yaml` (FASTA, GFF3,
  assembly report per assembly; MD5 from each directory's `md5checksums.txt`)
  run with `scripts/acquire_sources.py --execute`: 39/39 files verified.
  Manifest snapshot in `manifests/provenance/reference_acquisition_v10/`.
- **Code.** `src/capsprom/data/exact_mapping.py` (FASTA reader, complete
  both-strand exact matcher with overlapping and palindromic hits, round-trip
  extraction) with synthetic tests in `tests/test_exact_mapping.py`. IUPAC
  compatibility, record/locus persistence, manifest and resumption (plan steps
  3–4) are not implemented yet.
- **Pilot.** Scratch script (SHA-256 `5c96dbe6bf5522bf…`) mapped every canonical
  record of the 13 collections; summary SHA-256 `ab4a311a2daf5fb2…`. Outputs
  stayed in the scratch directory; nothing was written under `data/coordinates/`.
- **Findings.** F-091 to F-095.
- **Next.** Persisted mapping v1 (record and locus tables, manifest), then
  NC_000913.2 and RegulonDB 9.0 to test F-095, and B3 characterisation of the
  CDBProm unmapped records.

## R-029 · 2026-10-31 · Strain tests, NC_000913.2, and persisted mapping v1

- **Acquisition.** `configs/reference_acquisition_v11.yaml` (config SHA-256
  `1cd5ed86b6cca7e7…`): six earlier or alternative strain assemblies and
  NC_000913.2 via efetch; 7/7 files verified. Manifest snapshot SHA-256
  `1a5956f8eebe981b…`.
- **Tests.** Exploratory scratch scripts. Unmapped CDBProm records were first
  aligned with MMseqs2 to their `v10` assembly (most are full length with ≤5
  differences), then searched exactly in the `v11` assemblies. All CNNProm
  *E. coli* records were mapped to NC_000913.2.
- **Code.** `exact_mapping.py` gains IUPAC-compatible reference matching
  (H. pylori and P. aeruginosa `v10` assemblies contain 42 and 60 non-ACGT
  bases). New `coordinate_mapping.py` and `scripts/map_coordinates.py` write
  record and locus tables, a manifest after each shard, and `runs[]`
  (failed runs included since the fix). `/data/coordinates/` was added to
  `.gitignore`, as the protocol requires.
- **Run.** `scripts/map_coordinates.py --config configs/reference_coordinate_mapping_v1.yaml`
  in two runs (the first stopped at non-ACGT records); outputs under
  `data/coordinates/reference_coordinate_mapping_v1/`, manifest snapshot
  committed.
- **Findings.** F-096 to F-100.
- **Open decision.** Whether a `v2` mapping uses the earlier sequences of F-096
  and NC_000913.2 as the references of record.
- **Addendum (2026-10-31, mapping v2, researcher's decision).**
  `configs/reference_coordinate_mapping_v2.yaml` re-references five CDBProm
  collections to the F-096 sequences and CNNProm *E. coli* to NC_000913.2, with
  assembly evidence `verified` conditional on no unmapped strict-DNA record.
  The runner gained an explicit `reference_file` for non-assembly FASTA. One
  completed run, 13/13 shards, 0 unmapped. Finding F-101. v1 stays as recorded.
  Still open for acceptance: B1, B3, the sample audit, and the R-011 replacement
  evidence of Anabaena, S. Typhimurium and S. coelicolor.

## R-030 · 2026-11-01 · CDBProm declared accessions

- **Procedure.** Read Table 1 of the CDBProm publication (doi:10.1093/nargab/lqae018)
  and queried NCBI esummary for CP034058.1, CP133487.1, AL939104.1, AL645882.2,
  NC_003888.3 and CP002927.1. Metadata only; nothing downloaded or mapped.
- **Findings.** F-102 to F-104. This closes the "publication's accession list
  not checked" item of R-011.
- **Implication.** A mapping v3 could set *S. coelicolor* to `declared` (same
  genome as the declared segment) and *Anabaena* and S. Typhimurium to
  `conflicting`. Under the current status rule, *S. coelicolor* records would
  become `verified`; the other two stay `inconsistent` with an added reason.
  Done in R-031.

## R-031 · 2026-11-01 · Coordinate mapping v3

- **Procedure.** Created `configs/reference_coordinate_mapping_v3.yaml` from v2
  with the R-030 evidence levels (*S. coelicolor* `declared`; *Anabaena* and
  S. Typhimurium `conflicting`). `record_status` now gives `conflicting`
  evidence the reason `assembly_conflicting` instead of `assembly_mismatch`.
  Ran `scripts/map_coordinates.py` in WSL; manifest snapshot in
  `manifests/provenance/reference_coordinate_mapping_v3/`. `make check`: 222 passed.
- **Findings.** F-105. v1 and v2 stay as recorded.
- **Still open.** B1, B3 and the stratified sample audit.

## R-032 · 2026-11-01 · Overlap of iPro-MP data with the eligible test sets

- **Question.** Can iPro-MP's released weights or data be used against the 18
  eligible test sets without leakage? Raised while defining baseline fidelity
  and fairness.
- **Procedure.** Every strict-DNA iPro-MP record of `source_canonicalization_v1`
  (train and test, 23 species) against each eligible regenerated-v3 test CSV,
  both strands: exact identity, Hamming ≤8 (pigeonhole, nine 9-nt blocks), and
  any shared exact 40-nt substring. Python 3 in WSL; scratch script SHA-256
  `91e2af42b89f33d6…`, results JSON `dcbd9275441150bf…`, not kept in the
  repository. MMseqs2 was not used: the R-027 binary was not retained.
- **Findings.** F-106, F-107.
- **Addendum (2026-11-01, MMseqs2 and GUE).** With the researcher's
  authorisation, re-downloaded the MMseqs2 static release (SHA-256
  `bd9b0234da5949ad…`, identical to R-027) and the official GUE archive from
  the DNABERT-2 README Google Drive link (`GUE.zip`, SHA-256
  `581ba5a69843769f…`), both in WSL `~/dl/`, outside the repository. `easy-search`
  of the 30,121 eligible test records against 321,850 iPro-MP records
  (`-c 0.8 --cov-mode 0`) and against 118,392 GUE `prom_300_all` and
  `prom_core_all` records (`-c 0.8 --cov-mode 2`, since GUE windows are 300 and
  70 nt), with `--search-type 3 --strand 2 -k 11 --min-seq-id 0.8`. Scratch
  script `mm_overlap.sh`; hit tables SHA-256 `01dab3ecd4749f94…` (iPro-MP) and
  `635df7d68e420d66…` (GUE). Findings F-108, F-109; hypotheses F-110 to
  F-113. Thesis discussion: `docs/external_resource_leakage_finding.md`.

## R-033 · 2026-11-01 · Alignment-based dependence between eligible datasets

- **Question.** Does the exact-overlap rule of
  `configs/dataset_dependency_manifest_v2.yaml` miss dependence between
  datasets? Raised by F-108, which showed shared promoters across sources.
- **Procedure.** All train and test records of the 18 eligible v3 datasets in
  one FASTA, MMseqs2 `easy-search` all-vs-all with the R-032 tool and F-084
  settings (`-c 0.8 --cov-mode 0 --min-seq-id 0.8`); same-dataset hits dropped.
  Scratch script `mm_cross.sh`; hit table SHA-256 `dda11bbfbca06e11…`, not kept.
- **Findings.** F-114.
- **Implication.** A v3 manifest would join *K. pneumoniae* to
  `enteric-cross-source` and CDBProm *B. amyloliquefaciens* to CNNProm
  *B. subtilis*, reducing 14 clusters to 12. Not done: the cluster rule is a
  statistical-protocol decision for the researcher.
- **Addendum (2026-11-01).** At the researcher's request, created
  `configs/dataset_dependency_manifest_v3.yaml` with 12 clusters (rule: exact
  or alignment overlap, more than 10 records per pair). v2 is unchanged and
  still bound by `evaluation_protocol_v3.yaml`. Figure:
  `docs/thesis/figures/dependency_clusters.{py,svg,pdf,png}`. Added
  `su2025ipro` to `references.bib` from PubMed 41083998
  (doi:10.1186/s13059-025-03819-9).

## R-034 · 2026-11-01 · Eligibility documentation and four-study figure

- **Question.** Which criteria actually decide dataset eligibility, in which
  data condition, and which of them are verified, defined only, or pending?
- **Procedure.** Consolidated the integrity spec, the condition policy, the
  eligibility manifest, the source label semantics audit, the GraphPro
  reconstruction reports, the homology grouping protocol, and the builder code
  (`dataset_builders.py`) into `docs/dataset_eligibility.md`. No rule was added
  and no data changed.
- **Gaps recorded.** Condition labels are not yet applied to any build; there
  is no recorded accession check for the 18 eligible datasets; the length
  exclusion and similarity grouping are defined but not applied; the CDBProm
  TSS index is unverified (F-018); reconstruction gates R1 and R7 are open.
- **Figure.** `docs/thesis/figures/dependency_clusters_studies.{py,svg,pdf,png}`
  shows the eligible clusters, the eight excluded GraphPro datasets, and the
  iPro-MP and GUE overlap with the eligible test sets (F-108, F-109, F-114).

## R-035 · 2026-11-01 · TSS classes of GraphPro bacterial positives and control exclusion

- **Question.** Which dRNA-seq TSS classes do the Promotech positives contain,
  and does the control exclusion cover every known TSS?
- **Procedure.** `scripts/inventory_graphpro_tss_classes.py` joins every row
  of the five acquired Promotech BEDs to its primary table (one-based position
  = BED start + 1, same strand) and counts classes; it checks the existing
  reconstructed-v2 controls against the complete primary tables with a 100-nt
  margin. Output `outputs/reports/graphpro_tss_class_inventory_v1/summary.json`
  (SHA-256 `878c8933ff9e5ea2b9b7752ec0b4beb17abaa71c09f0061bd15ed3b092d615db`).
  Bacillus and Rhodobacter were not inventoried (no primary table). No model
  outcome was used and no dataset changed.
- **Findings.** F-115, F-116, F-117.
- **Implication.** The v2 *L. interrogans* controls are not valid genomic
  non-promoter controls under the specification and must not be reused; v2 is
  kept as provenance. `reconstruct_genomic_controls` now requires an explicit
  exclusion set, refuses one that omits a positive, and re-verifies every
  accepted control (`find_control_exclusion_violations`); rejected candidates
  are replaced by the next permutation candidate, as before. The class policy
  is recorded in `specs/graphpro_dataset_reconstruction.md`; the choice of
  positive classes per organism (default P+S) awaits the researcher's
  confirmation before a successor build contract.

## R-036 · 2026-11-01 · Control exclusion radius for the 251-nt eukaryotic window

- **Question.** Is the 100-nt TSS exclusion radius sufficient for genomic
  controls once eukaryotic windows are 251 nt (-200..+50, R-021)?
- **Finding.** No. The exclusion is symmetric and strand-agnostic. A control
  that starts 101 nt from a TSS can share up to 100 nt with that TSS's
  -200..-101 promoter region, so the same sequence would carry opposite
  labels. At 81 nt (U = 60) the 100-nt radius is sufficient.
- **Decision (project owner).** Redefine the radius per domain as
  `r = U + m`, where `U` is the upstream length of the domain window and `m`
  a margin for TSS imprecision: 40 nt for prokaryotes (r = 100, unchanged)
  and 50 nt for eukaryotes (r = 250), wider because broad eukaryotic
  promoters spread initiation around the representative TSS. Recorded in
  `specs/graphpro_dataset_reconstruction.md`. Existing contracts are
  immutable and remain valid for their 81-nt windows; a 251-nt Human/Mouse
  successor must freeze `r = 250`. No data or model outcome was used.

## R-037 · 2026-11-01 · Resumption of the reconstructed GraphPro line

- **Decision (project owner).** Reverse the deferral of
  `configs/graphpro_deferral_policy_v1.yaml` for the reconstructed condition.
  The successor `configs/graphpro_deferral_policy_v2.yaml` opens audit,
  reconstruction, control, and split gates; training and confirmatory use stay
  closed until per-organism eligibility is approved.
- **Scope.** Cje, Cpne, Lint, Human, Mouse; Bacillus (no coordinate-level
  primary supplement yet) and Rhodobacter (GSE117537 has 4,045 rows, not
  5,374) resume with explicit blockers. E. coli is pending: its TSS rows
  belong to plasmid pAA (`NC_018666.1`, 248 unique TSS); the owner decides
  between exclusion and an exploratory pAA identity.
- **Requirements.** Homology grouping v1 with genomic-overlap edges; the
  bacterial split v1 (Hamming ≤ 8) is not reused. Human/Mouse are rebuilt at
  -200..+50 (251 nt) with r = 250 (R-036). Released GraphPro files stay
  exploratory provenance; no artifact is deleted or relabeled.

## R-038 · 2026-11-02 · CDS-derived negative-control contract

- **Decision (project owner).** Freeze the design of the `cds_derived`
  condition in `specs/cds_negative_control_protocol.md` and
  `configs/cds_negative_control_v1.yaml`. Scope: prokaryotic reconstructed
  datasets only (Cje, Cpne, Lint; Bacillus and Rhodobacter after their source
  gates). RefSeq GFF of the TSS assembly; eligible CDS are at least 201 nt,
  non-pseudo, exact, single-segment. Controls are 81 nt on the CDS sense
  strand, same replicon, uniform frame cycle 0/1/2, at least 60 nt from start
  and stop, outside 100 nt of any TSS on either strand, not touching another
  CDS or RNA, GC within four bases, paired 1:1. The TSS exclusion set is the
  complete primary table, all classes (R-035); positives, classes, and groups
  come from the genomic successor build, never from reconstructed v2.
- **Sampling and failures.** Seed 20261102, 100,000 random probes, then a
  deterministic exhaustive scan. A positive without a viable control leaves
  the CDS panel only.
- **Inference.** Within-panel paired bootstrap. Whenever the CDS and genomic
  panels hold different positives, cross-panel comparison uses only their
  intersection, fixed before model evaluation.
- No data, reference, or model outcome was used; all execution gates are
  false.

## R-039 · 2026-11-02 · Positive TSS classes of the reconstructed bacteria

- **Decision (project owner).** A bacterial positive is a TSS whose class set
  contains primary (P) or secondary (S), whatever other classes it holds.
  Positives come from the verified primary table, not only the Promotech BED.
  *C. jejuni*: 855 of 1,905 (internal-, antisense-, and orphan-only TSSs
  excluded). *C. pneumoniae*: 571 (530 P plus 41 S omitted by Promotech).
  *L. interrogans*: 2,791, primary at 30 °C or 37 °C. Bacillus and
  Rhodobacter wait for their primary tables; pAA waits for its identity
  decision. Counts from the R-035 inventory (summary SHA-256
  `878c8933ff9e5ea2b9b7752ec0b4beb17abaa71c09f0061bd15ed3b092d615db`).
- **Consequence.** Every successor build contract declares these sets before
  any build; full class sets stay in the pair ledgers for stratification. An
  all-classes variant is not predeclared now (owner decision); it may be
  added as a separate identity only before any confirmatory result. No data
  or model outcome was used.

## R-040 · 2026-11-02 · Exclusion of GraphPro E. coli and pAA

- **Decision (project owner).** Exclude GraphPro E. coli from the
  reconstructed line and build no pAA (`NC_018666.1`) identity, exploratory or
  confirmatory. Reasons: the Promotech rows are the 248 TSSs of plasmid pAA of
  *E. coli* O104:H4, not of the E. coli genome; only 51 are gene-associated
  (P or S, R-039), too few for a test panel. Space for controls was not the
  reason (F-117).
- **Records.** `configs/graphpro_deferral_policy_v2.yaml` marks `ecol` as
  excluded. The nominal MG1655 reconstruction, the pAA source audit, and the
  released files remain provenance; nothing is deleted or relabeled.

## R-041 · 2026-11-02 · CDS annotation acquisition and feasibility inventory

- **Decision (project owner).** Open reference acquisition and a model-free
  feasibility inventory for the CDS-derived condition. Successor contract
  `configs/cds_negative_control_v2.yaml` changes only those two gates;
  generation, split, training, and test gates stay false.
- **Acquisition.** `configs/reference_acquisition_v12.yaml`: RefSeq GFF3,
  genomic FASTA, and assembly report of GCF_000009085.1 (*C. jejuni*,
  NC_002163.1), GCF_000008745.1 (*C. pneumoniae*, NC_000922.1; annotation
  RS_2024_11_20), and GCF_900236655.1 (*L. interrogans*, NZ_LT962963.1;
  annotation RS_2026_02_15). On 2026-11-02 NCBI esummary reported each
  accession.version live and not replaced. `scripts/acquire_sources.py
  --execute`: 9/9 files verified against the NCBI MD5 digests. Manifest
  snapshot in `manifests/provenance/reference_acquisition_v12/`. Each RefSeq
  sequence is byte-identical to the Promotech FASTA that carries the TSS
  coordinates, so no coordinate conversion is needed.
- **Code.** `src/capsprom/data/cds_controls.py` (GFF reader, CDS eligibility
  with pseudo-by-parent and Note frameshift rules, admissible-window
  enumeration with end margins, both-strand TSS radius, and CDS/RNA overlap)
  with synthetic tests in `tests/test_cds_controls.py`;
  `scripts/inventory_cds_control_feasibility.py`. Output
  `outputs/reports/cds_control_feasibility_v1/summary.json` (SHA-256
  `5c299b3839fac8a0e573534130719878244127cf389a7de03679f28e7dabfde7`). No
  control was sampled; exact-identity and selected-control exclusions are not
  applied by an inventory.
- **Findings.** F-118, F-119.
- **Open decision.** The *L. interrogans* positive set of R-039 (2,791) rests
  on the F-115 description, which F-118 corrects. Applying the R-039 rule (P or
  S) to both temperature sheets gives 9,516 positives; primary at either
  temperature gives 4,572; the Promotech set is primary at 30 °C only (2,791).
  The successor build contract waits for the owner's choice. The inventory is
  feasible under every variant.

## R-042 · 2026-11-02 · *L. interrogans* positive set

- **Decision (project owner).** The *L. interrogans* positives are the TSSs
  classed primary or secondary in the 30 °C sheet (`TSS-30_all`) of the
  primary table: 5,143 position–strand pairs. This applies the R-039 rule
  within one experimental condition and replaces the 2,791 stated in R-039,
  which rested on the F-115 description corrected by F-118. The control
  exclusion set stays the complete table, both temperatures and all classes
  (45,562 pairs). Chosen without data beyond the class counts and without any
  model outcome.
- **Inventory.** `scripts/inventory_cds_control_feasibility.py` now reads the
  *L. interrogans* positives from that sheet and writes
  `outputs/reports/cds_control_feasibility_v2/summary.json` (SHA-256
  `d351fdd5d5a28e5e93f60ea310832e2fd3ccaf5c554ee087969a4752f1d26ed5`); v1
  stays as the record of R-041. *L. interrogans*: 19 of 5,143 positive windows
  are not strict DNA or out of bounds; none of the remaining 5,124 lacks an
  in-frame candidate (minimum 60). *C. jejuni* and *C. pneumoniae* are
  unchanged (F-119).
- **Next.** Freeze the genomic successor build contracts for Cje (855),
  Cpne (571), and Lint (5,143).

## R-043 · 2026-11-02 · Genomic successor build contract for the reconstructed bacteria

- **Decision (project owner).** Freeze `configs/graphpro_reconstruction_v3.yaml`
  for *C. jejuni* (855 positives), *C. pneumoniae* (571), and
  *L. interrogans* (5,143). Positives come from the verified primary tables
  under the P-or-S rule (R-039, R-042); the Promotech BED only corroborates.
  The reference is the RefSeq FASTA of `ref-acq-v12`, byte-identical to the
  Promotech FASTA (R-041). One same-strand genomic control per positive, GC
  within four bases, outside 100 nt of every primary-table TSS on both
  strands (R-035, R-036), not matching an active external positive. Sampling
  seed 20261021, as in v2 (owner's choice); after 100,000 random probes a
  deterministic exhaustive replicon scan selects by reservoir sampling (owner's
  choice), as in the CDS contract and EPD v5. Pairs are indivisible;
  partitioning follows homology grouping v1 with genomic-overlap edges, test
  fraction 0.20, seed 42, five inner folds.
- **Scope.** v3 reuses no v2 sequence, control, or split. Bacillus and
  Rhodobacter stay blocked; E. coli is excluded (R-040); Human and Mouse get a
  separate 251-nt successor.
- **Gates.** Every execution gate is false. Opening extraction and control
  generation is a separate decision; confirmatory use also needs evaluation
  protocol v4 to adopt homology grouping, whose MMseqs2 stage is not yet
  implemented. No data or model outcome was used.

## R-044 · 2026-11-02 · Implementation of the homology-grouping stage

- **Code.** `src/capsprom/data/homology_grouping.py` implements
  `specs/homology_grouping_protocol.md` §3: unit edges (indivisible pairs),
  MMseqs2 `easy-search` alignment edges with thresholds re-applied and a hard
  failure when a query reaches `max_seqs`, exact strand-invariant Hamming
  edges at `floor(0.20 × L)` (pigeonhole index), and genomic-overlap edges on
  the same contig. Groups are connected components; the report counts edges by
  source and source combination, mixed-label groups, the largest group, and
  the oversize flag (> 20%). Partitioning shuffles whole groups with seed 42,
  adds a group to test when it lowers the summed per-class deviation from the
  20% targets, and assigns stratified group 5-fold inner folds (seed 42);
  cross-partition edges are counted and must be zero. Settings load from
  `configs/homology_grouping_v1.yaml`.
- **Tool.** The MMseqs2 binary of R-027 in WSL (`mmseqs-linux-avx2.tar.gz`
  SHA-256 `bd9b0234…`, version `8cc5ce367b5638c4…`, binary SHA-256
  `b7ef6e0e33df5dd4…`); each run records the binary hash, version, and full
  command line.
- **Tests.** `tests/test_homology_grouping.py`: synthetic fixtures for every
  edge source, the hit cap, components, oversize, class-targeted partition,
  zero cross-partition edges, and determinism. An integration test runs the
  real binary when `CAPSPROM_MMSEQS` is set; it recovered a 10-nt shifted copy
  and a reverse-complement copy and joined no unrelated window.
- **Not done.** No dataset was grouped. The stage binds confirmatory data only
  through evaluation protocol v4, and the v3 builder that feeds it is not yet
  implemented. No data or model outcome was used.

## R-045 · 2026-11-02 · Builder for graphpro-reconstructed-v3

- **Contract amendment before first use.** The external-positive rule of
  `configs/graphpro_reconstruction_v3.yaml` now names the source of the active
  positive sequences as in the EPD v5 builder:
  `configs/dataset_dependency_manifest_v3.yaml` (SHA-256 `70a24063…`, 18
  datasets) and the regenerated-v3 strict-DNA processed root. No state, output,
  or run of v3 existed; contract SHA-256 is now `b18a00ad…`.
- **Code.** `src/capsprom/data/primary_tss_tables.py` holds the primary-table
  readers, moved from the R-035 script (its summary and the CDS inventory v2
  summary reproduce byte-for-byte: `878c8933…`, `d351fdd5…`).
  `src/capsprom/data/bacterial_reconstruction.py` selects P-or-S loci in stable
  order, builds the complete-table exclusion set, and generates same-strand
  controls with GC count within four, random probes then the shared EPD
  exhaustive scan with reservoir sampling, external-positive rejection, and
  independent re-verification; a positive without any admissible control is
  recorded as a failure. `scripts/build_graphpro_reconstruction_v3.py` plans
  by default (hash checks, declared versus observed counts, window screening;
  writes nothing) and, with `--execute`, runs only the gated stages and writes
  each dataset once, atomically, under `data/interim/graphpro_reconstructed_v3/`.
- **Tests.** `tests/test_bacterial_reconstruction.py`: class selection and
  order, exclusion of non-positive TSS classes on both strands, strand and GC
  rules, non-overlap, determinism, exhaustive fallback, recorded failure,
  external-positive rejection, refusal of an incomplete known set, grouping
  coordinates.
- **Plan run.** Observed counts equal the declared ones (855/1,905; 571/571;
  5,143/45,562). Screening rejects 1 *C. pneumoniae* and 19 *L. interrogans*
  windows, as in F-119. `--execute` refuses while the gates are closed; nothing
  was written and no control was generated. No model outcome was used.

## R-046 · 2026-11-02 · Execution of graphpro-reconstructed-v3

- **Decision (project owner).** Open extraction, control generation,
  grouping, and split for v3. `configs/graphpro_reconstruction_v3_execution_v1.yaml`
  (SHA-256 `83da8e0b…`) extends the v3 contract by hash (`b18a00ad…`), changes
  only the gates, and pins the MMseqs2 binary of R-027 (`b7ef6e0e…`), which the
  script verifies. Training and confirmatory use stay closed.
- **Run.** `scripts/build_graphpro_reconstruction_v3.py --execute` in WSL; the
  script now resolves hash-bound `extends`. Outputs under
  `data/interim/graphpro_reconstructed_v3/` (not committed); build manifest,
  pair ledger, group table, and MMseqs2 hit table SHA-256 prefixes:

  | Dataset | Pairs | Manifest | Pair ledger | Group table | Hits |
  | --- | ---: | --- | --- | --- | --- |
  | *C. jejuni* | 849 | `2ca8f3d3…` | `cab3ce1c…` | `32e3108e…` | `3718c19f…` |
  | *C. pneumoniae* | 570 | `3e73b6b3…` | `17727d0f…` | `f22f0555…` | `ce5aef23…` |
  | *L. interrogans* | 5,123 | `8ec1a64b…` | `f5c659a5…` | `03aa0b93…` | `e34ece9f…` |

- **Results.** No control failure and no exhaustive fallback. The
  post-generation filter removed 6 (*C. jejuni*) and 1 (*L. interrogans*)
  pairs whose positive window repeats another positive. An independent scratch
  audit of the written files found 0 controls within 100 nt of any
  primary-table TSS, every GC difference within four bases, every control on
  its positive's strand, no duplicate strand-invariant identity, no pair split
  across partitions, and 0 cross-partition edges. Test sets are 20% of each
  class (170/170, 114/114, 1,025/1,025 pairs). Mean control-minus-positive GC
  count: +1.88, +1.57, and +0.01. Finding F-120 concerns the
  *L. interrogans* grouping.
- No model was trained and no test outcome exists.

## R-047 · 2026-11-03 · Null and annotation diagnostics for F-120

- **Question.** Is the 1,154-record *L. interrogans* group of F-120 produced
  by base composition, and which sequences carry its alignment edges?
  Descriptive diagnostics only; no contract, build, or split changed.
- **Null test.** Every v3 record of the three bacteria was shuffled per
  sequence, once preserving mononucleotide and once (first-order Markov)
  dinucleotide composition, seed 20261103, and searched with the R-046 MMseqs2
  binary and settings. Scratch script SHA-256 `5cb5af48388962fb…`; result
  `95bbce5343d8bb9f…`.
- **Annotation.** The group records were intersected with the
  `ref-acq-v12` RefSeq GFF (CDS products, RNAs, mobile and repeat features)
  and compared with the remaining records; shared 20-mers were counted.
  Scratch script `ac05001793996404…`; result `bb3f442b1af17078…`. Not kept in the repository.
- **Finding.** F-121. The group is not a composition artifact, so a
  composition-calibrated threshold would not change it; homology grouping v1
  is kept unchanged.

## R-048 · 2026-11-03 · Frozen repeat-linked strata for reconstructed bacteria

- **Decision (project owner).** Predeclare a secondary stratified report
  before any model result: `configs/graphpro_reconstruction_v3_repeat_strata_v1.yaml`
  (SHA-256 `3b4b6805…`). A record is `repeat_linked` when it has a non-self
  MMseqs2 hit at the homology-grouping thresholds in its dataset's v3 hit
  table (hashes pinned). The primary outcome is unchanged; strata are never
  used for selection.
- **Counts read while freezing.** Repeat-linked records are mostly positives
  across each dataset (*L. interrogans* 869 of 1,270; *C. jejuni* 173 of 179;
  *C. pneumoniae* 32 of 32), whereas controls dominate the largest
  *L. interrogans* group (F-121). This corrects the earlier reading that
  controls are more often repeat-linked overall. Because the test
  repeat-linked strata are almost all positive (159/15, 33/0, 14/0), the
  frozen metric is sensitivity per stratum and its paired-bootstrap contrast;
  specificity and MCC are reported only where a stratum holds at least 30
  negatives. The counts were read only to choose defined metrics.
- **Output.** `scripts/assign_repeat_strata_v3.py` wrote
  `data/interim/graphpro_reconstructed_v3_repeat_strata_v1/` (not committed;
  summary SHA-256 `bf3fb32f…`). No build or split changed.

## R-049 · 2026-11-03 · CDS-derived control panels on graphpro-reconstructed-v3

- **Decision (project owner).** Build the CDS panel from the v3 genomic
  build. `configs/cds_negative_control_v3.yaml` (SHA-256 `b280eed0…`) extends
  v2 by hash, pins the three v3 build manifests and the MMseqs2 binary, and
  opens control generation and split inheritance; training and test
  evaluation stay closed.
- **Code.** `sample_cds_controls` in `src/capsprom/data/cds_controls.py`
  (frame cycle, GC caliper, random probes then a full frame scan with
  reservoir sampling, non-overlap with v3 controls and selected CDS controls,
  strand-invariant identity exclusion of v3 records and active external
  positives) with fixture tests; `scripts/build_cds_controls_v3.py` (v3
  partitions and groups inherited, homology edges of CDS controls against all
  v3 records, cross-partition drops, test intersection, diagnostics). Outputs
  under `data/interim/graphpro_reconstructed_v3_cds_v1/` (not committed);
  manifests `7e42d499…` (Cje), `49f8d494…` (Cpne), `ded18af1…` (Lint).
- **Results.** *C. jejuni*: 827 of 849 pairs (19 failures, median positive GC
  6 of 81; 3 cross-partition drops), test intersection 164 of 170.
  *C. pneumoniae*: 536 of 570 (34 failures, median GC 11), intersection 110 of
  114. Frame proportions are uniform; controls are 1.7–2.3 G/C bases richer
  than their positives on average. *L. interrogans*: 1,421 of 5,123 (3,679
  failures), intersection 278 of 1,025 (finding F-123).
- **Status.** The *L. interrogans* CDS panel is not usable: its failures
  follow sampling order, which is genomic position, so the retained positives
  are positionally biased. It is kept as provenance. The *C. jejuni* and
  *C. pneumoniae* panels behave as the protocol foresees. No model was trained.

## R-050 · 2026-11-03 · *L. interrogans* excluded from the CDS condition

- **Decision (project owner).** Remove *L. interrogans* from the CDS-derived
  condition (F-123). `configs/cds_negative_control_v4.yaml` extends v3 by hash,
  restricts the scope to *C. jejuni* and *C. pneumoniae*, pins their v3-built
  panels (manifests `7e42d499…`, `49f8d494…`) as the valid ones, and closes
  generation; nothing is rebuilt. The *L. interrogans* CDS panel stays as
  provenance only; its genomic panel is unaffected. No model outcome existed.

## R-051 · 2026-11-03 · Distribution and dependency audit of the v3 panels

- **Procedure.** `scripts/audit_graphpro_v3_distribution_dependency.py` with
  `configs/graphpro_v3_distribution_dependency_audit_v1.yaml` (SHA-256
  `e48a530d…`; v3 and CDS manifests, dependency manifest v3, and MMseqs2
  binary pinned). Per panel: GC and positional composition (all and test),
  two-sided Mann–Whitney and KS on GC with Holm across the five panels.
  Dependency: exact strand-invariant sharing and an all-versus-all MMseqs2
  search (homology-grouping settings) of the three v3 genomic datasets against
  each other and the 18 eligible datasets, with the manifest-v3 join rule
  (more than 10 records with a cross-dataset neighbour). Outputs in
  `outputs/reports/graphpro_v3_distribution_dependency_v1/` (manifest
  `220f7ce7…`; not committed). Descriptive; no model output read.
- **Findings.** F-124, F-125.
- **Open decisions.** A dependency manifest v4 that adds the v3 datasets
  (Cpne in `cdbprom-chlamydophila`, Cje and Lint as own clusters) is part of
  the eligibility gate; the residual GC gap of F-124 needs a reporting or
  construction decision before confirmatory use.

## R-052 · 2026-11-03 · Residual GC gap reported as a limitation

- **Decision (project owner).** Keep the v3 genomic and CDS panels unchanged
  and report the F-124 GC gap as a limitation, instead of rebuilding with a
  narrower caliper (which would drop AT-extreme *C. jejuni* promoters).
- **Reference baseline.** `configs/graphpro_v3_gc_only_reference_v1.yaml`
  freezes a one-feature GC logistic regression, fitted on training only, whose
  test MCC is reported beside every model on the five panels with a paired
  bootstrap on shared test indices. It is descriptive and never used for
  selection. Its gates are closed until model training opens. No model
  outcome existed.

## R-053 · 2026-11-03 · Dependency manifest v4

- **Decision (project owner).** Create `configs/dataset_dependency_manifest_v4.yaml`
  from v3 by the unchanged manifest-v3 rule and F-125: the 18 eligible
  datasets keep their 12 clusters; *C. pneumoniae* v3 joins
  `cdbprom-chlamydophila`; *C. jejuni* and *L. interrogans* v3 form
  `graphpro-v3-campylobacter` and `graphpro-v3-leptospira` (21 datasets, 14
  clusters). The three v3 datasets are marked
  `candidate_pending_eligibility`; listing them assigns clusters only, and
  their CDS panels share their cluster. v3 stays bound by its existing users.
  A test checks that no eligible cluster changed and that the counts agree.

## R-054 · 2026-11-03 · Evaluation protocol v4 (design)

- **Decision (project owner).** Freeze `configs/evaluation_protocol_v4.yaml`
  as the successor of v3, design-locked with confirmatory ranking closed.
  Owner choices: (1) every dataset, including the 18 eligible ones, is
  repartitioned by homology grouping v1 (partitions, inner folds, and the
  bootstrap unit become homology groups); the record-level v3 partition is a
  predeclared sensitivity reported side by side; (2) domain windows apply,
  81 nt for prokaryotes and 251 nt for eukaryotes, so the five CNNProm
  eukaryotic datasets must be rebuilt at 251 nt before execution; (3) datasets
  enter only through an eligibility manifest, so the three GraphPro v3
  candidates join after their per-organism approval.
- **Bindings.** Dependency manifest v4 and homology grouping v1 by SHA-256;
  secondary reports (repeat strata, GC-only reference, CDS condition v4) for
  the reconstructed bacteria. New gates `grouped_domain_window_builds_complete`
  and `group_bootstrap_fixture_validated` are false. All other inference rules
  are unchanged from v3. v3 remains the active protocol of existing results,
  which stay exploratory. No data or model outcome was used.

## R-055 · 2026-11-03 · Homology-grouped domain-window builds of the 18 eligible datasets

- **Decision (project owner).** Build the evaluation-protocol-v4 partitions.
  `configs/grouped_domain_window_build_v1.yaml` (SHA-256 `58581a27…`) pins every
  source file, the v4 protocol, homology grouping v1, and the MMseqs2 binary.
  The 13 prokaryotic datasets pool their v3 filtered 81-nt records (train and
  test) unchanged, so the record-level v3 partition remains a like-for-like
  sensitivity. The 5 CNNProm eukaryotic datasets are rebuilt from their
  canonical collections (identified by matching every v3 crop to positions
  140–221 of one collection) at the native 251-nt window, through the v3
  filter stages (`src/capsprom/data/grouped_builds.py`, fixture-tested).
  Edges are MMseqs2 alignment and exact Hamming at ⌊0.20 L⌋ (16 and 50);
  genomic overlap is not applied in the `orig` condition. Test fraction 0.20,
  seed 42, five stratified group folds.
- **Run.** `scripts/build_grouped_domain_window_v1.py` in WSL (resumable,
  atomic per dataset); outputs under
  `data/processed/assembled_datasets/grouped_domain_window_v1/` (not
  committed; concatenated build manifests SHA-256 `e84435186b8663fe…`).
- **Audit.** An independent scratch audit of every `records.csv` (hash checked
  against its manifest) found 0 groups split across partitions, 20% test
  fractions per class, only domain-window lengths, and no duplicate sequence.
  No group exceeded the 20% review limit. Finding F-126.
- The v4 gate `grouped_domain_window_builds_complete` is satisfied; it will be
  set in an execution successor of the protocol, not by editing v4.

## R-056 · 2026-11-03 · Group-bootstrap fixture

- **Code.** `paired_stratified_bootstrap_mcc` in
  `src/capsprom/statistical_comparison.py` gains an optional `groups` vector.
  With it, whole groups (homology groups under evaluation protocol v4) are
  resampled with replacement, as many as there are groups, with shared indices
  for every model and seed; a draw lacking either class is redrawn. The result
  states its `bootstrap_unit`. Without `groups` the record-within-class
  behaviour is unchanged.
- **Fixture.** `tests/test_statistical_comparison.py`: 20 groups of 10
  identical records with perfectly correlated errors give the same point effect
  (0.40) but a 95% interval of [0.261, 0.540] at record level and
  [−0.038, 0.861] at group level, so record resampling understates uncertainty
  when records are dependent; also reproducibility, singleton groups, and
  input validation.
- The v4 gate `group_bootstrap_fixture_validated` is satisfied; like the build
  gate, it is set in an execution successor of the protocol. No data or model
  outcome was used.

## R-057 · 2026-11-03 · Manual review sample for the GraphPro v3 candidates

- **Decision (project owner).** Prepare eligibility gate 7.
  `configs/graphpro_v3_manual_review_v1.yaml` freezes 20 pairs per organism
  (10 per strand, lowest SHA-256 rank of the pair id) and five checks:
  positive in the primary table with P or S class, positive and control
  sequences against NCBI, control TSS margin, and CDS-control placement.
  `scripts/prepare_graphpro_v3_manual_review.py` wrote
  `docs/provenance/manual_review_graphpro_v3/review_sheet.csv` (60 rows,
  SHA-256 `5c414932…`), with instructions in the same folder. All partitions
  are represented. The review itself is the owner's and is pending; no
  eligibility changed.

## R-058 · 2026-11-03 · Manual review of the GraphPro v3 candidates

- **Review (project owner).** The filled sheet was returned on 2026-11-03 and
  replaces the blank one at
  `docs/provenance/manual_review_graphpro_v3/review_sheet.csv` (SHA-256
  `a72b0e80…`). Its 18 data columns are identical to the frozen sheet
  (`5c414932…`, R-057); only the five check columns were filled.
- **Result.** Every applicable check is `yes` in all 60 rows; no
  `reviewer_notes` were needed.

  | Organism | Rows | A–D | E (CDS control) | Result |
  | --- | ---: | --- | --- | --- |
  | *C. jejuni* | 20 | 20 yes | 18 yes, 2 n/a (no CDS control) | pass |
  | *C. pneumoniae* | 20 | 20 yes | 20 yes | pass |
  | *L. interrogans* | 20 | 20 yes | 20 n/a (no CDS panel) | pass |

- Eligibility gate 7 (manual sample audit) passes for the three organisms. No
  record was relabeled and no other gate changed.

## R-059 · 2026-11-03 · Project seed policy

- **Decision (project owner).** Fix the project seeds before the definitive
  runs. `specs/seed_policy.md` (commit `e16ed94`) gives each seed one role:
  the ten run seeds `13 … 293`, partition seed 42, one dated sampling seed per
  data procedure, and one dated resampling seed per evaluation protocol
  (`20260715` in evaluation protocol v4).
- **Reserve block.** Ten further run seeds (`337, 379, 421, 463, 509, 547, 593,
  631, 673, 719`, all prime) are predeclared. They are used only as a whole
  block, activated by a new versioned protocol before any test access, for a
  reason independent of test results.
- **Rationale.** The SD of seed means in the completed ten-seed tranches
  (0.006–0.008 MCC) gives a standard error of about 0.002–0.0026, enough for
  dataset-level estimates. With zero failures the one-sided 95% upper bound
  on a collapse rate is 0.259 with ten seeds and 0.139 with twenty, which is
  why the reserve exists.
- **Open requirement.** Training runners must record device, driver, and
  library versions in their MLflow runs before the definitive runs; only
  `src/capsprom/feasibility.py` does so today. No contract, partition, gate,
  or outcome was used or changed.

## R-060 · 2026-11-04 · Synthetic shuffle out of scope for definitive runs

- **Decision (project owner).** The `synthetic_shuffle` panel of
  `specs/negative_control_protocol.md` is not planned for the definitive runs.
  It stays defined in the protocol and in
  `configs/negative_control_evaluation_v1.yaml`, which is unchanged, so earlier
  references remain traceable.
- **Exceptions.** Workflows whose source design is a shuffle keep it: the
  Bhandari Human leakage-controlled shuffle condition and the Bhandari
  `orig-pub` replays. Shuffles used as audit tools, such as the
  composition check of F-121, are unaffected.
- **Rationale.** The panel was already optional and outside the initial
  evaluation matrix; generating shuffles is cheap, but each extra panel adds
  training and evaluation over models, seeds, and datasets. The GC-only
  reference (R-052) covers the composition baseline of the definitive
  comparison. Reinstating the panel requires a new versioned decision before
  any test access. No data, contract, partition, gate, or outcome was used or
  changed.

## R-061 · 2026-11-04 · Mapping v3 acceptance audit and CDBProm/CNNProm control feasibility

- **Procedure.** `scripts/audit_mapping_acceptance.py` with
  `configs/reference_coordinate_mapping_v3_acceptance_v1.yaml` (SHA-256
  `e6ce37be…`) reads the persisted v3 record and locus tables, recounts
  criteria 1-2, applies Stage B1 to CNNProm *E. coli* (F-098 rule) and an
  exploratory probe to CNNProm *B. subtilis* negatives, counts B3 input, and
  freezes a manual-audit sample. Summary
  `manifests/provenance/reference_coordinate_mapping_v3/acceptance_v1.json`;
  sheet `docs/provenance/manual_review_mapping_v3/review_sheet.csv` (83 rows,
  SHA-256 `ad8942ca…`). Source-only inventory of TSS exclusion sources in
  `docs/cdbprom_cnnprom_genomic_control_feasibility.md`. No model output read;
  nothing remapped, generated, or partitioned.
- **Findings.** F-127 to F-130.
- **Open decisions (project owner).** Criterion 7 (R-011 counts do not exist,
  F-093); the manual sample review (criterion 8); whether CNNProm *E. coli*
  becomes the genomic-control pilot.

## R-062 · 2026-11-04 · Mapping criterion 7, RegulonDB TSS acquisition, and E. coli control capacity

- **Decisions (project owner).** (1) Criterion 7 of the mapping protocol is
  tested against the per-category counts of the R-028 exact-search pilot
  (F-092) in place of the unavailable R-011 counts (F-093). (2) The complete
  *E. coli* TSS exclusion set is the union of all 16 RegulonDB
  high-throughput TSS datasets (source REGULONDB) and the curated PromoterSet.
- **Criterion 7.** Mapping v1 uses the same references as R-028. Pilot versus
  v1: single locus 36,185 vs 36,185; several 159 vs 160; none 180 vs 179
  (169 unmapped + 10 not evaluated). One record moves from none to several.
  v1 added IUPAC-compatible matching after the pilot: one *H. pylori* negative
  gains an IUPAC locus beside its exact one, and four *P. aeruginosa* records
  map only through IUPAC loci. The pilot outputs stayed in scratch, so the
  one-record accounting cannot be reconstructed exactly. Finding F-131.
- **Acquisition.** `scripts/acquire_regulondb_tss.py` with
  `configs/regulondb_tss_acquisition_v1.yaml`: 94 GraphQL responses stored byte
  for byte with query and SHA-256 under ignored
  `data/acquired/regulondb_tss_acquisition_v1/`; manifest in
  `manifests/provenance/regulondb_tss_acquisition_v1/`. RegulonDB release 14.0
  (PromoterSet created 2026-02-25). No upstream digest exists (trust on first
  use); the RegulonDB licence forbids redistribution, so nothing raw is
  committed.
- **Capacity.** `scripts/inventory_ecoli_control_capacity.py` with
  `configs/ecoli_control_capacity_v1.yaml` (SHA-256 `8f032077…`); summary
  `manifests/provenance/ecoli_control_capacity_v1/capacity_summary.json`.
  Positives are placed on NC_000913.3 by exact search instead of a coordinate
  lift. Findings F-132, F-133. No control generated, no partition changed, no
  model output read.
- **Open.** Manual mapping sample (criterion 8); then a pilot contract for
  CNNProm *E. coli* genomic controls (seed, attempt ceiling, GC caliper).

## R-063 · 2026-11-04 · Manual sample review of mapping v3 (criterion 8)

- **Review (project owner).** The filled sheet was returned on 2026-11-04 at
  `docs/provenance/manual_review_mapping_v3/review_sheet.csv`. Its 83 rows and
  11 data columns are identical to the frozen sheet (`ad8942ca…`, R-061); only
  the check columns were filled. As returned (SHA-256 `a32b9011…`), every row
  read `yes` in both checks, including the 31 rows without a single locus.
- **Correction (project owner's instruction).** The README requires
  `check_locus_in_ncbi = n/a` for rows with no single locus, so it was set to
  `n/a` in the 27 `ambiguous` (`multiple_loci`) and 4 `not_evaluated`
  (`ambiguous_bases`) rows; no other cell changed. Final sheet SHA-256
  `725a39ec…`.
- **Result.** No `no` and no `reviewer_notes`.

  | Status | Rows | Locus in NCBI | Assembly matches source |
  | --- | ---: | --- | --- |
  | `verified` | 44 | 44 yes | 44 yes |
  | `inconsistent` (`assembly_conflicting`) | 8 | 8 yes | 8 yes (documented substitute, F-104) |
  | `ambiguous` (`multiple_loci`) | 27 | 27 n/a | 27 yes |
  | `not_evaluated` (`ambiguous_bases`) | 4 | 4 n/a | 4 yes |

- Criterion 8 of `specs/reference_coordinate_mapping_protocol.md` passes for
  mapping v3. Its locus check covers the 52 single-locus rows only. No record,
  status, or gate changed; the remaining acceptance items of F-100 are
  unaffected by this review.

## R-064 · 2026-11-04 · CNNProm E. coli genomic-control pilot contract (design)

- **Decision (project owner).** Draft
  `configs/cnnprom_ecoli_genomic_control_pilot_v1.yaml` for the
  `genomic_gc_matched` condition of CNNProm *E. coli*
  (`cnnprom-ecoli-sigma70.recon-genomic-v1`), the pilot named in R-062.
  Positives are placed on NC_000913.3 by exact search; the exclusion set is
  the RegulonDB union (F-132) plus every locus of every positive, r = 100 on
  both strands; GC caliper 4; one same-strand control per positive.
- **Problem positives.** A scratch identification found five: two with multiple
  loci, two near a union TSS, and one shifted from its named TSS; row-level detail
  is redacted under the RegulonDB EULA (R-081). The contract resolves multiple loci by union promoter name and
  header coordinate and classes TSS support as exact, near (±2 nt), shifted,
  or none, each with a declared action. No label is changed and no window is
  recropped. The cases must be reproduced by versioned code before freezing.
- **Accepted proposals.** Sampling seed 20261104; controls overlapping native
  CNNProm negatives are rejected; the residual GC gap is reported with the
  GC-only reference (R-052); near tolerance 2 nt; shifted records stay in
  both panels and are excluded from positional analyses.
- All execution gates except `open_decisions_resolved` remain false. No
  control generated, no partition changed, no model output read.

## R-065 · 2026-11-04 · CNNProm E. coli pilot builder and reproduction of the five cases

- **Code.** `src/capsprom/data/ecoli_genomic_pilot.py` implements the positive
  policy of `configs/cnnprom_ecoli_genomic_control_pilot_v1.yaml`: RegulonDB
  union, exact placement on NC_000913.3, multi-locus resolution by PromoterSet
  name and header coordinate, and TSS-support classes (signed distance
  `reference − record` in transcription direction, negative = upstream).
  Native CNNProm negatives are placed on every exact NC_000913.3 locus and
  become blocked intervals. `scripts/build_cnnprom_ecoli_genomic_pilot.py`
  verifies the genome and every RegulonDB response hash, places the
  positives, checks the contract's observed cases, and writes the placement
  summary (committed) and ledger (ignored, SHA-256 `916ebb1d…`); `--execute`
  refuses while `contract_frozen` or `builder_fixture_tested` is false.
- **Fixtures.** `tests/test_ecoli_genomic_pilot.py` mirrors the five
  situations on a synthetic genome (resolved and unresolved multi-locus,
  near on both strands, shifted, none), the exclusion of every positive locus,
  out-of-range RegulonDB rows, and native-negative placement.
- **Contract edits (draft, before freezing).** `multiple_loci` gains the
  header offset rule left implicit in R-064 (offset of the nearest
  single-locus, strand-agreeing positive) and `header_agreement_tolerance_nt:
  2`; `negative_policy` gains `regulondb_acquisition`.
- **Result.** All five cases reproduce (F-134). No control generated, no
  partition changed, no model output read; all gates are unchanged.
- **Open before freezing.** `external_active_positive_identity` names
  dependency manifest v4 but not its SHA-256, dataset count, or the processed
  root of the active datasets; the builder refuses to generate until they are
  declared. Grouping and split are not yet implemented for this pilot.

## R-066 · 2026-11-04 · Nearest-GC-first control selection for the E. coli pilot

- **Decision (project owner).** Taken in a forked session and relayed to this
  one; the owner's words: "Adote as recomendações: * predeclarar o 'GC mais
  próximo primeiro', com ±4 como teto; * manter a referência só-GC de
  qualquer forma; * medir a diferença residual como diagnóstico." This
  supersedes R-064's `residual_gc_gap` choice.
- **Rule.** Among windows that pass every exclusion rule (unchanged), the
  control is the one with the smallest absolute G/C count difference to its
  positive; four bases stay a hard ceiling. Within one distance, candidates are
  tried in a permutation seeded by the sampling seed and the positive locus;
  positives are processed in stable source order. The v3 bacterial panels
  accept the first candidate within the caliper, so the two rules' GC gaps are
  not compared as one. Rationale: F-124 (asymmetric density inside the caliper
  for AT-rich positives) and F-133 (about 26 free slots per positive).
- **Code.** `admissible_windows` indexes every start that passes the static
  rules (strict DNA, the both-strand TSS radius, native-negative blocks) by GC
  count; `select_nearest_gc_controls` applies the dynamic rules (overlap with
  selected controls, strand-invariant identity with positives, external
  positives, and selected controls). The builder re-verifies every control
  with `find_control_exclusion_violations` and `blocked_violations`. The shared
  `reconstruct_bacterial_controls` is not changed. Fixtures: brute-force
  equality of the admissible index, minimal-distance choice, ceiling,
  determinism and seed dependence, forbidden identities, failure, and blocked
  re-verification.
- **Contract.** `negative_policy.control_selection` replaces the probe and
  exhaustive-scan fields; `residual_gc_gap` becomes a diagnostic and the
  GC-only reference stays beside every model. Draft SHA-256 `98369f01…`.
  Plan mode re-run: the five cases still reproduce. No control generated; all
  gates unchanged.

## R-067 · 2026-11-04 · Closing the three open points of the E. coli pilot contract

- **Decision (project owner).** The owner approved the three proposed
  solutions ("Sim, implementar"); they are recorded under
  `resolved_decisions` of `configs/cnnprom_ecoli_genomic_control_pilot_v1.yaml`.
- **External active-positive identity.** The scope is all 21 datasets of
  dependency manifest v4 (SHA-256 `e46826c6…`): the 18 eligible datasets from
  their `grouped_domain_window_v1/<dataset>/records.csv` (label 1, the records
  evaluation protocol v4 uses) and the three graphpro-reconstructed-v3
  candidates, which have no grouped build, from their v3 `pair_ledger.csv`
  (`positive_sequence`). Every file is hash-pinned in the contract; the
  builder aborts if the declared sources differ from the manifest. Only 81-nt
  positives can match, so the 251-nt eukaryotic positives are read and cannot
  match. 22,765 distinct 81-nt sequences are read.
- **Grouping and split.** Each source record (positives and negatives) is
  matched to the native grouped build `cnnprom-prokaryotic-Ecoli` by
  (label, sequence); the builder aborts unless the match is one to one. It is:
  3,839 records, positives 168 test and 671 train. Each control inherits its
  positive's group and partition label (test or train fold). Under
  `--execute`, homology grouping v1 (MMseqs2 binary pinned, alignment, Hamming,
  and genomic-overlap edges; coordinates for controls and single-locus
  positives only) runs on every native record plus every control, and a
  control with an edge to another partition label is dropped with its pair and
  written to `cross_partition_drops.csv`, as in `scripts/build_cds_controls_v3.py`.
  The native split is never recomputed. The build writes `test_intersection.csv`.
- **Real-data validation.** Plan mode now runs a static capacity check before
  any control exists: 1,525,588 admissible windows (3,064,926 removed by the
  TSS radius, 51,058 by native-negative blocks); all 839 genomic-panel
  positives have an admissible window at GC distance 0; no admissible window
  equals an active external positive (the two genome windows equal to
  CDBProm *S. Typhimurium* positives are not admissible). The check ignores
  competition between positives; real failures will appear in
  `control_failures.csv` of the immutable build.
- **Code.** `ecoli_genomic_pilot.py` gains `read_active_positives`,
  `native_assignments`, `cross_partition_links`, `nearest_gc_capacity`, and
  `forbidden_admissible_windows`, each with fixtures. Contract draft SHA-256
  `c9294b63…`; the five observed cases still reproduce.
- **State.** No control generated, no partition changed, no model output read.
  `contract_frozen` and `builder_fixture_tested` stay false until the owner
  freezes the contract.

## R-068 · 2026-11-05 · CNNProm E. coli genomic pilot contract frozen

- **Decision (project owner).** Freeze `configs/cnnprom_ecoli_genomic_control_pilot_v1.yaml`
  in place rather than in a v2 successor: no state file or build exists for
  it, and no other contract or spec cites its draft hashes (checked with
  `git grep`; only R-066/R-067 and the regenerated placement summary do).
  The spec's "successor contract" is the pilot contract after the
  feasibility inventory, which v1 is.
- **Edits.** `version: 1.0.0`, `status: frozen_before_any_model_result`,
  `contract_frozen` and `builder_fixture_tested` set to true (fixtures in
  `tests/test_ecoli_genomic_pilot.py`, R-065 to R-067), and
  `observed_cases_status` now cites the versioned reproduction. No scientific
  parameter changed. Frozen SHA-256 `f68676e9ae036c0452176a6628d4cd42f426a49c7fc820d61acbd4673f77be76`.
- **Plan mode re-run.** The placement summary is regenerated against the
  frozen hash; the five cases still reproduce.
- **State.** No control generated yet; any further change needs a new
  versioned contract.

## R-069 · 2026-11-05 · CNNProm E. coli genomic pilot control build

- **Run.** `scripts/build_cnnprom_ecoli_genomic_pilot.py --execute` under the
  frozen contract (SHA-256 `f68676e9…`) with the pinned MMseqs2 binary
  (`b7ef6e0e…`, version `8cc5ce36…`). Output, ignored by git:
  `data/interim/cnnprom_ecoli_genomic_pilot_v1/builds/cnnprom-ecoli-sigma70.recon-genomic-v1/`,
  `build_manifest.json` SHA-256 `31fda2c70c397285d23779e4f6f2cf56e64bb7685ed411a67cf8f5a566f2d89c`,
  `pair_ledger.csv` `9d604b2f…`.
- **Result (F-136).** 839 controls selected, none failed, all at GC distance
  0; independent re-verification found no TSS-radius or blocked-interval
  violation. The pair filter removed one positive-duplicate pair (rraBp1,
  whose window is the reverse complement of argIp's), leaving 838 pairs.
  Grouping edges: 1,007 alignment, 7 Hamming, 156 genomic overlap; 0
  cross-partition drops; 168 test and 670 train pairs; test intersection 168.
- **State.** Gate `controls_generated` is satisfied by this build; the
  contract is not edited (frozen). Next: distribution and dependency audit,
  then the manual sample audit. No model trained, no test outcome read.

## R-070 · 2026-11-05 · Distribution and dependency audit of the E. coli genomic pilot

- **Procedure.** `scripts/audit_graphpro_v3_distribution_dependency.py` (the
  R-051 audit, reused) with `configs/cnnprom_ecoli_genomic_pilot_audit_v1.yaml`
  (SHA-256 `4a87a468…`). Two generalizations, behaviour-preserving for the v3
  config: a ledger that already carries `partition` is read directly, and the
  comparison datasets can come from the hash-pinned sources of a frozen
  contract (here the 21 sources of the pilot contract `f68676e9…`, both
  labels). Overlaps are reported for every audited panel, not only
  `graphpro-` names. Output, ignored by git:
  `outputs/reports/cnnprom_ecoli_genomic_pilot_audit_v1/`, manifest
  `a36c6143…`. No model output read; no dataset changed.
- **Result (F-137).** GC distributions of positives and controls are
  identical; the largest positional total variation is 0.243 at the TSS base
  (+1), then −11 (0.220) and −7 (0.185), the −10 region; median over
  positions 0.050. Exact sharing: 838 positives with cnnprom-prokaryotic-Ecoli
  (expected) and 1 positive with CDBProm *S. Typhimurium*; no control shares
  an exact identity with any dataset. Alignment neighbours: 838 records with
  cnnprom-prokaryotic-Ecoli, 134 with *S. Typhimurium*, 79 with *K.
  pneumoniae*; 9 alignment edges are opposite-label (3, 4, 2). The pilot is
  proposed into `enteric-cross-source`, the cluster of its native dataset.
- **State.** Gate `distribution_and_dependency_audit` satisfied by this audit
  (recorded here; the frozen contract is not edited). Next: manual sample
  audit, then the eligibility manifest.

## R-071 · 2026-11-05 · Manual review sample of the E. coli genomic pilot

- **Sample.** `configs/cnnprom_ecoli_genomic_pilot_manual_review_v1.yaml`
  freezes 25 pairs of the pilot build (`31fda2c7…`): the five contract
  observed cases plus 20 random pairs (10 per strand, lowest SHA-256 rank of
  the record id). `scripts/prepare_cnnprom_ecoli_genomic_pilot_manual_review.py`
  wrote `docs/provenance/manual_review_ecoli_genomic_pilot/review_sheet.csv`
  (SHA-256 `e294e297…`), with instructions in the folder README; it refuses
  to overwrite the sheet. No check result or model output was read.
- **Checks.** A, positive TSS in RegulonDB by promoter id, name, strand, and
  declared support distance; B, positive sequence against NCBI; C, control
  sequence, strand, and G+C count against NCBI; D, no RegulonDB TSS within
  100 nt of the control. A direct RegulonDB promoter URL was tried and does
  not resolve, so the sheet gives the promoter id and the README points to
  the gene pages and the acquired PromoterSet.
- **State.** Review pending (owner).

## R-072 · 2026-11-05 · Manual review result of the E. coli genomic pilot

- **Review.** The owner reviewed the 25 frozen pairs of R-071 and reported
  checks A, B, C, and D as `yes` on every row. No `no` was reported, and no
  sample cell changed from the frozen sheet `e294e297…`.
- **Sheet correction.** The owner first entered one `yes` per row in
  `reviewer_notes` and left A to D empty. After the owner confirmed in chat
  that each `yes` covered all four checks, the values were moved to A to D
  and `reviewer_notes` was cleared. The filled sheet is
  `docs/provenance/manual_review_ecoli_genomic_pilot/review_sheet.csv`,
  SHA-256 `e4d3a269c515b0a03b2a2037905ea03a9538300cb5de07d3d67106a91bc7508b`.
- **Result.** 25 of 25 rows pass, so the panel passes under the README
  decision rule. This rests on the owner's review; the agent did not repeat
  the checks against RegulonDB or NCBI.
- **State.** Gate `manual_sample_audit` satisfied by this review (recorded
  here; the frozen contract is not edited). Next: the eligibility manifest.

## R-073 · 2026-11-05 · Eligibility manifest v2 draft for the E. coli genomic pilot

- **Draft.** `configs/dataset_eligibility_manifest_v2.yaml` extends v1 by
  hash with a development tier. Its only panel is
  `cnnprom-ecoli-sigma70.recon-genomic-v1`, for exploratory training only.
  The confirmatory scope stays at 18 datasets, and v1 is not edited.
- **Checks.** Read from the pair ledger: 838 pairs, 81 nt of A, C, G, and T;
  838 unique positives and 838 unique controls, also under reverse
  complement; no identity shared across labels; 797 homology groups, none
  across partitions; 168 test pairs and 670 training pairs. Every SHA-256
  pinned in the manifest was recomputed from the file.
- **Dependency.** The panel is declared in `enteric-cross-source` (F-137).
  Dependency manifest v4 stays unchanged; cluster-aggregated inference over
  this panel needs a successor.
- **State.** Draft. Gate `eligibility_manifest_approved` is not satisfied
  until the owner approves. No training contract, no model run.

## R-074 · 2026-11-05 · Eligibility manifest v2 approved

- **Decision (project owner).** Approve
  `configs/dataset_eligibility_manifest_v2.yaml` as drafted in R-073,
  SHA-256 `dacf13123686c11fb7c542f713f5b0e735891ef0aea4ee022acb4d81b4e57ed8`. Only the status, approval, and decision fields changed
  from the draft.
- **Effect.** `cnnprom-ecoli-sigma70.recon-genomic-v1` is eligible for
  exploratory training only. The confirmatory scope stays at the 18 datasets
  of v1, and `project_status.py` keeps pointing to v1.
- **State.** Gate `eligibility_manifest_approved` satisfied by this approval
  (recorded here; the frozen contract is not edited). All seven gates of the
  pilot contract are now satisfied. Training still needs its own versioned
  contract and authorization.

## R-075 · 2026-11-05 · Pilot training contract draft

- **Draft.** `configs/cnnprom_ecoli_pilot_training_v1.yaml` (SHA-256
  `01049588…`) and `specs/cnnprom_ecoli_pilot_training.md` define the question,
  hypotheses, panels, grouping, seeds, models, budget, metrics, and tracking of
  the pilot. Each section separates established, proposed, and pending
  decisions. Status: draft, pending owner approval. All execution gates that
  allow data materialization, training, final fits, or test access are false.
- **Integration.** `src/capsprom/data/pilot_panels.py` builds condition files
  from the native build and the pair ledger. `protocol.fold_manifest_root` lets
  the canonical plan use inherited group-safe folds in place of
  `write_fold_manifest`, which ignores homology groups; contracts without that
  key behave as before. `tests/test_pilot_panels.py` ran one CPU inner fold on a
  fixture. No real panel was materialized.
- **Open.** Nine items, including the negative-control design successor and the
  GraphPro Human/Mouse audit gate. No model run.

## R-076 · 2026-11-05 · Visual analysis of the E. coli pilot panels

- **Procedure.** `scripts/analyze_cnnprom_ecoli_panels.py` with
  `configs/cnnprom_ecoli_panel_analysis_v2.yaml` (`df702eab…`). Output, ignored
  by git: `outputs/reports/cnnprom_ecoli_panel_analysis_v2/`, manifest
  `6932984e…`. Report: `docs/reports/cnnprom_ecoli_panel_analysis_v2/README.md`.
  Sequence-content analyses read training folds only; the test partition enters
  count tables only. The contract hash was pinned before the first run.
- **Correction.** Version 1 used PCA starts, so all t-SNE seeds were identical
  and its seed check was empty. Version 2 uses random starts and adds the
  native-negative structure. Version 1 output stays as a record and is not used.
- **Result.** F-138 to F-141. The contract was not changed; proposals P10 to P14
  are listed in the report for owner decision.
- **State.** No model output read, no control modified, no dataset changed.

## R-077 · 2026-11-06 · Genomic-overlap regrouping of CNNProm E. coli

- **Decision (project owner).** Regroup native negatives by genomic overlap
  before training (F-139, proposal P10).
- **Check before the build.** Identifier and coordinate counts only, with test
  records included, which this decision required. 3,811 of 3,839 records have one
  exact locus on NC_000913.3, and 28 are multi-locus and keep sequence edges
  only, as the protocol states. Of 4,674 overlap edges, 1,192 crossed train and
  test in the version 1 partition, 41 of them between positives and 6 between a
  positive and a negative (F-142). The genomic panel shares those positive edges.
- **Method.** `configs/grouped_domain_window_build_v2.yaml` (SHA-256 `1ae9080f…`)
  applies the existing homology protocol with the genomic-overlap edge, using the
  same assignment rule and seeds. A repair that moved only linked records was
  measured and rejected: it would be a new partition rule chosen after seeing the
  data, and it would still move 71 positives.
- **Result.** `data/processed/assembled_datasets/grouped_domain_window_v2/`,
  manifest `192174e0…`, records `786452c2…`: 1,372 groups, largest 22 records,
  no oversized group, 0 cross-partition edges, no record removed. Test has 168
  positives and 600 negatives. 650 of 3,839 records keep their partition, and 34
  of the 168 former test positives stay in test.
- **Consequences.** The version 1 build stays as a record but must not be used for
  training. The pilot contract, build, audit, eligibility manifest v2, and draft
  training contract all pin version 1 and need successors. A count with stored
  hits shows 2 pilot pairs would be dropped for cross-partition links, before
  overlap edges. Most of the new test partition was training data in R-076, so
  that analysis must be rerun on the new training folds before it informs any
  decision. No model output exists, so no test outcome was seen.

## R-078 · 2026-11-06 · E. coli pilot rebuilt on grouped build v2

- **Decision (project owner).** Rebuild the pilot chain on build v2.
- **Contract.** `configs/cnnprom_ecoli_genomic_control_pilot_v2.yaml` (SHA-256
  `a0537ea8…`, frozen before any model result) changes only the native build and
  the dataset identity, now `cnnprom-ecoli-sigma70.recon-genomic-v2`.
- **Build.** Manifest `18f815a5…`, ledger `d59af431…`. 839 controls selected, 0
  failures, all at G+C distance 0, and the same filter removal as before. 2 pairs
  were dropped for cross-partition links, leaving 836 (168 test, 668 train).
- **Equivalence.** All 836 pairs have the same positive, control sequence, and
  coordinates as build v1, so only partitions and groups changed.
- **Audit.** `configs/cnnprom_ecoli_genomic_pilot_audit_v2.yaml` (`6af11ae4…`),
  manifest `f3cbf225…`, ignored output
  `outputs/reports/cnnprom_ecoli_genomic_pilot_audit_v2/`. No control shares an
  exact identity with any dataset; opposite-label alignment edges remain 9 (3, 4, 2)
  and the proposed cluster stays `enteric-cross-source`.
- **Manual review.** Not repeated. All 25 reviewed pairs have identical sequences in
  build v2, and checks A to D do not depend on partition, so the R-072 result
  carries over. The `partition` column of the sheet is historical.
- **State.** Gates of pilot v2 are satisfied by these entries, except the eligibility
  manifest. No model output read.

## R-079 · 2026-11-06 · Successor drafts and panel analysis v3

- **Drafts.** `configs/dataset_eligibility_manifest_v3.yaml` supersedes the approved
  v2, which pinned the leaky partition; it is pending owner approval.
  `configs/cnnprom_ecoli_pilot_training_v2.yaml` (`11c5267f…`) changes only data
  pins, counts, partitions, and open items, and still has every gate closed. Unlike
  v1 it was written after a visual analysis, and it says so.
- **Analysis.** `configs/cnnprom_ecoli_panel_analysis_v3.yaml` (`3fcbfb07…`) reruns
  the same method on the new training folds. Output, ignored by git:
  `outputs/reports/cnnprom_ecoli_panel_analysis_v3/`, manifest `440e35c5…`. Report:
  `docs/reports/cnnprom_ecoli_panel_analysis_v3/README.md`. The conclusions of
  R-076 hold; numbers changed slightly.
- **Residual.** F-143. The owner decides whether multi-locus records need more (P15).
- **State.** No model output read, no panel materialized, no training gate opened.

## R-080 · 2026-11-06 · Eligibility manifest v3 approved

- **Decision (project owner).** Approve `configs/dataset_eligibility_manifest_v3.yaml`
  as drafted in R-079, SHA-256 `9dd18eb8eec768cbadd099878e48ffc1e63a0966c578eda6eb96b783041b2c43`. Only the status, approval, and decision
  fields changed from the draft.
- **Effect.** `cnnprom-ecoli-sigma70.recon-genomic-v2` is eligible for exploratory
  training only. It replaces the approval of v2 (R-074), which pinned the leaky
  partition. The confirmatory scope stays at the 18 datasets of v1, and
  `project_status.py` keeps pointing to v1.
- **State.** Gate `eligibility_manifest_approved` of pilot v2 is satisfied by this
  approval (recorded here; the frozen contract is not edited). The draft training
  contract v2 names this manifest by path and takes its hash when the owner approves
  that contract. Training still needs that approval and a separate authorization.

## R-081 · 2026-11-06 · RegulonDB license review and redaction

- **Trigger.** Commits pushed to the public repository on 2026-11-06 held row-level
  RegulonDB-derived facts. The owner asked for the license to be reviewed and the
  repository brought into line.
- **Finding.** F-144. The EULA also bars disclosing any contained data and creating
  derivative works, which is stricter than the note in R-062 and in
  `configs/regulondb_tss_acquisition_v1.yaml`. The pre-push assessment of low risk
  rested on that note, not on the license text, and it was wrong.
- **Change.** Row-level facts left tracked files. The originals of the pilot contracts
  v1 and v2, the manual review configuration, the placement summaries, and the filled
  review sheet stay local, byte for byte, and are ignored by git, so every hash pin
  still names the same content. Tracked `.public` copies and `review_summary.csv`
  replace them. R-064, F-134, a test docstring, and the review README were redacted.
  Rules and owner actions are in `docs/regulondb_license_compliance.md`, and
  `tests/test_regulondb_restricted.py` guards the restricted paths.
- **Not changed.** No dataset, control, partition, or result. Dataset identifiers,
  hashes, query text, aggregates, and CNNProm header fields stay tracked.
- **Open.** The redacted values remain in the public branch history until it is
  rewritten. Written consent from CCG-UNAM is still to be requested by the owner.

## R-082 · 2026-11-06 · Pilot training design decisions

- **Decision (project owner).** Approve `configs/cnnprom_ecoli_pilot_training_v3.yaml`
  (SHA-256 `bdb1c7916cae492af169aae8852f843b388b22df7223c224e504f4c3494b586e`). P1 approved as exploratory; P2 deferred to a successor; P4 waived
  for this pilot only; P12 approved as a secondary report; P13 decided after the pilot;
  P14 approved; P15 accepted for the pilot and revisited before definitive runs.
- **Pin.** The contract now pins eligibility manifest v3 (`9dd18eb8…`). Version 2
  stays unchanged because analysis v3 pins its hash.
- **State.** P3 and P5 to P9 stay open. Materialization, training, final fit, and test
  gates stay false, and no model ran.

## R-083 · 2026-11-06 · Genomic-overlap audit of grouped build v1

- **Question.** Does the flaw of F-142 reach the other datasets of grouped build v1?
  Build v1 applied no genomic-overlap edge, and this audit counts what that left.
- **Scope.** Counts only. Test sequences were read for identity and coordinates, no
  statistic about their content is reported, and no model output was read. No
  dataset, build, partition, contract, or gate changed.
- **Inclusion.** `configs/genomic_overlap_audit_v1.yaml` (SHA-256 `356bb478…`) audits
  a dataset when mapping v3 records its assembly evidence as `declared` or `verified`.
  Ten datasets pass. *Anabaena* and S. Typhimurium are `conflicting` (F-104). The five
  eukaryotic datasets have no mapping and their assembly stays unresolved. CNNProm
  *E. coli* is fixed in build v2. No assembly was guessed for any of them.
- **Method.** `scripts/audit_genomic_overlap.py` searches every contig on both strands
  and places a record with `place_unique_windows` only when the assembly-wide match
  is unique. Partitions come from each build's `records.csv`. An edge is at least one
  shared base.
- **Control.** The script reproduces F-142 on build v1 *E. coli* before it audits
  anything: 3,811 of 3,839 placed, 28 multi-locus, 4,674 edges, 1,192 across train and
  test (41 positive, 1,145 negative, 6 mixed), and 1,712 across inner folds.
- **Code change.** `place_unique_windows` failed on a genome with IUPAC bases, so it
  now uses the reverse complement of `exact_mapping`. Results for ACGT genomes are
  unchanged, and an exact match still needs identical bases.
- **Result.** F-145. Report in `outputs/reports/genomic_overlap_audit_v1/` (ignored),
  counts SHA-256 `b570ee9d…`.

| Dataset | Placed | Rate | Multi-locus | Edges | Train-test (pos/neg/mixed) | Inner folds (pos/neg/mixed) |
| --- | --- | --- | --- | --- | --- | --- |
| CNNProm *B. subtilis* | 1,373/1,373 | 100.00% | 0 | 1,518 | 366 (4/355/7) | 570 (10/559/1) |
| *B. amyloliquefaciens* | 2,114/2,115 | 99.95% | 1 | 136 | 37 (15/0/22) | 62 (27/0/35) |
| *C. pneumoniae* | 807/808 | 99.88% | 1 | 64 | 16 (7/2/7) | 31 (16/3/12) |
| *C. glutamicum* | 1,126/1,132 | 99.47% | 6 | 63 | 18 (4/0/14) | 26 (2/7/17) |
| *H. pylori* | 1,378/1,413 | 97.52% | 35 | 159 | 40 (24/1/15) | 65 (37/0/28) |
| *K. pneumoniae* | 2,650/2,655 | 99.81% | 5 | 183 | 46 (23/1/22) | 79 (35/1/43) |
| *M. tuberculosis* | 3,502/3,529 | 99.23% | 27 | 312 | 85 (38/3/44) | 142 (58/6/78) |
| *P. aeruginosa* | 4,086/4,101 | 99.63% | 15 | 275 | 85 (40/2/43) | 121 (61/1/59) |
| *S. coelicolor* | 5,006/5,018 | 99.76% | 12 | 408 | 120 (46/24/50) | 186 (63/48/75) |
| *Synechocystis* | 3,238/3,265 | 99.17% | 27 | 310 | 83 (37/6/40) | 132 (70/1/61) |
| **Total** | 25,280/25,409 | 99.49% | 129 | 3,428 | 896 (238/394/264) | 1,414 (379/626/409) |

- **Reading.** Every audited dataset breaks the rule of 0 cross-partition edges once
  the overlap edge applies, so all ten need regrouping before a definitive run. The
  pattern differs from *E. coli*: outside *B. subtilis* the crossing pairs are mostly
  positive or mixed, so positive windows themselves overlap.
- **Limits.** Every audited record has at least one exact locus, so the 129 records
  not placed are all multi-locus and keep sequence edges only. Windows that span a
  contig origin are not searched, and shared length was not measured. The seven
  datasets not audited are unknown, not clean.
- **Open.** The owner decides on regrouping these ten datasets in a successor build,
  on how to settle F-104, and on identifying the eukaryotic assemblies.

## R-084 · 2026-11-06 · Pilot execution paths and classical inner folds

- **Authorization.** The owner approved implementing P3 and P5 to P9 and running only
  the pilot inner folds, pilot items first. Contract v3 (`bdb1c791…`) is unchanged; its
  gates open through releases bound to exact contract hashes.
- **P3.** `configs/negative_control_evaluation_v2.yaml` names the pilot and records the
  P4 waiver for this pilot only.
- **P5, P6.** `src/capsprom/pilot_classical.py` and
  `configs/cnnprom_ecoli_pilot_classical_v1.yaml` fit logistic regression, XGBoost, and
  the GC-only reference on inherited folds, with an atomic resumable plan. The GC-only
  fit uses a near-zero penalty and balanced class weights. The contract named neither;
  without balancing, the native imbalance could force one class.
- **P7.** MLflow runs now carry device, driver, CUDA runtime, Python, library versions,
  and git commit (`log_run_environment`). The driver reads `nvidia-smi` on the host, so
  a CPU-only run may still show a driver.
- **P8.** `src/capsprom/pilot_inference.py` and
  `configs/cnnprom_ecoli_pilot_evaluation_v1.yaml` score each frozen fit on each panel
  apart, and report recall, specificity, MCC at prevalence 0.5, the group-bootstrap
  difference against GC-only, the H1 to H3 gaps, and the P12 stratum. Only fixtures
  exercised this path. Its gate is closed.
- **P9.** Conditions were materialized under
  `configs/cnnprom_ecoli_pilot_materialization_release_v1.yaml`, with the counts of the
  contract: native train 671 + 2,400 and test 168 + 600; genomic train 668 + 668 and
  test 168 + 168. Train hashes are `565c8b89…` and `5ade330f…`. Every training group sits
  in one fold and none in test. `configs/cnnprom_ecoli_pilot_capsprom_native_v1.yaml`
  and its genomic twin are the runner contracts. Their inner-fold releases are drafted
  with the gate closed, because the host is undecided (see Open).
- **Run.** The released classical inner folds finished locally: 24 jobs, 120 fits, 0
  failures, `external_test_accessed` false. See F-146. No output chose a contract,
  control, or model.
- **Open.** The contract requires CUDA and the local environment has CPU-only PyTorch.
  Running on bioserver03 raises the question of whether panels selected with the
  RegulonDB exclusion set may leave this machine, since control selection may count as
  a derivative work (`docs/regulondb_license_compliance.md`). CapsProm folds, every
  final fit, and test evaluation have not run. The note in contract v3 that P12 to P14
  stay proposals is stale; `owner_decisions` governs.

## R-085 · 2026-11-06 · CapsProm pilot inner folds launched on bioserver03

- **Authorization.** After hearing that the panels may count as a derivative work under
  RegulonDB clause 3.2, the owner chose bioserver03 for the 100 CapsProm inner folds.
  The written question to CCG-UNAM stays on hold, so the license question is open, not
  answered; this was the owner's decision, not a finding that the transfer is allowed.
- **Transfer limit.** The training CSV and fold manifest of each condition, the two
  runner contracts, the two releases, the `capsprom` package, and the tranche script.
  Their columns are record id, sequence, label, group, and negative family. No RegulonDB
  file, ledger, or test file left this machine, and none went to bioserver04.
- **Isolation.** The shared remote checkout has local edits on another commit, so the
  run uses its own directory, `/home/lauro/workspace/capsprom_pilot_v3`, with
  `PYTHONPATH` on its `src`. Checksums were verified on arrival. That directory is not a
  git checkout and the code was uncommitted, so `capsprom.git_commit` reads
  `unavailable`; the snapshot manifest `4f019210…` identifies the code instead.
- **Launch.** Train and fold hashes matched on the host, and both plans hold 60 jobs with
  `external_test_accessed` false. The queue started at 2026-11-06T21:40:45Z, native
  first, then genomic, on one worker of the RTX 3060. The job is
  `capsprom-ecoli-pilot-v3-inner-folds` in `manifests/remote_jobs.json`. Final fits and
  test evaluation stay closed.
- **Hosts.** Inner folds use PyTorch 2.11.0+cu128 on bioserver03; the classical folds
  ran locally. MLflow records the versions of each run.

## R-086 · 2026-11-06 · CapsProm pilot inner folds verified

- **Completion.** Both tranches exited 0 at 2026-11-06T22:14:10Z. All 100 inner folds
  completed on the first attempt, the SQLite store passed `integrity_check`, the snapshot
  was unchanged, no test file existed on the host, and `external_test_accessed` stayed
  false. The two parent MLflow runs stay open by design until final fits.
- **Retrieval.** Every output but the checkpoints came back to the ignored
  `outputs/cnnprom_ecoli_pilot_v3/remote_bioserver03/`, verified against a 414-file hash
  manifest. Panels and checkpoints remain on the host pending the owner's decision.
- **Summary.** See F-147. It was computed read-only from fold histories. No model,
  control, or hyperparameter changed, and readiness was not refreshed.

## R-087 · 2026-11-06 · Pilot checkpoints retrieved from bioserver03

- **Retrieval.** The 100 `best.pt` files (996 MiB) and the 200 `mlruns` artifacts came
  back to `outputs/cnnprom_ecoli_pilot_v3/remote_bioserver03/`, verified by hash. The
  code and training snapshot is kept as `capsprom_snapshot_v1.tgz` beside it. All are
  ignored. The `best.latest.pt` resume files were not retrieved, as all jobs ended.
- **Remote copy.** The owner removed the pilot folder from bioserver03. A read-only
  check confirmed it is gone, no file named for the pilot panels remains under the home
  directory, and the shared checkout is intact.

## R-088 · 2026-11-06 · CNNProm baseline implemented for the pilot, execution blocked

- **Authorization.** The owner asked for the architecture of Umarov and Solovyev (2017)
  as a pilot baseline, and approved the choices D1 to D10 of
  `specs/cnnprom_baseline_pilot.md`, with learning rate 0.001 for D5. It is the likely
  original value, while 0.0001 was fixed for capsule saturation. No hypothesis decision
  was taken, so the model stays descriptive and outside H1 to H3.
- **Sources.** Article XML `ce252872…` and PDF `d50d24ab…`, preprint arXiv 1610.00121
  `0ffb5320…`, and Keras tag 1.1.0, whose version is inferred from the article's date.
  Table 2 gives `100,7,0 / 150,21,12` for *E. coli* in all three texts. No code was
  found: the authors' repository has only data, and the Softberry page was not verified.
- **Implementation.** `src/capsprom/models/cnnprom.py`, with 395,236 parameters.
  `sequence_cnn.py` could not represent it. Uncommitted code; the working tree is on
  branch `codex/estruturar-projeto-de-doutorado`.
- **Contracts.** `configs/cnnprom_ecoli_pilot_cnnprom_native_v1.yaml` (`b1e4ca27…`) and
  `configs/cnnprom_ecoli_pilot_cnnprom_genomic_v1.yaml` (`24cd6144…`) keep every job gate
  closed. Their inner releases are unauthorized drafts with the host pending. Data, folds,
  and contract v3 (`bdb1c791…`) are unchanged, and no state or MLflow run exists for them.
- **Runner.** Three additions keep CapsProm behaviour. The state payload omits the new
  field for other models, and a test pins it at `85f19170…`, measured before the edit.
  The experiment name is new, because job keys name no model and a shared experiment
  would reuse CapsProm runs. A closed fold contract now accepts `--release`, which must
  open that fold and no other gate; the tranche script always passes it, and it is read
  only when the contract's gate is closed.
- **Inference.** `pilot_inference.py` accepts an optional `inputs.cnnprom` block, tested
  on fixtures. Evaluation contract v1 is unchanged and does not score the model.
- **Run.** No fold, final fit, or test evaluation ran, and no remote host was contacted.
  No test file was opened.
- **Limitation.** The authors chose Table 2 on data that contain the pilot's positives and
  native negatives, test records included, so the native panel may favor this
  architecture (`specs/cnnprom_baseline_pilot.md`).
- **Open.** The owner decides on the inner folds and their host, and on any evaluation
  contract or successor of v3 that would bring the model into scoring or H1 to H3.

## R-089 · 2026-11-06 · CNNProm enters the pilot hypotheses as H1, H2, and H4

- **Decision (project owner).** In a fork of this work the owner read the options and
  answered, in Portuguese, to proceed with the suggestions: CNNProm enters H1 and H2, H3
  keeps its wording, and a new H4 states that CapsProm has a smaller specificity gap than
  CNNProm under the same training condition. This supersedes the descriptive status of
  R-088. No test result existed or was read.
- **Limit.** H4 does not attribute a difference to capsules. The models differ in stem,
  parameters, loss, batch size, and learning rate; the matched CNN owns that question.
- **Contracts.** `configs/cnnprom_ecoli_pilot_training_v4.yaml` (`71a018da…`) and
  `configs/cnnprom_ecoli_pilot_evaluation_v2.yaml` (`7edccc82…`) are new, with
  every gate closed. Contract v3 (`bdb1c791…`) and evaluation v1 (`bc0fd14b…`)
  are unchanged, and the CapsProm and classical contracts keep pinning v3. The two CNNProm
  runner contracts have no state, so they now pin v4: native
  `ba454f1e…`, genomic
  `13be07b7…`. These replace the
  hashes in R-088, and their draft releases were repinned.
- **Code.** `_gaps` reports CNNProm against CapsProm as H4 and keeps it out of H3.
  Evaluation v2 has its own MLflow experiment, because panel job keys name no contract.
- **Run.** No fold, final fit, or test evaluation ran, and no remote host was contacted.
- **Open.** The owner decides on the 100 CNNProm inner folds and their host.

## R-090 · 2026-11-06 · Multi-locus residual and overlap depth

- **Why.** The owner asked that multi-locus records be evaluated at every locus, and
  asked for evidence on a minimum overlap. R-083 and F-145 described the residual as
  small without measuring it and did not cite F-143 or P15. This entry adds the
  measurement. Neither earlier record is rewritten.
- **Method.** `configs/genomic_overlap_audit_v2.yaml` (SHA-256 `e9f8fc20…`) and
  `scripts/audit_genomic_overlap_depth.py` enumerate every exact locus, pair records
  at any locus, and keep the closest placement. Scope is coordinates only, with no
  model output read. No dataset, build, partition, contract, or gate changed.
- **Controls.** Pairs between single-locus records reproduce F-142 (1,192 and 1,712)
  and give 0 on build v2. The multi-locus count on build v2 is 9 across train and test,
  equal to F-143, but 20 across inner folds, against 19 in F-143. That difference of
  one pair is unexplained, and the script checks only the single-locus counts.
- **Result.** F-148. Report in `outputs/reports/genomic_overlap_audit_v2/` (ignored):
  crossing table `f09dca67…`, components `432d5218…`.

Pairs crossing train and test in the 10 audited datasets, all loci:

| Shared nt | Shift nt | Pairs |
| --- | --- | --- |
| 1-10 | 71-80 | 209 |
| 11-20 | 61-70 | 205 |
| 21-40 | 41-60 | 223 |
| 41-64 | 17-40 | 273 |
| 65+ | 0-16 | 0 |
| No shared base, gap up to 81 | 81 or more | 1,690 |

- **Open.** The owner decides on a minimum overlap, on an every-locus rule, and on
  whether either enters a `homology_grouping` successor. Thresholds are chosen without
  any test outcome, and the pilot model outputs of R-085 and later were not read here.

## R-091 · 2026-11-06 · CNNProm pilot inner folds launched on bioserver03

- **Authorization.** The owner chose bioserver03 for the 100 CNNProm inner folds. Told
  that the pilot folder had been removed (R-087), that the panels would have to be
  resent, and that local CPU was an alternative of at most about 3 h, the owner chose to
  resend them. The written question to CCG-UNAM stays unanswered, so the license
  question from R-085 is still open; this is the owner's decision, not a finding that the
  transfer is allowed.
- **Transfer limit.** The training CSV and fold manifest of each condition, the two
  CNNProm contracts, the two releases, the `capsprom` package, and the tranche script.
  A check on the host found no test or ledger file. No RegulonDB file left this machine,
  and nothing went to bioserver04.
- **Isolation.** The run uses its own directory,
  `/home/lauro/workspace/capsprom_pilot_cnnprom_v1`. Checksums matched on arrival. That
  directory is not a git checkout and the code is uncommitted, so `capsprom.git_commit`
  reads `unavailable`; the snapshot manifest `8d57e01b…` identifies the code.
- **Launch.** Plans hold 60 jobs each, 50 pending inner folds, with
  `external_test_accessed` false, contracts `ba454f1e…` and `13be07b7…`, and training
  files `565c8b89…` and `5ade330f…`. The queue started at 2026-11-06T22:57:48Z as process
  954046, native first, then genomic, on one worker of the RTX 3060. Bounded releases
  open each fold through `--release`, and contract gates stay false. The job is
  `cnnprom-ecoli-pilot-v3-inner-folds` in `manifests/remote_jobs.json`.
- **Open.** Fetching and verifying the folds, and removing the host copy afterwards if the
  owner wishes. Final fits and test evaluation stay closed.

## R-092 · 2026-11-06 · Minimum genomic overlap kept at 1 nt

- **Decision (project owner).** A genomic-overlap edge stays at one or more shared
  bases, as in `configs/homology_grouping_v1.yaml`. The evidence is F-148: no group
  exceeds 1.4% of a dataset at this threshold. No test outcome informed the decision.
- **State.** The threshold needs no contract change. The every-locus rule (P15), the
  regrouping of the 10 datasets of F-145, and the seven datasets not audited stay open.

## R-093 · 2026-11-06 · Every-locus overlap rule approved

- **Decision (project owner).** Replace `sequence_edges_only`: a multi-locus record gets
  a genomic-overlap edge when any of its exact loci shares at least one base with a
  locus of another record. This settles P15 for definitive runs. Evidence is F-148, and
  no test outcome informed the decision.
- **Contract.** `configs/homology_grouping_v2.yaml` changes only this rule. Version 1
  stays unchanged, and every existing build and the pilot keep pinning it.
- **State.** Not implemented in a builder, and no build or partition changed. It binds
  only through a successor build and a successor of `evaluation_protocol_v4`.

## R-094 · 2026-11-06 · CNNProm pilot inner folds verified and retrieved

- **Completion.** Both tranches exited 0. All 100 inner folds completed on the first
  attempt, the SQLite store passed `integrity_check`, the snapshot was unchanged, no test
  or ledger file existed on the host, and `external_test_accessed` stayed false. MLflow
  has 100 finished children. The two parent runs stay open by design until final fits.
- **Retrieval.** All outputs and `mlruns`, with the 100 `best.pt` files, came back to the
  ignored `outputs/cnnprom_ecoli_pilot_v3/remote_bioserver03_cnnprom/`. The `best.latest.pt`
  resume files were left out, as in R-087. All 411 data files match the manifest
  `fetch.sha256` (`c317cd38…`). That manifest listed itself while being written, so its own
  line cannot match and was excluded from the check.
- **Summary.** See F-149. It was computed read-only from fold histories with the method of
  F-147, and the same script reproduces F-147 exactly for CapsProm. No model, control, or
  hyperparameter changed, and readiness was not refreshed.
- **Remote copy.** The pilot folder and panels remain on bioserver03 pending the owner's
  decision (R-091).
- **Open.** Removal of the host copy, and the final fits, which stay closed.

## R-095 · 2026-11-06 · CNNProm pilot copy kept on bioserver03 for now

- **Decision (project owner).** Keep `/home/lauro/workspace/capsprom_pilot_cnnprom_v1`,
  with its two training panels, on bioserver03 for now, against the recommendation to
  remove it. No date was set. The license question of R-091 stays open.

## R-096 · 2026-11-06 · Pilot neural epoch ceiling raised to 100

- **Decision (project owner).** Raise the ceiling from 50 to 100 for CapsProm and CNNProm
  in the pilot, with patience 15 unchanged. The canonical v4 campaign keeps 50, so the
  decision of 2026-10-27 stands there.
- **Evidence.** Inner-fold diagnostics on training rows only (F-147, F-149): CapsProm
  reached the limit in 31 and 35 of 50 folds, though its best epoch was exactly 50 in only
  2 folds per condition, and CNNProm reached it in 1 of 100. The change therefore follows
  training results, which the protocol allows, and precedes any test result. No test
  file was opened.
- **Contracts.** New, with hashes pinned, leaving every earlier contract unchanged:
  training v5 (`936e78b1…`), evaluation v3 (`7491d816…`), CapsProm
  v2 native `12315639…` and genomic
  `59da95ee…`, and CNNProm v2 native
  `9aed174a…` and genomic `c42380ad…`.
  The only scientific difference is `maximum_epochs`. State, tracking, and experiment
  names move to `outputs/cnnprom_ecoli_pilot_v5/`. The classical fits are unaffected.
- **Gates.** CapsProm v2 now also keeps `canonical_jobs_enabled` false, and all four
  inner-fold releases are unauthorized drafts with the host pending.
- **Reuse.** Nothing is reused. Earlier folds stay as records, and the 200 folds need a new
  run under new contract hashes.
- **Run.** No fold ran and no remote host was contacted.
- **Open.** Authorization of the 200 folds and their host.

## R-097 · 2026-11-06 · Pilot convergence and computing resources

- **Scope.** Requested by the owner. `scripts/analyze_pilot_convergence.py` reads the
  inner-fold histories and MLflow times of the 200 runs of R-086 and R-094. No test file
  was opened, and no model, contract, or gate changed. The report is `outputs/reports/pilot_convergence_v1/convergence_report.json` (SHA-256 `6d1752a3…`), with
  `fold_metrics.csv` (`6f1a8f64…`) and `learning_curves.png` beside it (ignored).
- **Method.** Seeds are stability replicates, so results are paired seed medians with no
  significance test. Time is measured in epochs, optimizer updates, and learning rate
  times updates, because batch size and learning rate differ. The hypotheses were
  written after the summaries, so they are exploratory.
- **Result.** F-150 and F-151.
- **Rejected.** A single exponential fits CapsProm badly, with an asymptote below observed
  values. Refit from epoch 10, it projects genomic MCC near 0.60 at 100 epochs, which the
  flat window means contradict. It follows the running maximum, so no projection is used.
- **Correction to the R-096 evidence.** R-096 cited ceiling contact. Window means show
  that contact mostly reflects patience on a noisy plateau, so that evidence for 100 epochs
  was weaker than stated. The decision stands until the owner changes it.
- **Not measured.** Peak GPU memory, power, and utilization were not recorded, and
  measuring them needs a separately authorized host run.

## R-098 · 2026-11-06 · Pilot epoch ceiling stays at 50

- **Decision (project owner).** Keep the ceiling at 50 and reverse R-096, on the evidence
  of F-150. No test result informed it. Inner-fold results on training rows did, and they
  showed that ceiling contact mostly reflects patience on a noisy plateau.
- **Active chain.** Training contract v4, evaluation v2, CapsProm and CNNProm execution
  contracts v1, and the 200 completed folds of R-086 and R-094.
- **Not adopted.** Training contract v5, evaluation v3, the v2 execution contracts, and their
  draft releases stay in `configs/` as unused records. They have no state and no run, and
  their gates stay closed.
- **Open.** The owner decides on the final fits.

## R-099 · 2026-11-06 · Pilot final fits of CapsProm and CNNProm

- **Authorization.** After the ceiling stayed at 50 (R-098), the owner authorized the 40
  final fits. Four releases, `configs/cnnprom_ecoli_pilot_final_release_*_v1.yaml`, each open
  only `final_fits_enabled` for 10 seeds of one contract. The contracts stay unchanged.
  The evaluation gate stays closed.
- **Host state.** The CapsProm folder was recreated at
  `/home/lauro/workspace/capsprom_pilot_v3` from the exact snapshot of R-085 (`4f019210…`),
  which checked out unchanged, with its plans, MLflow store, and artifacts restored from
  the local copy, so its fits join the original parent runs. Fold checkpoints were not
  sent. The CNNProm folder of R-091 was reused. This put the training panels of R-085 back
  in the CapsProm folder. No test or ledger file was on the host, and no RegulonDB file
  left this machine. The license question stays open.
- **Run.** Readiness marked all 40 units, with lower-median epochs of 28 to 49 and 13 to 46
  for CapsProm and 5 to 13 and 4 to 9 for CNNProm. The queue started at
  2026-11-07T00:25:46Z and ended by 00:33:41Z on one worker of the RTX 3060. All 40 exited
  0 on the first attempt.
- **Verification.** Every persisted checkpoint matches its plan hash, both SQLite stores
  passed `integrity_check`, each store has 20 new finished runs, training rows are 3,071
  and 1,336, and `external_test_accessed` stayed false.
- **Retrieval.** Outputs, final checkpoints, and `mlruns`, without fold folders or resume
  files, came back to the ignored `outputs/cnnprom_ecoli_pilot_v3/final_fits_bioserver03/`.
  All files match `capsprom.sha256` (`4789d221…`) and `cnnprom.sha256` (`60e2d109…`).
- **Results.** Final fits have no validation data, and no test panel was scored, so this
  entry reports no performance.
- **Open.** Test evaluation stays closed. Both pilot folders with their panels remain on
  bioserver03 pending the owner's decision.

## R-100 · 2026-11-08 · Cross-dataset neighbour exclusion (design)

- **Status.** Design draft requested by the owner. Nothing ran on real data: no search,
  build, partition, or training, and no test file was opened. No existing contract changed.
- **Question.** How can a global model be trained and selected on the pooled prokaryotic
  datasets without cross-dataset leakage? Today the dependency cluster both bars leakage
  and defines the inference unit. This design takes over only the first role.
- **Design.** `specs/cross_dataset_neighbor_exclusion.md` and
  `configs/cross_dataset_neighbor_exclusion_v1.yaml` (draft, every gate false, no state).
  For each of the 13 prokaryotic 81-nt datasets D of the active eligibility scope, E(D)
  collects the records of the other datasets linked to any record of D, train or test, by
  exact or reverse-complement identity, Hamming ≤ ⌊0.20 × L⌋ on either strand, or an
  MMseqs2 hit at identity and coverage ≥ 0.80 (`--cov-mode 0`, both strands), with the
  parameters and binary of homology grouping v1, of any label. E(D) leaves training and
  global selection when D is evaluated; test(D) is unchanged, and excluded records stay
  valid for other evaluations. A dataset that shares a source pool with D is excluded
  whole. Global inner folds group linked records across datasets.
- **Predeclared sensitivities.** Identity 0.60 (a1) and coverage 0.50 (a2); exclusion of
  the whole dependency cluster (b). The dependency cluster stays the primary inference
  unit (10 clusters in scope) and the dataset is a sensitivity (13); any change of the
  primary unit needs a residual dependence audit fixed before any test.
- **Bias.** Exclusion removes the training records most similar to D, so estimates are
  expected to be conservative, most for the enteric and *Bacillus* clusters. Reports state
  the exclusion size by source, label, and edge type.
- **Interface.** `src/capsprom/data/cross_dataset_exclusion.py` with fixture tests in
  `tests/test_cross_dataset_exclusion.py`: edge classification across datasets, the
  exclusion ledger, and the per-dataset training pool. Reuses the edge code of
  `homology_grouping.py`; not run on real data.
- **Open (owner).** Shared-source pairs (none declared), reading of rule (a), one pool per
  evaluated dataset versus a single union pool, global fold construction, content of the
  residual dependence audit, and the partition source (build v1 crossings, F-145).

## R-101 · 2026-11-08 · Prokaryotic eligibility and leakage fixes (diagnosis and design)

- **Scope.** The 13 prokaryotic 81-nt datasets (11 CDBProm, CNNProm *B. subtilis* and
  *E. coli*); the 5 eukaryotic datasets are out of this step. Design only: no mapping,
  audit, build, or training ran, no data file of a partition was opened, and no model
  output or test outcome was read. No contract with state changed.
- **Diagnosis (stage A).** Seven open items: overlap crossings in build v1 (F-145, F-148)
  and the multi-locus residual of build v2 (F-143); *Anabaena* and S. Typhimurium
  `conflicting` (F-104) and not audited; CDBProm TSS index 500 undocumented (F-018);
  length rule E8 without a ledger, although `keep_most_common_length` in the v3 FASTA
  builder already dropped the 51 negatives of 99 nt (F-034, F-036); no recorded E7 check;
  no condition labels or ledgers on any build; and an outdated E10 row in
  `docs/dataset_eligibility.md`, since R-055 applied homology grouping. Build v1 and v2
  partitions, and runs on them, stay exploratory.
- **Decisions (project owner, 2026-11-08).** (D1) The build may read the pooled v3
  records, including the former v3 test files, for sequence identity and coordinates
  only, as in R-055, R-077, and R-083. (D2) CNNProm *E. coli* is regrouped, not inherited
  from build v2, which would keep 9 train-test and 20 inner-fold crossing pairs. (D3)
  *Anabaena* and S. Typhimurium are resolved on their substitute assemblies as a metadata
  correction. (D4) E9 is verified for *C. pneumoniae* only, where an independent primary
  TSS table is already local (F-125); the other ten stay `qualified`, and no TSS table is
  acquired. (D5) Each dataset is rebuilt from its canonical collection with a per-record
  ledger and must be sequence-equivalent to the v3 records. (D6) An evaluation protocol
  v5 is drafted. (D7) Identities follow `<collection_id>.orig-common-v1`. (D8) For CDBProm,
  which has no record headers, exact sequence mapping to the declared or substitute
  assembly is the E7 evidence.
- **Contracts (all gates false, no state).**
  `configs/reference_coordinate_mapping_v4.yaml` (`2cda139f…`; two collections, evidence
  `verified`, conflict kept); `configs/prokaryotic_eligibility_audit_v1.yaml`
  (`e22a0e69…`; E7 and E9); `configs/grouped_domain_window_build_v3.yaml` (`8d45dbda…`;
  canonical rebuild, length exclusion, crop rules with their evidence, every-locus
  overlap edges under homology grouping v2, ledger, 0 cross-partition edges required);
  `configs/evaluation_protocol_v5.yaml` (`f0e7b343…`; prokaryotic scope, homology grouping
  v2, build v3, eligibility manifest v4); `configs/dataset_eligibility_manifest_v4.yaml`
  (`65826085…`; draft, every decision pending). No dependency-manifest successor: the
  equivalence check keeps the record set of builds v1 and v2, so clusters cannot change;
  a mismatch stops the build.
- **Code.** `src/capsprom/data/prokaryotic_rebuild.py` (`896f6ddf…`; v3 stage order,
  strict DNA on the cropped window, ledger entries, equivalence);
  `every_locus_overlap_edges` in `genomic_overlap_audit.py` (`c5c8089d…`);
  `scripts/build_grouped_domain_window_v3.py` (`be3fe7df…`; resumable per dataset,
  atomic state); `scripts/map_coordinates.py` (`12fb8921…`) now honours
  `execution_gates.mapping_enabled`. Fixture tests in `tests/test_prokaryotic_rebuild.py`.
  Both new entry points refuse to run with their gates closed. Uncommitted on `7998b48`.
- **Documentation.** `docs/dataset_eligibility.md` §1, §3.1 (E10), §3.3, §4, and §5 now
  state that homology grouping is applied in builds v1 and v2 and name the
  genomic-overlap residual.
- **Open.** Stage C, each run separately authorized: mapping v4, the E7/E9 audit script
  and run, build v3, and an independent audit of the build. Then stage D, the
  eligibility manifest v4. The 19 versus 20 inner-fold pairs of F-143 and F-148 are to be
  recounted by that audit.

## R-102 · 2026-11-08 · Coordinate mapping v4 for *Anabaena* and S. Typhimurium

- **Authorization.** The project owner authorized this run (stage C, first item of R-101).
  Before the run, the gate `mapping_enabled` was set to true and the status to
  `execution_enabled` in `configs/reference_coordinate_mapping_v4.yaml`, which had no
  state yet. Config SHA-256 at run time `b9c4140e…`.
- **Run.** `scripts/map_coordinates.py --config configs/reference_coordinate_mapping_v4.yaml`
  in WSL, 2026-11-08T17:54:26Z to 18:00:39Z, both shards completed. The code is commit
  `7998b48` plus the uncommitted changes of R-101 (`clean: false` in `runs[]`). Inputs are
  the canonical tables `7332fea1…` and `852672f1…` and the references `afff1e4d…` and
  `87c281d6…` of `ref-acq-v10`. Output in
  `data/coordinates/reference_coordinate_mapping_v4/` (ignored). The manifest snapshot
  `9875c396…` is in `manifests/provenance/reference_coordinate_mapping_v4/`; it holds
  hashes and counts, no sequences.
- **Verification.** A scratch comparison with mapping v3 found the same record counts,
  identical decompressed locus tables, and status changes only from `inconsistent`
  (`assembly_conflicting`) to `verified`. No record is unmapped, so the protocol's
  promotion condition holds. Finding F-152.
- **Scope.** No partition, build, or model output was read. The other eleven bacterial
  collections keep their mapping-v3 results.
- **Next.** The E7/E9 audit script and its run, after authorization.

## R-103 · 2026-11-08 · E7 and E9 audit of the prokaryotic datasets

- **Authorization.** The project owner authorized the audit (stage C, item 2 of R-101).
  Before the run, `configs/prokaryotic_eligibility_audit_v1.yaml` gained the mapping
  manifest pins, the v4 override, and the organism source (FASTA headers, since the
  ref-acq-v11 strain sequences have no assembly report). Its gate was then set to true.
  Config SHA-256 at run time `78dd90d0…`.
- **Code.** `src/capsprom/data/eligibility_audit.py` and
  `scripts/audit_prokaryotic_eligibility.py`, with fixture tests in
  `tests/test_eligibility_audit.py`. Uncommitted on `7998b48`.
- **Run.** 2026-11-08T18:07:17Z to 18:07:19Z in WSL. Inputs were hash-checked against the
  build-v3 config (`8d45dbda…`), mapping manifests v3 (`545fcc7e…`) and v4 (`9875c396…`),
  and the GraphPro v3 *C. pneumoniae* pair ledger (`17727d0f…`). Outputs are in
  `outputs/reports/prokaryotic_eligibility_audit_v1/` (ignored), with a committed copy in
  `manifests/provenance/prokaryotic_eligibility_audit_v1/` holding names, counts, and
  hashes, no sequences.
- **Result.** F-153 (E7: 12 of 13 pass; Synechocystis fails on a spelling variant the
  config did not declare) and F-154 (E9: *C. pneumoniae* 404 of 404 verified). No
  partition, build output, or model output was read.
- **Not changed.** The audit config has state now, so the missing spelling variant is not
  added to it. Whether to accept F-153's strain-level agreement for Synechocistis or to
  run a successor audit config with the variant is an owner decision.
- **Follow-up.** `organism.verified_organism` was filled in
  `configs/grouped_domain_window_build_v3.yaml` (no state yet) for the 12 datasets that
  passed E7, citing F-153. Synechocistis stays `pending_owner_decision_F-153`. The build
  config SHA-256 moved from `8d45dbda…` to `f531901b…`, so re-running audit v1 now stops at
  its pin. The audit's outputs remain the record of the pinned version.

## R-104 · 2026-11-08 · E7 audit v2 with the Synechocistis spelling

- **Decision (project owner).** Settle the Synechocistis result of F-153 with a successor
  audit config, not by accepting it on strain agreement.
- **Contract.** `configs/prokaryotic_eligibility_audit_v2.yaml` (`45e01cc0…`) supersedes
  version 1 (`78dd90d0…`, unchanged). It adds one spelling variant, pins build-v3 config
  `f531901b…`, and writes to its own output directory. The rule, inputs, and code are
  those of R-103.
- **Run.** 2026-11-08T18:18:34Z to 18:18:36Z in WSL; code `7998b48` plus uncommitted
  changes. 13 of 13 datasets pass E7. Diffed against version 1, only the Synechocistis
  row changed, and `e9.json` is identical (`d8e1d19b…`). Finding F-155. The committed
  copy is in `manifests/provenance/prokaryotic_eligibility_audit_v2/`.
- **Follow-up.** The Synechocistis `verified_organism` in
  `configs/grouped_domain_window_build_v3.yaml` (no state yet) is now "Synechocystis sp.
  PCC 6803" (F-153, F-155). Every dataset now has a verified organism. The build config
  SHA-256 moved from `f531901b…` to the value recorded when the build is authorized, so
  audit v2 is not re-runnable against the edited config; its outputs are the record.
- **Next.** Grouped build v3, after authorization.
- **Pre-build cleanup.** In the same config, the *Anabaena* and S. Typhimurium
  `assembly_evidence` changed from `verified_pending_mapping_v4` to `verified`, with
  F-152 added to their evidence. The CDBProm positive crop now cites F-154 and F-155 for
  E9. No `pending` marker remains. Build-v3 config SHA-256 is now `4104dadd…`; the gate
  stays false.

## R-105 · 2026-11-08 · Grouped build v3 of the 13 prokaryotic datasets

- **Authorization.** The project owner authorized the build (stage C, item 3 of R-101).
  Before the run, `status` was set to `execution_enabled` and `build_enabled` to true;
  `training_enabled` and `confirmatory_use_enabled` stay false. The config is
  `configs/grouped_domain_window_build_v3.yaml`, SHA-256
  `7b61ca03d8fefef57901b6b3a179aa4c27137d2e1eb6a38ca8932588e6669549`. It now has state
  and is immutable.
- **Run.** `scripts/build_grouped_domain_window_v3.py` in WSL with the pinned MMseqs2
  binary (`b7ef6e0e…`), 2026-11-08T18:24:08Z to 18:36:49Z (12 min 41 s), exit 0. The code
  is `7998b48` plus the uncommitted changes of R-101 and R-103. Outputs are in
  `data/processed/assembled_datasets/grouped_domain_window_v3/` (ignored): per dataset
  `records.csv`, `loci.csv`, `ledger.json`, and `build_manifest.json`, plus
  `build_state.json` (`266c5aeb…`). The log is `outputs/logs/grouped_domain_window_v3_build.log`.
- **Builder checks, all passed.**
  - Every dataset is sequence-equivalent to its pooled v3 records, so the record counts
    equal builds v1 and v2.
  - Every record has at least one exact locus (coordinate coverage 1.0 in all 13).
  - No group exceeds the 20% limit; the largest is 22 records, 1.38% of CNNProm
    *B. subtilis*.
  - 0 cross-partition edges of any source, for train-test and for inner folds.
- **Ledger totals.** Length exclusion removed 51 records, matching F-034. Cross-label
  collision removed 4, within-class duplicates 238, and strict DNA 3. These match the v3
  builders' silent removals, as the equivalence check shows.

| Dataset | Records | Groups | Largest | Multi-locus | Overlap edges | Mixed-label groups | Test neg/pos |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| *Anabaena* | 5,025 | 4,695 | 4 | 30 | 332 | 176 | 502/503 |
| *B. amyloliquefaciens* | 2,115 | 1,983 | 3 | 1 | 136 | 63 | 211/212 |
| *C. pneumoniae* | 808 | 742 | 3 | 1 | 64 | 23 | 81/81 |
| *C. glutamicum* | 1,132 | 1,070 | 4 | 6 | 63 | 39 | 114/112 |
| *H. pylori* | 1,413 | 1,240 | 4 | 35 | 172 | 50 | 142/141 |
| *K. pneumoniae* | 2,655 | 2,477 | 4 | 5 | 183 | 75 | 265/266 |
| *M. tuberculosis* | 3,529 | 3,213 | 5 | 27 | 316 | 155 | 353/353 |
| *P. aeruginosa* | 4,101 | 3,821 | 4 | 15 | 280 | 127 | 410/410 |
| S. Typhimurium | 1,955 | 1,844 | 3 | 1 | 112 | 62 | 195/196 |
| *S. coelicolor* | 5,018 | 4,605 | 4 | 12 | 410 | 147 | 521/483 |
| *Synechocystis* | 3,265 | 2,936 | 11 | 27 | 336 | 126 | 326/327 |
| CNNProm *B. subtilis* | 1,373 | 569 | 19 | 0 | 1,518 | 3 | 200/75 |
| CNNProm *E. coli* | 3,839 | 1,355 | 22 | 28 | 4,711 | 11 | 600/168 |

- **Reading.** Mixed-label groups are frequent in CDBProm. Its negatives are drawn
  downstream of their promoters, so a negative window can overlap its own promoter's
  window; such pairs now stay in one partition. No test-partition content beyond these
  counts was inspected.
- **Next.** An independent audit of the build, with its own code path, before any
  finding is registered.

## R-106 · 2026-11-08 · Independent audit of grouped build v3

- **Authorization.** The project owner authorized the audit (stage C, item 4 of R-101).
- **Contract and code.** `configs/grouped_build_v3_audit_v1.yaml` (`fdbaa83b…`; pins
  build config `7b61ca03…`, build state `266c5aeb…`, thresholds of homology grouping v2,
  and the build-v2 *E. coli* records `786452c2…`). The code is
  `src/capsprom/data/build_audit.py` and `scripts/audit_grouped_build_v3.py`, with
  fixture tests in `tests/test_build_audit.py`; uncommitted on `7998b48`. The audit shares
  no search, overlap, or distance code with the builder:
  - exact loci come from a sorted index of 2-bit 32-mers, checked against a
    regular-expression scan in the tests;
  - overlaps come from a bisect search;
  - Hamming distances come from a vectorized all-pairs comparison on both strands;
  - alignment pairs are re-read from the stored MMseqs2 hit table, hash-checked
    against the manifest.
- **Trial.** A first run used the regular-expression locator directly. It passed
  C. pneumoniae and the v2 recount but took 8.5 min for 808 records, so the locator was
  replaced. That trial output was moved out of the report directory, and the reported
  run is a single complete run with the index.
- **Run.** 2026-11-08T19:05:05Z to 19:06:05Z in WSL; 13 of 13 datasets pass. Results
  `8880a007…`, committed copy in `manifests/provenance/grouped_build_v3_audit_v1/`
  (counts only, no sequences or record IDs of the test partition). Findings F-156 and
  F-157. No model output was read.
- **Next.** Stage D: the draft of eligibility manifest v4, for owner approval.

## R-107 · 2026-11-08 · Eligibility manifest v4 (draft for owner approval)

- **Status.** Draft only (stage D of R-101). `configs/dataset_eligibility_manifest_v4.yaml`
  (`7ab7229e…`, generated from the build-v3 manifests and the dependency manifest) has
  status `draft_pending_owner_approval`, no approver, and both gates false. Nothing is
  approved, and no training is enabled.
- **Content.** For each of the 13 datasets: the `orig-common-v1` identity, the build
  manifest hash, records, test counts by label, homology groups, and dependency cluster.
  It also records the organism block (designation, verified organism and assembly,
  conflict), criteria E1 to E12 with their findings, comparability, and the limitations
  specific to the dataset. Proposed decision: eligible for all 13.
- **Remaining limitations.**
  - E9 is unverified for 10 CDBProm datasets, so comparability is qualified; H. pylori
    is the least certain.
  - *Anabaena* and S. Typhimurium are on substitute strains, and five CDBProm datasets
    are on earlier strain sequences.
  - Both CNNProm panels use CDS negatives.
  - Mixed-label groups in CDBProm.
  - Contig-origin windows are not searched.
  - iPro-MP overlap is counted only on the v3 test sets.
  - Earlier builds' results are not comparable.
  - The 10 dependency clusters in scope are exactly the minimum for cross-dataset
    inference.
- **No successor dependency manifest.** Records equal v3 (F-156), so the clusters of
  dependency manifest v4 are unchanged.
- **Documentation.** `docs/dataset_eligibility.md` §1, E7 to E10 in §3.1, and §5 now
  state the results of R-102 to R-106 and the draft status.
- **Open (owner).**
  - Approve, amend, or reject the draft per dataset.
  - Then, separately: open the gates of evaluation protocol v5 and authorize any
    training, which needs its own contract.

## R-108 · 2026-11-08 · Eligibility manifest v4 approved

- **Decision (project owner, 2026-11-08).** Approve `configs/dataset_eligibility_manifest_v4.yaml`
  as drafted in R-107. All 13 prokaryotic 81-nt datasets, in their grouped-build-v3
  identities (`<collection_id>.orig-common-v1`), are eligible with the declared
  limitations. No model performance or test outcome informed the decision.
- **Change.** Status `reviewed`, `approved_on` 2026-11-08, `approved_by` project_owner,
  and every dataset decision set from `proposed_eligible` to `eligible`; no criterion or
  limitation changed. SHA-256 `273d1002…`. The manifest is now a contract, and any change
  needs a version 5.
- **Still closed.** The manifest's `training_enabled` and `confirmatory_use_enabled`, and
  every gate of `configs/evaluation_protocol_v5.yaml`, stay false. Training needs that
  protocol's gates and its own versioned training contract, each authorized separately.
- **Unchanged.** The 5 eukaryotic datasets, the 8 GraphPro exclusions, and the
  development panel of manifest v3. The R-100 design can now name grouped build v3 as its
  partition source; that decision is still the owner's.

## R-109 · 2026-11-08 · Eukaryotic datasets: diagnosis, plan, and mapping v5 (design)

- **Diagnosis.** The 5 CNNProm eukaryotic datasets of 251 nt come from grouped build v1
  (R-055) with alignment and Hamming edges only; the largest group is 5.9% of Human
  non-TATA. Their gaps:
  - no condition ledger (E1–E5, E8);
  - no organism or assembly check (E7);
  - no coordinate audit (E10), although the Human negatives are overlapping fragments
    of 163 GenBank clones (F-086);
  - binding through a successor of evaluation protocol v5, which build v3 pins and so
    cannot be edited.
  E9 is met: the headers declare the native −200..+50 window. Positives carry EPD `FP`
  identifiers; negatives carry only GenBank entry descriptions. The 5 datasets form 2
  dependency clusters, below the 10 required for cross-dataset inference, so they can
  support only within-dataset inference (structural limitation).
- **Decisions (project owner, 2026-11-08).**
  - DE1: bring the 5 to the readiness of the prokaryotic datasets, accepting
    within-dataset inference only.
  - DE2: decide on any edge for records without an exact locus after a measurement.
  - DE3: no download of EPDnew releases.
  - DE4: owner authorized installing tools as needed. None was needed, because an
    in-house scanner fits the 7 GB host.
  - DE5: a successor evaluation protocol covering all 18 datasets, plus eligibility
    manifest v5.
  - DE6: this is finished before any test-set evaluation or training gate.
  Each run needs its own authorization.
- **Code.** `src/capsprom/data/genome_scan.py` decodes one twoBit contig at a time with
  NumPy. It keeps only the queries' 32-mer prefixes, streams the contig in chunks, and
  verifies every candidate over the full length. `scripts/map_genome_coordinates.py`
  writes the protocol's record and locus tables, scans collections that share an
  assembly together, and rewrites the manifest atomically per shard. Fixture tests in
  `tests/test_genome_scan.py` check agreement with `exact_mapping.find_exact`, N blocks,
  reverse copies, palindromes, and chunk boundaries. A synthetic benchmark ran at 11 s
  per 50 Mb with peak memory 0.8 GB. `make check`: 366 passed, 1 skipped. Uncommitted on
  `45669ce`.
- **Contract.** `configs/reference_coordinate_mapping_v5.yaml` (draft, gate false). It
  covers the 5 collections on hg38, mm10, and TAIR10 (GCF_000001735.4), all already
  acquired, with assembly evidence `inferred`. IUPAC-compatible matches are not
  searched.

## R-110 · 2026-11-08 · Coordinate mapping v5 of the eukaryotic collections

- **Authorization.** The project owner authorized the run. It was executed locally,
  because a GPU host would not shorten an exact k-mer scan enough to repay the transfer
  and the port. Before the run, the gate was set to true; config SHA-256 at run time
  `8273c767…`.
- **Run.** `scripts/map_genome_coordinates.py` in WSL, 2026-11-08T21:19:20Z to 21:40:47Z
  (21 min 26 s, peak 1.6 GB), all 5 shards built. Code `45669ce` plus the uncommitted
  R-109 changes. Output in `data/coordinates/reference_coordinate_mapping_v5/`
  (ignored). The manifest snapshot `dbaf0f92…` is in
  `manifests/provenance/reference_coordinate_mapping_v5/` and holds counts and hashes,
  no sequences.
- **Result.** F-158. Positives map at 99.5% to 100%; negatives fail to map exactly at
  2% (*Arabidopsis*), 20–25% (Mouse), and 38% (Human). Mouse has 136 records with more
  than 100 exact loci.
- **Open.**
  - Whether the unmapped negatives are divergent copies (old clone sequence errors,
    polymorphism) or foreign sequence. This bears on E7 and E6.
  - Whether the high-copy mouse records would chain homology groups under the
    every-locus rule. No label, record, or partition changed.

## R-111 · 2026-11-08 · Bowtie 2 installation and seed diagnosis of unmapped records

- **Bowtie 2 (owner instruction: install on all servers).** The official release
  `bowtie2-2.5.4-linux-x86_64.zip` (SHA-256 `32de7d93…`, from the BenLangmead/bowtie2
  GitHub release v2.5.4) was downloaded on each host and checked against that hash. It
  was unpacked to `~/tools/bowtie2-2.5.4-linux-x86_64/` on the local WSL, on bioserver03,
  and on bioserver04. Nothing else changed on the servers, and no job was launched.
  Bowtie 2 is reserved for protocol stage B3.
- **Diagnosis.**
  - Code: `src/capsprom/data/seed_diagnosis.py` and `scripts/diagnose_unmapped_seeds.py`,
    with fixture tests in `tests/test_seed_diagnosis.py`. `ExactScanner` gained an
    optional per-query hit cap; the default is unchanged.
  - Config: `configs/unmapped_seed_diagnosis_v1.yaml` (`b8c7db4f…`; pins mapping v5
    `8273c767…` and manifest `dbaf0f92…`; diagnostic only).
  - Run: local, 2026-11-08T22:02:36Z to about 22:25:20Z (22 min 45 s), exit 0. The
    summary copy is in `manifests/provenance/unmapped_seed_diagnosis_v1/` (counts only).
- **Result.** F-159. The exact-mapping gap of F-158 is divergence from the reference,
  not foreign sequence: 98% of the records place colinearly, and 1% have no seed hit.
  This supports E7 for the eukaryotic negatives, pending the formal B3 classification.
- **Open (owner).** Whether to run B3 on all records or only on the 179 records with no
  seed hit and the single-seed records. Whether divergent loci should give
  genomic-overlap edges (DE2, a homology grouping v3).

## R-112 · 2026-11-09 · Stage B3 alignment of the unmapped eukaryotic records (design)

- **Owner decision.** Run protocol stage B3 before measuring the eukaryotic overlaps
  (step 3). The protocol applies B3 to every record that B2 leaves without a hit, so
  the scope is all 17,727 strict-DNA unmapped records of mapping v5, not only the
  no-seed subset of F-159. Any subset would still need a whole-genome index.
- **Config.** `configs/reference_alignment_b3_v1.yaml` (gate false; it pins mapping
  v5 `8273c767…` and manifest `dbaf0f92…`, the Bowtie 2 2.5.4 release archive
  `32de7d93…`, and the `bowtie2-align-s` and `bowtie2-build-s` binary hashes).
  - Each index is built from the same twoBit file that B2 searched: upper case, N
    kept, all contigs.
  - Alignment uses `--end-to-end -k 100 --reorder --seed 0`, with no `--local` run.
  - Acceptance follows the protocol's version-1 rule: `divergent` when
    `1 <= NM <= 5` for 251 nt. A diagnostic `above_threshold` class is never
    accepted.
  - Assembly evidence stays `inferred`. Results do not replace mapping v5.
- **Code.**
  - Classification: `src/capsprom/data/alignment_fallback.py`, with tests in
    `tests/test_alignment_fallback.py`.
  - Runner: `scripts/align_unmapped_records.py`. It is resumable, with three phases
    per reference (index, alignment, classification) and an atomic manifest after
    each phase.
  - Smoke test with the real binary on a synthetic 200 kb genome: substitutions on
    both strands, a 1-nt deletion, the above-threshold case, and a random read were
    all classed as expected.
- **Cost.** Index builds for hg38 and mm10 take hours each on the 7 GB, 12-core host.
  This is not measured yet; peak memory is recorded per build. *Arabidopsis* takes
  minutes. Disk use is about 7 GB per mammalian genome (FASTA plus index) in the
  ignored `data/indexes/`.

## R-113 · 2026-11-09 · Stage B3 run on bioserver03 (launched)

- **Authorization.** The owner chose bioserver03 instead of the local 7 GB host for the
  B3 index builds. The host was idle (20 cores, 62 GB RAM, GPU unused). The stale
  shared checkout there was not touched. Before the run the gate was set to true;
  config SHA-256 at run time is `7fb099aa…`.
- **Inputs.** A minimal snapshot in `~/workspace/capsprom_b3_v1`:
  - `src/capsprom`, the runner, both configs, the mapping-v5 manifest and records;
  - the five eukaryotic CNNProm canonical files;
  - the hg38, mm10, and TAIR10 twoBit files.

  All 95 files were verified by SHA-256 on the host, and the Bowtie 2 binary hashes
  match the config.
- **Deviation.** A wide file pattern also sent three canonical files that the job does
  not need: CNNProm *B. subtilis*, *E. coli* σ70, and Mouse TATA DBTSS. They were
  deleted from the host before launch. They are CNNProm source data, not the RegulonDB
  acquisition (`docs/regulondb_license_compliance.md`). No RegulonDB-acquired file
  left this machine.
- **Launch.** `nohup setsid` wrapper `run_b3.sh`, PID 973284, started at about
  2026-11-09T12:17Z. The log is `remote_jobs/b3.log` and the exit code goes to
  `remote_jobs/b3.exit`. Registered as `reference-alignment-b3-v1` in
  `manifests/remote_jobs.json`.
- **Completion (checked 2026-11-09T14:05Z).**
  - The job finished at 13:00:29Z with exit 0: 43 min 30 s wall clock, peak 5.9 GB.
  - Index builds took 22.7 min (hg38), 19.6 min (mm10), and 40 s (TAIR10). Each
    alignment took under 15 s.
  - Records, loci, SAM, and read files were fetched to
    `data/coordinates/reference_alignment_b3_v1/` (ignored). All 12 hashes match the
    manifest, and the `alignment_fallback.py` hash run on the host (`34d69f2c…`) equals
    the local file.
  - The manifest snapshot is in `manifests/provenance/reference_alignment_b3_v1/` and
    holds no sequences. The job is marked completed in `manifests/remote_jobs.json`.
  - The host copy (snapshot, about 14 GB of indexes, outputs) is kept pending the
    owner's decision.
- **Result.** F-160. 80% of the unmapped records are accepted as divergent copies.
  786 records (4.4%) have no end-to-end alignment.
- **Open (owner).**
  - Whether a successor mapping should merge B2 and B3.
  - What to do with the 3,496 still-unmapped records for E7. One option is to exclude
    them; another is to accept the seed evidence of F-159 as a declared deviation.
  - DE2: whether divergent loci give genomic-overlap edges.
  - Whether to keep or remove the host copy.

## R-114 · 2026-11-09 · Old assemblies hg19 and mm9: acquisition and divergence diagnosis

- **Owner request.** Test the hypothesis that the CNNProm human and mouse records
  without an exact hg38 or mm10 locus (F-158, F-160) come from assembly changes since
  hg19 and mm9, the assemblies EPDnew used for CNNProm (2017). The work runs on
  bioserver03, on the owner's instruction.
- **Acquisition v13.** `configs/reference_acquisition_v13.yaml` (`423e7654…`) covers UCSC
  hg19.2bit (816 MB), mm9.2bit (713 MB), both chrom.sizes files, and the liftOver
  chains hg19ToHg38 and mm9ToMm10.
  - It was downloaded on bioserver03 into `~/workspace/capsprom_assembly_v1` on
    2026-11-09 at about 14:30Z. The manifest copy is in
    `manifests/provenance/reference_acquisition_v13/` (`67ce86df…`).
  - The hg19 files match UCSC's published MD5. UCSC publishes no MD5 for the three
    mm9 files, so they are recorded by observed hash only.
  - Internal check: the contig sizes in each twoBit equal its chrom.sizes (hg19: 93
    contigs; mm9: 35).
  - No EPDnew file was downloaded (DE3).
- **Diagnosis design.** `configs/assembly_divergence_diagnosis_v1.yaml` (`25358a59…`). It
  pins mapping v5, B3 v1 and its manifest, and the old references and chains.
  - Every strict-DNA record of the three mammalian collections is searched exactly on
    both strands of the old assembly.
  - Records that are unmapped in v5 and exact at a single old locus are lifted with
    the chain and compared with their B3 alignments. The lift uses the in-house
    `src/capsprom/data/chain_lift.py`: the best chain by mapped bases, base by base,
    with tests.
  - Control: records with one exact locus in both assemblies must lift onto their
    mapping-v5 locus.
  - Code: `src/capsprom/data/assembly_divergence.py`,
    `scripts/diagnose_assembly_divergence.py`, and `tests/test_chain_lift.py`.
  - Arabidopsis is out of scope, because TAIR10 did not change.
- **Launch.** A `nohup setsid` wrapper, PID 975308, started at 2026-11-09T14:33Z. The 97
  input files were verified by SHA-256 on the host. Registered as
  `assembly-divergence-diagnosis-v1`.
- **Completion.**
  - The job finished at 14:47:32Z with exit 0: 14 min 6 s wall clock, peak 1.7 GB.
  - Tables and summary were fetched to `outputs/reports/assembly_divergence_diagnosis_v1/`
    (ignored). Their hashes match the summary, and the three module hashes run on the
    host equal the local files.
  - The summary copy is in `manifests/provenance/assembly_divergence_diagnosis_v1/` and
    holds counts only.
  - The job is marked completed in `manifests/remote_jobs.json`. The host keeps the
    snapshot and the 1.5 GB of acquired files, pending the owner's decision.
- **Result.** F-161. The hypothesis holds for positives and fails for negatives.
  - Every positive, including the 115 without an exact current locus, is exact in hg19
    or mm9. Their current divergence is a reference change.
  - 97% of the human negatives without an exact locus, and all but one of the mouse
    ones, are not exact in the old assembly either.
  - The negative headers are GenBank entry descriptions from the 1990s, which points to
    divergence of the source clones from the reference (sequencing error,
    individual or strain polymorphism). This is untested.
- **Open (owner).**
  - Whether to test the GenBank-clone hypothesis by comparing a sample of the cited
    entries with the records.
  - Whether a successor mapping should record the old-assembly loci for positives.
  - The E7 and DE2 decisions of R-113 still stand.

## R-115 · 2026-11-09 · GenBank source test of the mammalian negatives

- **Owner request.** Test whether the negatives come from the GenBank clones their
  headers cite (F-161). The work ran on bioserver03, in
  `~/workspace/capsprom_assembly_v1`.
- **Resolution.** `scripts/resolve_genbank_sources.py` maps each human LOCUS name to an
  nuccore entry by metadata only (length, Homo sapiens, genomic molecule, published on
  or before the header date). NCBI does not index old LOCUS names.
  - 99 of 163 names had exactly one candidate, and the entry titles agree with the
    names (for example, HS14B7 is clone LL0XNC01-14B7). 18 names had no candidate and
    46 had several; these were left out rather than resolved by a heuristic.
  - Mouse headers list one or more accessions: 2,804 distinct.
  - Resolution copy: `manifests/provenance/genbank_source_test_v1/resolution.json`
    (`ba642f90…`).
- **Acquisition v14.** `configs/reference_acquisition_v14.yaml` (`61322ac7…`) fetched 30
  NCBI efetch batches of 100 accessions: the latest FASTA versions, 2,903 entries,
  64 MB. NCBI publishes no digest, so the files are recorded by observed hash; the
  manifest copy is `010422e4…`.
- **Test.** `configs/genbank_source_test_v1.yaml` (`4a751c03…`), run with
  `scripts/compare_genbank_sources.py`, `src/capsprom/data/genbank_sources.py`, and
  `tests/test_genbank_sources.py`.
  - One Bowtie 2 index covers all entries. 56,083 negatives were aligned end to end
    with `-k 50` and classed by their best alignment to a cited entry.
  - Job `genbank-source-test-v1` started at 15:01:56Z and finished at 15:04:03Z with
    exit 0. The table hash matches the summary, and the module hashes match the local
    files.
- **Result.** F-162. 98.1% of the tested negatives without an exact current locus are
  exact fragments of their cited GenBank entry. The located negatives behave the
  same, which is the control.
- **Interpretation.**
  - The mammalian negatives come from 1990s clone sequences, so they carry clone
    error and individual or strain variation relative to the reference.
  - The positives come from the reference assembly that EPDnew used.
  - This difference in provenance between the classes is a potential shortcut cue
    for E6. It bears on whether the negatives should keep their sequence, be replaced
    by their reference locus, or be excluded.
- **Open (owner).**
  - How to treat the provenance asymmetry for E6 and E7.
  - Whether to resolve the 64 ambiguous human names.
  - The E7 and DE2 decisions of R-113, and the host copies.

## R-116 · 2026-11-09 · Eukaryotic genomic (`recon`) condition: owner decisions

The owner chose to keep the released eukaryotic datasets (`orig`) and add a genomic
counterpart for all five CNNProm eukaryotic collections. Because its rows are
re-extracted from an assembly, the counterpart is `recon` under
`specs/dataset_condition_policy.md`. The difference between the two conditions on
matched records measures how much a model uses the provenance asymmetry of F-162:
positives come from the reference, negatives from 1990s GenBank clones.

- **DG1, assembly.** Both classes are re-extracted from hg38, mm10, and TAIR10
  (GCF_000001735.4), the assemblies of mapping v5 and B3 v1. The 115 positives that
  differ from hg38 or mm10 by 1 or 2 bases (F-161) are also taken from the current
  assembly, so every row has one provenance.
- **DG2, admitted records.** The rule is applied before any build and counted in the
  ledger per rule.
  - Admitted: records with exact loci (B2). Multi-locus exact records are admitted,
    since every copy has the same sequence.
  - Admitted: records with a single accepted B3 locus (divergent, at most 5 edits in
    251 nt). The sequence is the reference window at that locus, on that strand.
  - Excluded: B3 records with several accepted loci or a truncated search, records
    still unmapped after B3, and the 3 `not_evaluated` records (non-ACGT).
- **DG3 (DE2), grouping edges.** Accepted B3 loci create genomic-overlap edges in both
  conditions, with the same every-locus rule as exact loci. A divergent negative sits
  at the same genomic place as its B3 locus.
- **DG4, E7 in `orig`.** The 3,496 records still unmapped after B3 stay in `orig`.
  Their species evidence is the cited GenBank clone (F-162) and the colinear seeds
  (F-159), declared as a deviation from the mapping-based E7 evidence.
- **Next.** A versioned config for the eukaryotic grouped build v4 covering both
  conditions:
  - the `orig` ledger;
  - `recon` extraction from twoBit;
  - the loci table from B2 and accepted B3 loci;
  - homology grouping with every-locus edges;
  - the group-safe split.

  This config is followed by an independent audit and the eligibility manifest v5.
  No build has run.

## R-117 · 2026-11-09 · Eukaryotic grouped build v4 (`orig`) and reconstructed build v1 (`recon`), design

- **Grouping protocol.** `configs/homology_grouping_v3.yaml` (`0977d5d2…`) is homology
  grouping v2 plus one change (DG3). The genomic-overlap edge also uses every accepted
  B3 locus, alongside every exact B2 locus. Its scope is the five eukaryotic datasets;
  prokaryotic build v3 keeps version 2.
- **Orig build.** `configs/grouped_domain_window_build_v4.yaml` (gate false, `b4c321f0…`),
  run by `scripts/build_grouped_domain_window_v4.py`.
  - Each dataset is rebuilt from its canonical collection with the build-v1 filters
    and must be sequence-equivalent to the build-v1 records. This reads the build-v1
    test rows for sequence and label only, as build v3 did (R-101).
  - Loci: mapping-v5 exact loci and accepted B3 loci.
  - Edges: alignment, Hamming, and every-locus overlap. Then the group-safe split,
    with 0 crossing edges required.
  - A dataset whose largest group exceeds 20% is blocked; its report is written.
  - Identity: `<collection_id>.orig-common-v1`.
- **Recon build.** `configs/cnnprom_eukaryotic_reconstructed_build_v1.yaml` (gate false,
  `0797930d…`), run by `scripts/build_cnnprom_eukaryotic_reconstructed_v1.py` with
  `src/capsprom/data/eukaryotic_build.py`. It starts from the build-v4 records and
  applies DG2:
  - an exact locus gives `identical`;
  - a single accepted B3 locus with a 251-nt span gives `changed`, read from twoBit on
    the locus strand;
  - everything else is `excluded` by reason.

  Then it re-applies the E3 and E4 filters and regroups with its own edges. Each record
  keeps its build-v4 partition, and the build fails if any recon edge crosses one.
  Identity: `<collection_id>-reconstructed-v1`. The config pins the orig config hash,
  which must be re-pinned once the orig gate is opened.
- **Refinement of DG2.** A single B3 locus whose reference span is not 251 nt (an indel)
  is excluded rather than re-windowed, since no anchor fixes the window. This is to be
  confirmed by the owner.
- **Smoke test.** Arabidopsis TATA only, local, scratch output, not binding.
  - Orig: 4,375 records, with 4,306 exact-B2, 56 accepted-B3, and 13 locus-free; the
    largest group has 9 records and 0 edges cross.
  - Recon: 4,343 records, with 4,306 identical and 37 changed negatives. Excluded: 13
    unmapped, 7 B3 multi-locus, and 12 indel spans. 0 edges cross the inherited
    partitions.
  - The orig run took 79 s and the recon run 47 s.
- **Tests and checks.** `tests/test_eukaryotic_build.py` was added, and `make check`
  passed (398 tests).
- **Next (owner).**
  - Authorize both builds; the proposal is bioserver03 for the mammalian MMseqs2
    searches.
  - Confirm the indel refinement and the build-v1 equivalence read.

## R-118 · 2026-11-09 · iPro-MP datasets: diagnosis and design (stage A)

- **Scope.** The 23 iPro-MP collections (Su et al., 2025) of
  `source_canonicalization_v1` (config `eb5460a0…`, manifest `9fe13870…`). Read only:
  the canonicalization config and manifest, the eligibility manifest v4, the dependency
  manifest v4, and record identities and labels of the canonical tables. No mapping,
  search, build, or training ran, no sequence content statistic was computed, and no
  model output was read. No contract changed and none was created.
- **Inventory.** All 23 collections are canonical and pass validation: 321,858 records,
  81 nt, release counts equal Table 3. Per species, positives = CDS negatives =
  convergent negatives, so the class ratio is 1:2; the source split is 4:1 in every
  class. Accessions are those of Table 3 as transcribed in the canonicalization config.

| # | Organism (Table 3 accession) | Pos. train/test | Records | In CDBProm/CNNProm | Proposed cluster |
| ---: | --- | --- | ---: | --- | --- |
| 1 | *Acinetobacter baumannii* ATCC 17978 (CP000521.1) | 889/222 | 3,333 | no | new |
| 2 | *Bradyrhizobium japonicum* USDA 110 (NC_004463.1) | 11,823/2,956 | 44,337 | no | new (audit vs 17) |
| 3 | *Burkholderia cenocepacia* J2315 (AM747720–22) | 7,730/1,933 | 28,989 | no | new |
| 4–7 | *Campylobacter jejuni* RM1221, 81116, 81-176, NCTC 11168 (NC_003912.7, NC_009839.1, NC_008787.1, NC_002163.1) | 1,596/399; 1,432/358; 1,555/389; 1,396/349 | 22,422 | no (GraphPro candidate *C. jejuni*) | one new cluster for the four strains; joins `graphpro-v3-campylobacter` |
| 8 | *Corynebacterium diphtheriae* NCTC 13129 (NC_002935.2) | 1,214/304 | 4,554 | no (same genus as CDBProm) | new (audit vs `cdbprom-corynebacterium`) |
| 9 | *C. glutamicum* ATCC 13032 (BX927147.1) | 2,425/606 | 9,093 | CDBProm, same strain | `cdbprom-corynebacterium` |
| 10 | *Escherichia coli* K-12 MG1655 (NC_000913.3) | 4,984/1,246 | 18,690 | CNNProm, same strain | `enteric-cross-source` |
| 11 | *Haloferax volcanii* DS2 (NC_013967.1), archaeon | 3,515/879 | 13,182 | no | new |
| 12 | *Helicobacter pylori* 26695 (NC_000915.1) | 1,650/412 | 6,186 | CDBProm, same strain | `cdbprom-helicobacter` |
| 13 | *Nostoc* sp. PCC 7120 (NC_003272.1) | 10,048/2,512 | 37,680 | CDBProm *Anabaena*, same strain (F-152) | `cdbprom-anabaena` |
| 14 | *Paenibacillus riograndensis* SBR5 (NZ_LN831776.1) | 1,821/455 | 6,828 | no | new (audit vs `bacillus-cross-source`) |
| 15 | *Pseudomonas putida* KT2440 (NC_002947.3) | 5,505/1,376 | 20,643 | no (same genus as CDBProm) | new (audit vs `cdbprom-pseudomonas`) |
| 16 | *Shigella flexneri* 5a M90T (NZ_CP037923.1) | 7,808/1,952 | 29,280 | no; source of S. Typhimurium and *K. pneumoniae* hits (F-108) | `enteric-cross-source` |
| 17 | *Sinorhizobium meliloti* 1021 (NC_003047.1) | 11,586/2,896 | 43,446 | no | new (audit vs 2) |
| 18 | *Staphylococcus aureus* MW2 (NC_003923.1) | 1,575/394 | 5,907 | no | new (audit vs 19) |
| 19 | *S. epidermidis* ATCC 12228 (NC_004461.1) | 1,318/329 | 4,941 | no | new (audit vs 18) |
| 20 | *Synechococcus elongatus* PCC 7942 (CP000100.1) | 1,128/282 | 4,230 | no (not *Synechocystis*) | new (audit vs cyanobacterial clusters) |
| 21 | *Thermococcus kodakarensis* KOD1 (NC_006624.1), archaeon | 1,930/483 | 7,239 | no | new |
| 22 | *Xanthomonas campestris* pv. campestris B100 (AM920689.1) | 2,370/593 | 8,889 | no | new |
| 23 | *Bacillus subtilis* 168 (NC_000964.3) | 530/133 | 1,989 | CNNProm, same strain | `bacillus-cross-source` |

- **Cluster rule.** A shared strain or species puts collections in one cluster a priori.
  *Shigella* joins the enteric cluster because F-108 already links it to
  S. Typhimurium and *K. pneumoniae*. Other links are left to the alignment audit under
  the dependency-v4 rule (more than 10 records with a cross-dataset neighbour).
- **Cluster count.** Six collections (9, 10, 12, 13, 16, 23) fall into existing clusters.
  The other 17 form between 11 and 14 new clusters: 14 if no same-genus or same-order
  pair is linked by the audit, 11 if *C. diphtheriae*, *P. putida*, and the two
  staphylococci are linked. In-scope clusters would rise from 10 to 21–24.
- **Caveat on independence.** All new clusters come from one construction procedure (PPD
  positives, one negative rule, one group). They are independent at the record level,
  but a source-level artefact would affect all of them. Reporting by source is proposed
  as a sensitivity analysis.
- **Class semantics (E6).** The publication documents both classes. Positives are PPD
  promoters at −60..+20. Negatives come from CDS longer than 2,000 bp and from
  convergent intergenic regions longer than 81 bp. Two risks:
  - Exact cross-label collisions show that the negative sampling did not exclude known
    promoter windows (F-163). E3 removes these collisions, but shifted overlaps remain.
  - Convergent regions can hold unannotated antisense or sRNA promoters, and CDS can
    hold internal promoters. How many is unknown (hypothesis). After mapping, two
    counts can be made from coordinates only: negative windows that overlap a positive
    window, and positives inside a CDS.

  Proposed E6 status: pass, with the limitation "negatives not screened against
  promoter loci", as for the CNNProm CDS negatives.
- **E9.** The source states the window −60..+20 (TSS index 60), so the anchor is
  documented, as for CNNProm. PPD is not local, and no TSS check against it is
  proposed.
- **Gaps.**
  - PPD: the version and download date are not stated, and neither the TSS coordinates
    nor their assembly version are released.
  - Negatives: the sampling seed, the sliding-window step and strand, and the CD-HIT
    parameters other than identity 0.8 are not released.
  - Author split: random 4:1 per class, with no seed or grouping, and group safety is
    not documented. CD-HIT does not join cross-class or partly overlapping windows.
  - Headers carry species and class only, with no coordinates or strand.
  - Table 3 lists only the chromosome for *S. meliloti*, without the pSymA and pSymB
    megaplasmids, and three replicons for *B. cenocepacia*, without the plasmid.
    Positives on unlisted replicons would not map, so mapping should use the full
    assembly of each listed accession.
  - *H. pylori* has 8 records that are not strict DNA.
- **Contract numbering.** The eukaryotic work holds `reference_coordinate_mapping_v5`,
  `grouped_domain_window_build_v4` and `homology_grouping_v3` (R-109, R-117). It will
  also need successors of the eligibility manifest and the evaluation protocol. The
  iPro-MP contracts take the next free numbers. Whether eligibility manifest v5 covers
  both streams is an owner decision.
- **Proposed decisions (stage B, owner).**
  - (B1) Repartition with `homology_grouping_v2`. Keep the author split only for a
    `pub` reproduction.
  - (B2) The primary scope is the 17 collections outside existing clusters. The 6 in
    existing clusters form a predeclared sensitivity analysis, so the approved clusters
    keep their composition.
  - (B3) Condition `orig` (released, filtered), with identity
    `<collection_id>.orig-common-v1`. Both negative sources keep label 0 and their
    `source_class`.
  - (B4) A successor of the dependency manifest, with an alignment audit in both
    directions: iPro-MP against the 13 eligible datasets, and among the 23 collections.
    It uses the v4 rule.
  - (B5) Run stage C as listed in the task brief, with each item authorized
    separately.

## R-119 · 2026-11-09 · Bhandari reconstructed condition: diagnosis (stage A)

- **Owner request.** Take the Bhandari collections to an eligibility decision as a
  reconstructed (`recon`) condition with genomic controls, for a secondary family
  outside the confirmatory family, in stages A to F with an owner decision after each.
- **Scope of this step.** Diagnosis only. Read: `docs/dataset_eligibility.md`, the
  condition, negative-control, CDS, GraphPro reconstruction, homology grouping, and
  window specs, `docs/bhandari_nominal_plant_assessment.md`, logs R-018 to R-026, R-036,
  R-060, R-064, R-066, R-101 to R-118, and the Bhandari, eligibility, evaluation, and
  mapping configs. No mapping, build, audit, or training ran; no partition exists for
  these datasets; no model output was read; no contract was created or changed.
- **Counts.** A read-only script outside the repository (`bhandari_inventory.py`,
  SHA-256 `13670507…`) counted records, lengths, strict DNA, unique sequences, unique
  251-nt crops, header assemblies, contig classes, strands, accession prefixes, and mean
  GC over the seven Bhandari canonical tables (`can-v1` manifest `9fe13870…`,
  `bh-can-v1` manifest `34b75ea4…`), on commit `4a5a23d`; it wrote nothing. One `awk`
  count over the sacCer3 `ncbiRefSeq` table gave F-164. Inputs and hashes are in
  `docs/bhandari_reconstruction_diagnosis.md` §6.
- **Results.** F-164 (Yeast windows are ATG-anchored), F-165 (5,596 Human records on
  hg38 `_alt` contigs), F-166 (Human positives are development-exposed). Per-criterion
  gaps (E1 to E12, R1 to R7) are in the diagnosis document §3. Main points:
  - Human, Mouse, and *A. thaliana* have organism evidence and a verified TSS anchor
    for 95.6%, 44.0%, and 99.7% of records; unique placement is not measured.
  - No Bhandari collection has negatives; every `recon` dataset needs project-built
    controls. `bhandari-human-random-genomic` (593, no coordinates, GC 40.8%) cannot
    serve.
  - CDS controls are outside version 1 of the CDS protocol for eukaryotes.
  - Generic contract numbers are taken by the CNNProm eukaryotic and iPro-MP streams.
- **Proposed decisions.** BA-1 to BA-15 in the diagnosis document §4, pending the
  owner.

## R-120 · 2026-11-09 · iPro-MP: owner decisions and assembly acquisition v15 (design)

- **Decisions (project owner, 2026-11-09).** B1 to B5 of R-118 are approved as proposed:
  - (B1) repartition with `homology_grouping_v2`, keeping the author split only for a
    `pub` reproduction;
  - (B2) the primary scope is the 17 collections outside existing clusters, and the 6
    inside existing clusters are a predeclared sensitivity;
  - (B3) condition `orig`, identity `<collection_id>.orig-common-v1`, both negative
    sources labelled 0, each keeping its `source_class`;
  - (B4) a successor of the dependency manifest, based on an alignment audit in both
    directions (iPro-MP against the 13 eligible datasets, and among the 23 collections)
    under the v4 rule;
  - (B5) stage C runs item by item, each item authorized separately.

  No model output or test outcome informed these decisions. Whether eligibility
  manifest v5 is shared with the eukaryotic stream is still open.
- **Stage C1, canonicalization.** No new contract. The 23 collections are already
  canonical in `source_canonicalization_v1` (config `eb5460a0…`, manifest `9fe13870…`),
  with counts equal to Table 3 (R-118).
- **Stage C1, acquisition (design).** `configs/reference_acquisition_v15.yaml`
  (`baea9fe1…`, no state) covers the RefSeq genomic FASTA, GFF3, and assembly report of
  the 17 assemblies not acquired before: 51 files, each with an expected MD5 from the NCBI
  `md5checksums.txt` read on 2026-11-09T17:11Z. Each Table 3 accession was resolved to its
  assembly by NCBI elink. The other six assemblies are already acquired: v10 for *E. coli*,
  *B. subtilis*, and *Nostoc*; v11 for *H. pylori* and *C. glutamicum*; v12 for
  *C. jejuni* NCTC 11168. A plan-only run of `scripts/acquire_sources.py` (no
  `--execute`) listed 51 planned files and wrote nothing.
- **Notes for later stages.** Whole assemblies are acquired, so records on replicons that
  Table 3 does not list (*S. meliloti* pSymA and pSymB, the *B. cenocepacia* plasmid,
  and any *Shigella* plasmid) can map.
  - *P. putida*: NC_002947.3 has been replaced by NC_002947.4 (GCF_000007565.2). The
    acquired GCF_000007565.1 holds the Table 3 version.
  - *H. pylori*: NCBI reports NC_000915.1 as suppressed. GCF_000008525.1 (v11) still
    holds it.
  - Organism names differ from the designations in two cases: NCBI names
    *B. japonicum* USDA 110 *Bradyrhizobium diazoefficiens* USDA 110, and names
    *S. elongatus* "PCC 7942 = FACHB-805". The E7 audit config must declare these
    variants beforehand (lesson of F-153).
- **Next.** Run the acquisition with `--execute`, after authorization.

## R-121 · 2026-11-09 · Failure handling and the cluster-count contingency

- **Decision (project owner).** Two rules for the successor of
  `configs/evaluation_protocol_v5.yaml`. Scope 1 of the ten pre-execution decisions (the
  10 dependency clusters in scope are exactly the minimum for cross-dataset inference,
  so one lost cluster would block it). No test outcome or model output informed them.
- **Rule 1, failure types.**
  - *Infrastructure failure* (host loss, I/O error, out of memory): the same seed may be
    rerun with the same configuration, and the reason is recorded. This is not a
    substitution.
  - *Numerical failure* (NaN, divergence): `failed_seed_policy:
    report_do_not_replace` applies unchanged.
- **Rule 2, downgrade instead of changing the unit.** If fewer than 10 dependency
  clusters remain, the cross-dataset comparison becomes descriptive: median paired
  difference with its confidence interval and win/tie/loss counts, with no confirmatory
  p-value. Switching the inference unit to the dataset (13 units) stays forbidden,
  because it needs the residual dependence audit of R-100.
- **State.** Recorded only. No contract changed; the rules bind once written into the
  evaluation-protocol successor.

## R-122 · 2026-11-09 · CNNProm published architectures as the baseline beyond the pilot

- **Owner position.** The CNNProm baseline uses the architecture the article published
  for each dataset, compared descriptively with this project's models, with the caveats
  documented. The owner accepted the framing and asked for the rule in a spec.
- **Design.** `specs/cnnprom_published_architecture_baseline.md` maps the seven Table 2 rows that have a local collection to their
  251 nt or 81 nt windows, with shapes and parameter counts (64,286 to 2,961,386; the
  *E. coli* row reproduces the implemented 395,236). Human TATA has no local data. A row
  applies only to its own collection.
- **Pending.** Coverage rule C1: collections without a row use the article's usual
  architecture, 200,21,2 (`cnnprom_usual`); the alternative C2 gives them no CNNProm
  baseline. Sensitivity S1 runs `cnnprom_usual` on the Table 2 collections too.
- **Caveats fixed in the spec.** The selection procedure is not reported; selection used
  other partitions, negatives, and criteria; only the architecture was published; Table
  2 was chosen on data that contain this project's test records; CapsProm has no
  per-dataset tuning; coverage is partial; across datasets CNNProm is a family.
- **State.** Decided before any test result; the pilot has none either. No contract,
  release, or code changed, and nothing ran.

## R-123 · 2026-11-09 · Coverage rule C1 approved for the CNNProm baseline

- **Decision (project owner).** Coverage rule C1 of
  `specs/cnnprom_published_architecture_baseline.md` (R-122) is approved. A collection
  without a Table 2 row uses the article's usual architecture, 200,21,2, labeled
  `cnnprom_usual`. C2 (no CNNProm baseline there) is rejected.
- **State.** Decided before any test result. No contract, release, or code changed, and
  nothing ran. Each collection still needs its own versioned contract.

## R-124 · 2026-11-09 · iPro-MP assembly acquisition v15 (run)

- **Authorization.** The project owner authorized the download (stage C1 of R-118 and
  R-120). Config `configs/reference_acquisition_v15.yaml`, SHA-256 `baea9fe1…`. The config
  now has state and is immutable.
- **Run.** `scripts/acquire_sources.py --config configs/reference_acquisition_v15.yaml
  --execute` ran in WSL from 2026-11-09T17:40:30Z to 17:41:39Z. The code was commit
  `cdd310f`, with uncommitted changes from other streams in the tree. All 51 files were
  downloaded and recorded, and each matched its declared MD5. Output is in
  `data/acquired/reference_acquisition_v15/` (ignored). A committed copy of the
  manifest is in `manifests/provenance/reference_acquisition_v15/` (`3831aca8…`).
- **Check (scratch script, not a contract).** All 51 MD5 digests were recomputed and
  match. Every Table 3 accession appears in its assembly report with relationship `=`
  between its GenBank and RefSeq sequences. *P. putida* GCF_000007565.1 holds
  NC_002947.3, the version Table 3 cites.
  - Organism names in the reports agree with the designations except for the two
    variants noted in R-120: *Bradyrhizobium diazoefficiens* USDA 110, and
    *S. elongatus* "PCC 7942 = FACHB-805".
  - The *Paenibacillus* report has no infraspecific field; its organism name carries
    "SBR5".
  - Replicons per assembly are 1 to 7. *S. meliloti* has 3, including pSymA and pSymB.
    *B. cenocepacia* has 4, *S. epidermidis* 7, *H. volcanii* 5, and *Shigella* 2.

  This is an acquisition check, not the E7 audit, which comes later under its own config.
- **Not done.** No record was mapped and no partition, build output, or model output was
  read.
- **Next.** Stage C2: a coordinate mapping successor (v6) for the 23 iPro-MP collections,
  as a contract with a closed gate, for authorization.

## R-125 · 2026-11-09 · Non-coding control capacity of Bhandari Yeast

- **Owner request.** Measure the non-coding control capacity of yeast before deciding on
  re-anchoring it on an independent TSS map (BA-2 of R-119).
- **Procedure.** Read-only scratch script outside the repository (`yeast_capacity.py`,
  SHA-256 `ed8a1d87…`), WSL with the project environment, using
  `capsprom.data.twobit` and `genome_scan.contig_codes`; it wrote nothing. Four scenarios:
  TSS proxy at the ATG or extended 200 nt upstream, and coding sequence forbidden or
  allowed. No download, no partition, no model output.
- **Result.** F-167. Non-coding capacity is below one disjoint window per positive and
  pairs 66% to 85% of positives; allowing coding sequence gives about 5 windows per
  positive. A yeast "genomic" panel would therefore be mostly coding background, unlike
  the mammalian panels.
- **Not measured.** Unannotated transcription (CUTs, SUTs) and missing ncRNA genes, which
  would lower the non-coding count further; flexible window placement, which could raise
  the GC-matched share somewhat.

## R-126 · 2026-11-09 · iPro-MP coordinate mapping v6 (design)

- **Scope.** Stage C2 of R-118 and R-120. Design only: no record was mapped. A
  run of `scripts/map_coordinates.py` with the new config stopped at the closed gate and
  wrote nothing.
- **Contract.** `configs/reference_coordinate_mapping_v6.yaml` (`db60bb25…`; status
  `design_draft_execution_blocked`, `mapping_enabled: false`, no state). It maps the 23
  iPro-MP canonical collections with stage B2 exact both-strand search, the method of
  mappings v3 and v4. Each collection is searched against the whole RefSeq assembly that
  holds its Table 3 accession:
  - 17 assemblies come from acquisition v15 (R-124);
  - *E. coli*, *B. subtilis*, and *Nostoc* come from v10;
  - *C. glutamicum* and *H. pylori* come from v11, the same files as the CDBProm
    mapping;
  - *C. jejuni* NCTC 11168 comes from v12.

  Assembly evidence is `declared` for all 23: the publication states the accession, and
  the assembly report lists it with relationship `=`. A single exact locus therefore
  gives `verified`. The config pins the canonicalization config and the four acquisition
  configs by hash.
- **Rules stated in the policy.**
  - Version 6 only adds collections. Mappings v3, v4, and v5 are unchanged.
  - Headers have no coordinates, so there is no B1 check, and B3 alignment is not part
    of this version.
  - A locus on a replicon that Table 3 does not list is kept and reported by replicon,
    not treated as a mismatch.
  - Unmapped records are counted per class and become a later exclusion with a
    reason, never a relabelling.
  - Test records are read for sequence identity and coordinates only.
- **Open points for the run.**
  - Runtime is unknown. Mapping v4 took about 6 min for two collections, and v6 covers
    321,858 records in 23 shards. The mapping is resumable per shard, with atomic
    state.
  - The v11 *C. glutamicum* and *H. pylori* entries have FASTA only, with no GFF.
    The later coordinate diagnostics of E6 (positives inside CDS, negatives over
    positive windows) will need their annotation, through a separate acquisition.
- **Next.** Open the gate and run, after authorization. Before the run, `status` becomes
  `execution_enabled` and `mapping_enabled` becomes true.

## R-127 · 2026-11-09 · Eukaryotic control capacity: coding-exon and genomic panels

- **Owner request.** More evidence before deciding how eukaryotes enter the final study,
  starting from the CDS v1 exclusion of eukaryotes (`specs/cds_negative_control_protocol.md`).
- **Procedure.** Two read-only scripts outside the repository, run in WSL with the project
  environment (`capsprom.data.twobit`, `genome_scan.contig_codes`), on commit `4a5a23d`
  plus uncommitted documentation. Annotations already acquired: hg38 `ncbiRefSeqCurated`
  and mm10 and sacCer3 `ncbiRefSeq` (`ref-acq-v1`), TAIR10.1 RefSeq GTF (`ref-acq-v6`);
  genomes `hg38`, `mm10`, `sacCer3` (`acq-v1`) and GCF_000001735.4 (`ref-acq-v6`).
  Positives are the unique strict-DNA 251-nt crops (idx 500..750) of the 1,000-nt records
  of `bhandari-human`, `bhandari-nominal-plant`, `bhandari-history-arabidopsis`, and
  `bhandari-yeast`, before the BA-4 and BA-5 admission rules, so demand is overstated.
  - `cds_capacity.py` (`13ed830b…`): coding segments, 60-nt margins, antisense exons and
    r = 250 removed, disjoint tiling, one-to-one G/C matching at ±4, ±12, ±25. 4 min 55 s,
    peak 1.0 GB.
  - `genomic_capacity.py` (`e48f0857…`): disjoint tiles outside r = 250 of every
    annotated 5' end, G/C and CpG counts, one-to-one matching. 2 min 42 s, peak 5.3 GB.
  - Count-only summaries in `manifests/provenance/bhandari_control_capacity_v1/`. No
    download, partition, mapping, build, or model output.
- **Results.** F-168 (coding panel infeasible 1:1 for mouse, short for human, GC-biased
  for *A. thaliana*), F-169 (genomic panel feasible in all four, with a residual CpG gap
  at equal GC), F-170 (hypothesis: high-GC mammalian controls are the most
  positive-unlabeled). Consistent with the yeast non-coding count of F-167.
- **Simplifications.** Tiling counts are upper bounds for a random sampler. Same-strand
  overlap with other genes is merged rather than excluded; only one annotation defines
  TSS zones; repeat (soft-mask) content was not measured.

## R-128 · 2026-11-09 · Eukaryotic build v4 blocked by an oversized Human group

- **Run.** Job `eukaryotic-builds-v4-recon-v1` on bioserver03 (`grouped_domain_window_build_v4`,
  run-time SHA-256 `a07ea4d1…`; recon v1 `4ec24519…`), started 16:23:27Z, exit 1 at
  17:09:20Z after 45 min 53 s. The first dataset, `cnnprom-eukaryotic-Human_non_tata`, has a
  largest homology group above the 0.20 review limit, so the builder stopped as designed
  (`block_and_review`) with no partition and no recon build. Snapshot, blocked report, and
  log stay on the host (`manifests/remote_jobs.json`).
- **Diagnosis.** A local count-only script outside the repository (`diag_giant.py`, SHA-256
  `886de855…`, 65 min) rebuilt the 46,854 Human records with the v1 MMseqs2 hits
  (225,179 alignment edges, 165 Hamming edges) and the v4 loci (exact B2 plus accepted
  B3), and compared the largest connected component under six overlap-edge variants
  (F-171). No partition, no test outcome, no model output.
- **Reading.** Neither multi-locus records nor non-primary contigs drive the component.
  It is negatives tiled from the same and neighbouring GenBank clones (F-162): any two
  windows overlapping by one base are joined, so tiled fragments chain into one group.
- **Next.** Owner decision on a successor overlap rule (new versions of the homology
  grouping and both build configs); the frozen v4 and recon v1 configs stay unchanged.

## R-129 · 2026-11-09 · Layered CNNProm model for the published architectures

- **Decision (project owner).** Option A: a new model, not a change to the pilot class.
  `CnnPromLayered` and `CnnPromLayeredConfig` in `src/capsprom/models/cnnprom.py` take a
  list of (filters, length, pooling) layers, pooling 0 meaning none, under model name
  `cnnprom_layered`. `CnnProm` and `cnnprom_ecoli` are unchanged, so the E. coli fold
  and final-fit states and checkpoint keys stay valid.
- **Wiring.** `NeuralTrainingConfig.cnnprom_layered` is dropped from the serialized
  contract when absent, so CapsProm and E. coli state hashes are unchanged; loss,
  validation, and checkpoint prediction treat both CNNProm classes alike; canonical
  contracts select it with `model.name: cnnprom_layered` and `architecture.layers`.
  Runner version stays 7. `pilot_inference.py` is unchanged.
- **Checks.** `tests/test_cnnprom_layered.py`: the shapes and parameter counts of
  `specs/cnnprom_published_architecture_baseline.md` (64,286 to 2,961,386); with the same
  weights the E. coli row gives outputs equal to `CnnProm`; existing payloads do not
  gain the field.
- **State.** No contract, release, or run. Per-collection contracts stay pending.

## R-130 · 2026-11-09 · Draft protocol for model groups and inner-fold selection

- **Design (draft).** `specs/model_group_selection_protocol.md` organizes the models by
  question: G0 cheap references, G1 published CNNProm, G2a matched CNN, G2b searched
  CNN, and G3 capsule networks. Each group explores configurations only inside the
  inner folds of evaluation protocol v5, and one locked configuration per group reaches
  the test partition.
- **Fixed in the draft.** Selection criterion (mean inner MCC, parameter-count
  tie-break), equal budget for G2b and G3, an exploratory screening stage that ends with
  frozen search spaces, a selection ledger per group, and the contrasts: primary G3
  against G2a and G3 against G2b; secondary G3 against G0 and G1.
- **Open.** Owner decisions D1 to D7 of the spec (selection scope, G0 scope, G2a
  matching, selection seed, pruning, K and spaces, G1 in the G2b space).
- **State.** No contract, run, or gate change. Declared before any search or test result.

## R-131 · 2026-11-09 · iPro-MP mapping v6: local run stopped, remote run launched

- **Authorization.** The owner authorized mapping v6 (R-126). Before the run, `status`
  was set to `execution_enabled` and `mapping_enabled` to true. Config SHA-256 at run
  time is `314fc2c0…`. The config now has state and is immutable.
- **Local run (stopped).** The run started in WSL at 2026-11-09T18:22:08Z and finished
  only collection 01 (*A. baumannii*) in about 11 min. Exact search scans the genome
  once per record, so the whole run would have taken about 26 h. At the owner's request
  ("stop the local run and do it remote only"), the process was stopped at about
  19:00Z. Its partial output was moved, unused, to
  `data/coordinates/_aborted/reference_coordinate_mapping_v6_local_2026-11-09/`
  (ignored). The log is `outputs/logs/reference_coordinate_mapping_v6.log`.
- **Remote run (bioserver03, launched).** The host was idle: 20 cores, 62 GB.
  - **Snapshot.** `~/workspace/capsprom_mapping_v6/base` holds 135 files: `src/capsprom`,
    `scripts/map_coordinates.py`, the v6 config, the canonical manifest, the 23 iPro-MP
    canonical tables, the 4 acquisition manifests, and the 23 genomic FASTA files. All
    files were verified on the host against a SHA-256 list. No RegulonDB-acquired file
    was sent. The mapper modules on the host are `coordinate_mapping.py` `9e31731b…` and
    `exact_mapping.py` `f7b08c3a…`; both are identical in content to the committed
    files.
  - **Deviation from a single run.** `run_mapping_v6.sh` gives each collection its own
    working directory, with symlinks to the shared snapshot and its own
    `data/coordinates` output and mapping manifest. It runs the 23 collections with
    `--collection` through `xargs -P 20`, largest first. The mapper rewrites its
    manifest after every shard, so parallel shards must not share one. Code, config,
    method, and inputs are unchanged.
  - **Merge.** After the run, a merge step checks every shard's files against that
    shard's manifest. It then copies them into one
    `data/coordinates/reference_coordinate_mapping_v6/` and writes one manifest
    holding the 23 shard entries and all 23 runs, marked
    `merged_from_isolated_shards`.
  - **Code state.** The snapshot is not a git checkout, so the `code.commit` field of
    the runs is empty and `clean` is not meaningful. The code is identified by the
    module hashes above, at local commit `e4317d5`.
  - **Launch.** `nohup setsid`, PID 983839, started at 2026-11-09T19:03:47Z. Logs and
    per-shard exit codes are in `remote_jobs/`, and the overall exit code is in
    `remote_jobs/all.exit`. The job is registered as
    `reference-coordinate-mapping-v6-ipro-mp` in `manifests/remote_jobs.json`. The
    launcher SHA-256 is `bfcea007…`. Its comment cites R-127, the provisional number
    this entry had before other streams took R-127 to R-130.
  - **Early timing.** By 19:06Z seven small collections had finished with exit 0, at
    about 1.3 min each and 45 MB peak memory. The largest collection,
    *B. japonicum*, is estimated at about 50 min.
- **Next.** Fetch the outputs, merge, verify the hashes, and report counts per
  collection, class, status, and replicon. Then register the findings.

## R-132 · 2026-11-09 · iPro-MP mapping v6: remote run completed, merged, and summarized

- **Completion.** The bioserver03 job of R-131 ran from 2026-11-09T19:03:47Z to 19:53:15Z
  (49.5 min) and exited 0. All 23 shards exited 0. The longest shard took 8 min 45 s,
  and the peak memory of any shard was 186 MB.
- **Fetch and merge.** The shard outputs and logs were packed on the host as
  `fetch_v6.tgz` (`3d210128…`), and the hash matched after transfer.
  `merge_shards.py` (scratch, not a contract) checked each shard. Every shard has its
  config hash `314fc2c0…`, exactly its own shard, and one completed run, and its records
  and loci files match its shard manifest before and after the copy. The merged output
  is in `data/coordinates/reference_coordinate_mapping_v6/` (ignored), and its manifest
  (`edd2e074…`) holds 23 shards and 23 runs, marked `merged_from_isolated_shards`. A
  committed copy, together with the counts summary (`ca0f0d1a…`; counts and replicon
  accessions only, no sequences or record IDs), is in
  `manifests/provenance/reference_coordinate_mapping_v6/`. The job is marked completed
  in `manifests/remote_jobs.json`. The host copy is kept pending the owner's decision.
- **Result.** Findings F-172 to F-175.
  - 316,808 records verified, 4,553 ambiguous, 8 not evaluated, and 489 unmapped
    positives.
  - Eight of the nine single unmapped positives span the origin of a circular replicon.
  - The 480 *B. cenocepacia* positives form one contiguous block, placed between
    chromosome 3 and the plasmid in the released order, and are absent from the
    assembly.
  - Many loci fall on replicons that Table 3 does not list, which confirms the
    whole-assembly choice of R-120.
- **Diagnostics.** These are identity and coordinate checks only, with no statistic of
  sequence content: a search in the 160-nt junction of each replicon's end and start,
  and the order of records in the released files against the replicon of their first
  locus. No partition, build output, or model output was read.
- **Open (owner).**
  - (M1) The 9 unmapped singletons: exclude them with reason `no_exact_locus` in the
    build, or place the 8 origin-spanning windows by a circular search in a successor
    mapping.
  - (M2) The *B. cenocepacia* block: exclude its 480 records with a reason, or diagnose
    it first (F-175) by seeded alignment or another assembly.
  - (M3) Whether to keep the host copy.
- **Next.** After M1 and M2, stage C3, the E7/E9 audit config. It must declare the
  organism variants of R-120.

## R-133 · 2026-11-09 · Minimum genomic overlap: threshold diagnosis of the eukaryotic builds

- **Procedure.** Count-only script outside the repository (`diag_threshold.py`, SHA-256
  `cbb38c5f…`), run locally in WSL in 2 h 06 min, peak 0.76 GB. Same records, v1 MMseqs2
  hits, Hamming edges, and v4 loci as R-128. For each of the five datasets, the closest
  genomic overlap of every record pair was computed once, then genomic edges were kept
  only when the pair shares at least 1, 26, 63, 126, 176, 201, 226, or 251 bases. No
  partition, test outcome, or model output.
- **Result.** F-176. Only Human non-TATA exceeds the 0.20 limit; the other four pass even
  with the one-base rule.
- **Next.** Owner decision on the successor overlap rule (R-128).

## R-134 · 2026-11-09 · iPro-MP unmapped records: owner decisions M1 and M2, and the block diagnosis

- **Owner decisions (2026-11-09).** "Execute M1, M2": M1 as recommended in R-132
  (exclude), and M2 as recommended (diagnose the block first).
- **Diagnosis (M2).** Count-only script outside the source tree, kept with its summary
  in `manifests/provenance/ipro_mp_unmapped_seed_diagnosis_v1/` (`seed_diag_v6.py`,
  SHA-256 `b716ca0a…`; `summary.json`, `8cb9ae40…`). It checks the mapping v6 config
  (`314fc2c0…`) and merged manifest (`edd2e074…`), tiles each of the 489 unmapped
  records with 32-nt and 16-nt seeds, and scans its own assembly and the other 22
  iPro-MP assemblies, each contig extended circularly by its first 80 nt. Run locally in
  WSL in 42 s, peak 0.36 GB. It reads the records only for identity, and no partition,
  build output, test outcome, or model output. Result: F-177.
- **Decision.** All 489 records are excluded in the grouped build (stage C4) with a
  per-record reason; no label changes and no record is relabelled:
  - `origin_spanning_window` for the 8 windows of F-173 that place only across a
    replicon origin (M1; a circular search in a successor mapping is not run);
  - `no_exact_locus` for the *B. japonicum* record (M1);
  - `not_in_declared_assembly` for the 480 *B. cenocepacia* records of F-174 and F-177
    (M2), 387 from the released train file and 93 from the released test file. The
    origin-spanning window inside the block keeps this block reason.
  The exclusion criterion is genomic identity alone, set before any build or model
  output, so it is not an outcome-based selection. After it, *B. cenocepacia* keeps
  7,343 of 7,730 released train positives and 1,840 of 1,933 test positives. The
  build ledger must count the exclusions per split and class.
- **Open.** The origin of the block (another *B. cenocepacia* genome or an extraction
  error, F-175) is not needed for the build. It can be tested later by an exact search
  against other *B. cenocepacia* assemblies, which needs a new acquisition. M3 (the
  bioserver03 host copy) stays open.
- **Next.** Stage C3, the E7/E9 audit config.

## R-135 · 2026-11-09 · Pair-type overlap rule: diagnosis on Human non-TATA

- **Procedure.** Count-only script outside the repository (`diag_pairtype.py`, SHA-256
  `87867efe…`), run locally in WSL in 1 h 05 min, peak 0.65 GB, on
  `cnnprom-eukaryotic-Human_non_tata` with the inputs of R-133. Candidate rule: a genomic
  edge when a pair involving a positive shares at least 1 base, and when two negatives
  share at least 126, 150, 176, or 201 bases. No partition, test outcome, or model output.
- **Result.** F-178. With 176 nt between negatives, the largest group equals the
  176-nt-for-all rule (5,110, 10.9%), and the rule keeps 697 positive-involving pairs
  that share 1 to 175 nt and have no sequence edge.
- **Bound for the other datasets.** Their edge sets under this rule lie between the
  176-nt and one-base rules, so their largest group is at most the one-base value of
  F-176 (1.2% or less).
- **Next.** Owner decision on the successor rule and its negative-negative threshold.

## R-136 · 2026-11-09 · Draft training contract for the 13 prokaryotic datasets

- **Request.** The owner asked for the training contract that the per-collection CNNProm
  contracts must pin (R-123 left those contracts waiting for a build and a protocol).
- **Design (draft).** `configs/prokaryotic_orig_common_training_v1.yaml` with
  `specs/prokaryotic_orig_common_training.md`. Scope: the 13 datasets of grouped build v3
  and eligibility manifest v4, condition `orig`, protocol `common`. It pins evaluation
  protocol v5, build v3 with state and audit, eligibility v4, dependency v4, homology
  grouping v2, and each `records.csv` by SHA-256. Partitions and inner folds come from the
  build's `partition` column. Seeds, epoch rule, ceiling 50, and patience 15 follow
  protocol v5.
- **G1.** `cnnprom_table2` for CNNProm *E. coli* and *B. subtilis*, `cnnprom_usual` for
  the 11 CDBProm datasets (C1) and for the two CNNProm datasets (S1): 15 pairs, 900 fits,
  proposed as three execution contracts.
- **Left open.** G0, G2a, G2b, and G3 wait for decisions D1 to D7 of the model-group
  protocol (R-130). Also open: a `records.csv` reader for the existing writer, the gates of
  protocol v5, R-121 in its successor, the R-100 partition source for pooled models, and
  RegulonDB panels on remote hosts.
- **Checks.** `tests/test_prokaryotic_training_contract.py`: gates closed, pinned hashes,
  the 13 dataset IDs against eligibility v4 and build v3, protocol-v5 rules, and the G1
  parameter counts.
- **State.** No state file, materialization, or run. Every gate is false. Partition sizes
  were counted; no test label or model output was read.

## R-137 · 2026-11-09 · Pair-type overlap rule: owner decision and successor configs (design)

- **Owner decision.** Successor of homology grouping v3 for the five CNNProm eukaryotic
  datasets, with three explicit minimum shared overlaps: positive-positive 1 nt,
  positive-negative 1 nt, negative-negative 176 nt (0.70 of 251). Same rule in every
  dataset and in both conditions. Basis: R-128, R-133, R-135 (F-171, F-176, F-178).
- **Configs (gates closed, `design_locked`).**
  - `configs/homology_grouping_v4.yaml` (`e15c1ae9…`): v3 plus
    `minimum_shared_bases_by_pair_type`, the threshold-choice and residual statements,
    and `label_blind: false_for_genomic_overlap_edge_only`.
  - `configs/grouped_domain_window_build_v5.yaml` (`7289cea9…`): build v4 with grouping v4
    and output root `grouped_domain_window_v5`; inputs, filters, crop rule, seeds, and
    datasets unchanged.
  - `configs/cnnprom_eukaryotic_reconstructed_build_v2.yaml` (`3ab704bc…`): recon v1 with
    grouping v4, counterpart build v5 (pinned at its gate-closed hash; to be re-pinned
    when the gates open), identity `<collection_id>-reconstructed-v2`. Recon v1 was never
    built.
- **Code.** `genomic_overlap_audit.pair_type_overlap_edges`, `overlap_edges_for_rule`
  (v3 and v4 rules), and `residual_crossings`. Both builders read the rule from the
  protocol; manifests add `below_threshold_overlap_pairs` and
  `below_threshold_crossings` by boundary, pair type, and shared bin (1, 63, 126 nt).
  The spec (`specs/homology_grouping_protocol.md` §3) states version 4. Two new tests.
- **Smoke run.** Both builders on Arabidopsis TATA with gate-open copies of the configs
  in a scratch directory outside the repository: largest group 4, zero crossing edges in
  both conditions, 88 (orig) and 80 (recon) below-threshold pairs, all negative-negative.
  Only counts were read. `make check`: 424 passed, 1 skipped.
- **Next.** Owner review, then open both gates and run on bioserver03.

## R-138 · 2026-11-10 · Eukaryotic grouped build v5 and reconstructed build v2 (launched)

- **Authorization.** Owner approval to open both gates and run on bioserver03.
- **Run-time hashes.** `configs/grouped_domain_window_build_v5.yaml` `fa93a366…`
  (`execution_enabled`, `build_enabled: true`); `configs/cnnprom_eukaryotic_reconstructed_build_v2.yaml`
  `b2f01101…`, re-pinned to the open build v5 hash; `configs/homology_grouping_v4.yaml`
  `e15c1ae9…`. The three hashes were checked on the host after transfer.
- **Host copy.** `~/workspace/capsprom_build_v5`, a host-side copy of the build v4 inputs
  (canonical tables, mapping v5, B3 v1, build-v1 records, twoBit files) without the v4
  outputs; current `src/`, the two builders, the three configs, and
  `outputs/remote_jobs_b3/run_build_v5.sh` sent from the workstation. No RegulonDB data.
- **Job.** `eukaryotic-builds-v5-recon-v2`, PID 986794, started 2026-11-10T00:00:21Z,
  MMseqs2 `b7ef6e0e`, 16 threads; registered in `manifests/remote_jobs.json`. Build v4
  took 46 min on Human non-TATA before blocking; the full run is expected to take
  several hours. No automatic monitoring beyond this interaction.

## R-139 · 2026-11-09 · iPro-MP E7/E9 audit v3 (stage C3, design)

- **Contract.** `configs/prokaryotic_eligibility_audit_v3.yaml` (SHA-256 `cf37ee2b…`;
  gate `audit_enabled: false`). It is a new scope for the 23 iPro-MP collections;
  versions 1 and 2 and their outputs are unchanged. All pins were checked: mapping v6
  config `314fc2c0…` and merged manifest `edd2e074…`, the 23 canonical tables (hashes
  from canonical manifest `9fe13870…`), the 23 assembly FASTA files, and the
  exclusion list. With the gate false, the script stops before reading any record.
- **Exclusion list.** `manifests/provenance/ipro_mp_record_exclusions_v1/exclusions.csv`
  (`5190b443…`; 489 rows of record ID, collection, released split, class, mapping
  status, reason, and evidence; no sequences), written by `make_exclusions.py` in the
  same folder (`933727b1…`) from the mapping v6 records and the replicon junctions. The
  counts equal R-134: 8 `origin_spanning_window`, 1 `no_exact_locus`, and 480
  `not_in_declared_assembly` (387 train, 93 test). Grouped build C4 is to read the same
  list.
- **E7.** As in version 2, with two additions.
  - Records on the exclusion list leave the status count and are reported by reason. A
    listed record whose mapping status differs from the list, or that is missing from
    the canonical table, blocks the dataset.
  - A species-level synonym, *B. japonicum* to *B. diazoefficiens* (USDA 110, R-124).
  The name variants that do not change genus and species are declared in advance for
  the report: *S. elongatus* "= FACHB-805", and the *X. campestris* header without
  B100. The *Paenibacillus* strain is in the header, although the assembly report has
  no infraspecific field. Expected without the exclusion list: 10 datasets blocked by
  `unmapped` (all on the list), and *H. pylori* passing with 8 `ambiguous_bases`.
- **E9.** All 23 are source-declared native windows (−60..+20, TSS index 60, R-118).
  PPD TSS coordinates are not released, and no primary TSS table is checked, so the
  anchor is documented but not independently verified. This is a declared limitation,
  as for the CDBProm datasets other than *C. pneumoniae*. An optional successor could
  check the *E. coli* positives against RegulonDB, local only, without outputs leaving
  the machine. It is not part of this version.
- **Code.** `eligibility_audit.py`: `designation_tokens` and `e7_check` take optional
  species synonyms and reported exclusions. Version 2 output is unchanged when these
  are absent. `scripts/audit_prokaryotic_eligibility.py`: inline datasets when no build
  exists, an optional override, and the pinned exclusion list. There is a new fixture
  test in `tests/test_eligibility_audit.py`.
- **Open (owner).** Authorization to enable the gate and run the audit locally (a few
  seconds, counts only). M3 (the bioserver03 host copy) stays open.

## R-140 · 2026-11-09 · iPro-MP E7/E9 audit v3 (stage C3, run)

- **Authorization.** The owner authorized the audit ("Autorizar auditoria"). Before the
  run, only `status` (to `execution_enabled`) and `audit_enabled` (to true) changed in
  the R-139 config, which moved its SHA-256 from `cf37ee2b…` to `b07b3fce…`. The config
  has state now.
- **Run.** Local WSL, 2026-11-10T00:31:17Z to 00:31:27Z (13.6 s, peak 0.25 GB), exit 0, on
  commit `4ff156a`. The tree was not clean: the R-139 audit code and the other streams'
  changes were uncommitted. All pins matched. The outputs are in
  `outputs/reports/prokaryotic_eligibility_audit_v3/` (ignored), with a committed copy
  in `manifests/provenance/prokaryotic_eligibility_audit_v3/`: names, status counts,
  and hashes, with no sequences or record IDs. The audit read no partition, build
  output, test outcome, or model output.
- **Result.** F-179. E7 passes for all 23. E9 is a declared limitation: the anchor is
  source-declared, not independently verified.
- **Consequence.** The 23 datasets can set `organism.verified_organism` in their grouped
  build config, citing F-179. *B. japonicum* uses the NCBI name *B. diazoefficiens*,
  and *X. campestris* B100 rests on the assembly, not the header.
- **Next.** Stage C4, the grouped build. It needs a design and the next free build
  version, and it reads the same exclusion list. It is authorized separately.

## R-141 · 2026-11-10 · iPro-MP grouped build v6 (stage C4, design)

- **Contract.** `configs/grouped_domain_window_build_v6.yaml` (SHA-256 `4bf57ca5…`; gate
  `build_enabled: false`; training and confirmatory use false). Version 6 is the next
  free build number; v4 and v5 belong to the eukaryotic stream. All 54 pins match:
  - homology grouping v2 (`27209155…`) and evaluation protocol v5 (`f0e7b343…`);
  - the canonical manifest (`9fe13870…`);
  - mapping v6 (`314fc2c0…`, manifest `edd2e074…`);
  - audit v3 (`b07b3fce…`, e7.csv `2df0e5e3…`);
  - the exclusion list (`5190b443…`);
  - 23 canonical tables and 23 assembly FASTA files.
  With the gate false, the builder stops before reading any record.
- **Design.**
  - **Scope.** All 23 collections. Each carries `analysis_scope`: `primary` for the 17
    collections outside approved clusters, and `sensitivity` for 9, 10, 12, 13, 16,
    and 23 (B2).
  - **Filters**, in order:
    1. `declared_exclusion`: the 489 records of R-134, with their reasons;
    2. length (E8);
    3. cross-label collision (E3; expected to remove the 342 records of F-163);
    4. within-class duplicate (E4);
    5. strict DNA (E2; the 8 *H. pylori* records).
    Within-class duplicates keep the first record in `record_index` order. Since
    `record_index` restarts in each released file, ties keep the canonical order,
    train before test.
  - **Crop.** All three source classes are native 81-nt windows.
  - **Grouping.** As in build v3: alignment, Hamming, and every-locus genomic overlap of
    at least 1 nt; test fraction 0.2, seed 42, 5 inner folds; block-and-review above
    0.20; zero crossing edges required.
  - **Released split.** Kept per record as `source_split`, for a later `pub`
    reproduction only (B1). There is no sequence-equivalence reference, since no earlier
    build of these collections exists.
  - **Organism.** `organism.verified_organism` is filled from F-179.
- **Code.**
  - `prokaryotic_rebuild.rebuild_rows` takes optional declared exclusions, run as a
    first stage. An excluded ID missing from the rows is an error. The new stage is
    ledgered with counts before and after.
  - `scripts/build_grouped_domain_window_v3.py` takes an optional equivalence
    reference, writes `source_split` when the reference is absent, and accepts the
    pinned exclusion list. Build v3 behaviour is unchanged.
  - There is a new fixture test in `tests/test_prokaryotic_rebuild.py`.
- **Risk.** The 1-nt overlap rule made Human non-TATA block in build v4 (R-128). The
  iPro-MP windows sit at dense PPD TSSs and sample CDS and intergenic regions of small
  genomes, so a large overlap component is possible in the biggest collections
  (*B. japonicum* 44k and *S. meliloti* 43k records). The build then stops on that
  dataset by design and partitions nothing. Build v3's largest group was 1.38%.
- **Execution proposal.** bioserver03, as for mapping v6: a pinned snapshot, the MMseqs2
  binary already on the host (`~/tools/mmseqs-b7ef6e0e`), one process, and resume by
  dataset. Estimated under 1 h. Build v3 took 13 min for 13 smaller datasets.
- **Open (owner).** Authorization to enable the gate and run on bioserver03. M3 stays
  open.

## R-142 · 2026-11-10 · iPro-MP grouped build v6 executed (stage C4)

- **Authorization.** The owner authorized the build on 2026-11-10. The config gate was
  then set (`status: execution_enabled`, `build_enabled: true`; SHA-256 `50ffab68…`).
  Nothing else in the config changed, and training and confirmatory use stay false.
- **Execution.** bioserver03, `~/workspace/capsprom_build_v6`:
  - src, the builder, the config, homology grouping v2, evaluation protocol v5, and the
    exclusion list were sent from the workstation (87 files, SHA-256 checked);
  - the 23 canonical tables, the canonical manifest, and the 23 genomes were copied
    from the host copy of mapping v6;
  - all 54 pins were checked on the host before launch;
  - MMseqs2 `b7ef6e0e…`, 16 threads, one process per dataset in config order.
- **First attempt stopped by the hit-cap guard.** At 11:18 UTC the first dataset
  stopped after 30 s with "1 queries reached max_seqs", and so did the next nine, run
  one at a time. Nothing was partitioned or written.
  - **Cause.** The iPro-MP `record_id`s contain a space: the source path is
    `ipro-mp/Benchmark Dataset/…`. MMseqs2 keeps a FASTA header only up to its first
    whitespace, so every record of a dataset collapsed into one query ID in the hits.
  - **Scope.** This was a defect in the build, not a property of the data. The guard
    (`fail_if_max_seqs_reached`) caught it before any edge was used. No earlier build
    is affected: no `record_id` in the local `records.csv` outputs of earlier builds
    contains whitespace.
  - **Fix.**
    - The builder now runs the search on positional aliases (`r<index in records.csv
      order>`) and maps the edges back to the record IDs. Grouping, partitioning, and
      every output keep the real IDs, and the build manifest records
      `mmseqs.query_ids`.
    - `homology_grouping.write_fasta` now raises an error on an empty ID or one with
      whitespace, for every stream.
    - New test: `test_write_fasta_rejects_ids_that_mmseqs_would_truncate`. `make check`
      passed (427 passed, 1 skipped).
  - **Effect on results.** For IDs without whitespace, the alignment edges are the same
    as before. The protocol, the config, and the thresholds are unchanged. The failed
    attempt's log is kept on the host in `remote_jobs/failed_run_1/`.
- **Second run.** 11:52 to 13:35 UTC, with the corrected code (hashes checked on the
  host). All 23 datasets exited 0 and none blocked. Results are in F-180.
- **Outputs.** `data/processed/assembled_datasets/grouped_domain_window_v6/` (not
  committed):
  - `build_state.json` is `e4941a37…`;
  - each dataset has `records.csv`, `loci.csv`, `ledger.json`, and
    `build_manifest.json`;
  - the archive was fetched with SHA-256 `88f7eec4…`;
  - the per-dataset MMseqs2 work directories (hits and FASTA) stay on the host, and
    their hashes are in each build manifest;
  - locally, every output hash, the state file, the config hash, the partition counts,
    and zero crossing edges were verified.
- **Next.** Stage C5, the independent audit of build v6, to be authorized separately.
  It should look at the two largest components (*S. meliloti* 17.3%, *S. flexneri*
  13.8%). M3 stays open; the host copy now also holds build v6.

## R-143 · 2026-11-10 · Independent audit of grouped build v6 (stage C5, design)

- **Contract.** `configs/grouped_build_v6_audit_v1.yaml` (SHA-256 `14f39a6e…`; gate
  `audit_enabled: false`). It pins the build config (`50ffab68…`), the build state
  (`e4941a37…`), and the thresholds of homology grouping v2 (`27209155…`: identity and
  coverage 0.80, Hamming 0.20, component limit 0.20, `max_seqs` 1000, 5 inner folds).
  With the gate false, the script stops before reading any record.
- **Checks.** The same as the build v3 audit (R-106), from code that shares no search,
  overlap, or distance code with the builder:
  - output, state, and hit-table hashes;
  - provenance of every record (ID, label, source class, declared crop) against the
    canonical table;
  - the ledger covers every other canonical record once, and the length rule matches
    the canonical flag;
  - every exact locus from a separate k-mer index, compared with `loci.csv`;
  - overlap, Hamming (both strands), and alignment pairs that cross train-test, an
    inner fold, or two groups;
  - groups unsplit, the 0.20 component limit, five inner folds with both classes.
- **Changes for build v6.**
  - **Released split.** In place of the v3 sequence equivalence, `source_split` must
    equal the canonical table's.
  - **Exclusions.** The declared exclusions must equal the pinned list of R-134,
    reasons included.
  - **Aliases.** The alignment pairs map the positional aliases of R-142 back by
    `records.csv` order.
  - **Groups.** New: the groups are rebuilt as connected components of the audit's own
    pairs, and must equal the build's groups (`require_components_match_groups`).
  - **Diagnostics.** New, counts only:
    - the largest component under each edge type alone;
    - the composition of the largest group by label and source class, and its
      partition;
    - how many released test records fall in the project test partition.
- **Code.**
  - `src/capsprom/data/build_audit.py` gains `components` (union-find) and
    `same_partition`, with a new test in `tests/test_build_audit.py`.
  - `scripts/audit_grouped_build_v3.py` takes the v6 branches above. The audit manifest
    adds `code_sha256` of the script and module, and leaves the git fields null outside
    a git work tree.
  - **Regression.** The build v3 audit was re-run on CDBProm *Anabaena* into a
    scratch directory. Every earlier check came out identical, and the groups equal
    the audit components.
- **Execution proposal.** bioserver03, in `~/workspace/capsprom_build_v6`, where the
  outputs, the hit tables (22 MB), the canonical tables, and the genomes already are.
  The script, the module, and the config are sent with SHA-256 checks. Results are
  fetched and a counts-only copy goes to
  `manifests/provenance/grouped_build_v6_audit_v1/`. The all-pairs Hamming search is
  the slowest step for the 43k-record datasets; the whole audit is estimated under 1 h.
- **Open (owner).** Authorization to enable the gate and run on bioserver03.

## R-144 · 2026-11-10 · Independent audit of grouped build v6 executed (stage C5)

- **Authorization.** The owner authorized the audit on 2026-11-10. The gate was then
  set (`status: execution_enabled`, `audit_enabled: true`; SHA-256 `1241475b…`).
  Nothing else changed.
- **Execution.**
  - bioserver03, in `~/workspace/capsprom_build_v6`, 18:22 to 18:41 UTC (19 min, peak
    1.5 GB).
  - The config, `scripts/audit_grouped_build_v3.py` (`3fee87d8…`), and
    `src/capsprom/data/build_audit.py` (`51da6736…`) were sent with SHA-256 checks.
  - The audit manifest records these code hashes. Its git fields are null, since the
    host directory is not a work tree.
  - Exit 0; 23 of 23 datasets audited and passed.
- **Outputs.** `outputs/reports/grouped_build_v6_audit_v1/` holds `results.json`
  (`83b67be3…`) and `audit_manifest.json` (`c1d47161…`). A committed copy is in
  `manifests/provenance/grouped_build_v6_audit_v1/`. It holds counts only, with no
  record IDs or sequences. Findings are F-181 and F-182. No model output was read.
- **Next.** Stage C6: the dependency audit of the iPro-MP datasets and dependency
  manifest v5, to be authorized separately. M3 stays open.

## R-145 · 2026-11-10 · Dependency audit of the iPro-MP datasets (stage C6, design)

- **Contract.** `configs/ipro_mp_dependency_audit_v1.yaml` (SHA-256 `ae541615…`; gate
  `audit_enabled: false`). It implements B4 of R-118 and R-120. It pins:
  - dependency manifest v4 (`e46826c6…`) and eligibility manifest v4 (`273d1002…`);
  - homology grouping v2 (`27209155…`);
  - grouped build v3 (config `7b61ca03…`, state `266c5aeb…`) and its 13 `records.csv`
    files;
  - grouped build v6 (config `50ffab68…`, state `e4941a37…`) and its 23 `records.csv`
    files;
  - the build v6 audit results (`83b67be3…`).
  With the gate false, the script stops before reading any record.
- **Procedure.**
  - **Search.** The 13 eligible prokaryotic datasets and the 23 iPro-MP datasets are
    pooled, train and test together: 357,245 records (36,228 + 321,017). One MMseqs2 all-versus-all
    search runs under the homology-grouping-v2 thresholds: both strands, identity and
    coverage of both sequences at least 0.80. The R-033 procedure covers both
    directions in one search. Same-dataset hits are dropped, and the run fails if any
    query reaches `max_seqs`. Record IDs reach MMseqs2 as positional aliases (R-142).
  - **Exact identities.** These are added on either strand.
  - **Counts.** For each dataset pair, the audit counts the records of each side with a
    neighbour on the other side, the exact subset, and the neighbour pairs by label
    agreement.
- **Rule** (dependency v4, B2, B4):
  - **Links.** A pair is linked when either side has more than 10 records with a
    neighbour.
  - **A priori joins** (shared strain or species, R-118 table): collections 9, 10, 12,
    13, 16, and 23 join their approved clusters. The four *C. jejuni* strains join the
    candidate cluster `graphpro-v3-campylobacter`.
  - **Approved clusters are fixed.** A link between two approved v4 clusters is not
    applied and is reported. So is a primary-scope collection that lands in a cluster
    holding an eligible dataset, and a sensitivity collection that does not. These
    three cases go to the owner.
  - **New clusters.** Each is named after its smallest dataset ID.
- **Outputs.** `results.json` with counts only (no record IDs or sequences) and an audit
  manifest with code hashes. Dataset dependency manifest v5 is drafted afterwards from
  these results, for owner approval.
- **Code.**
  - `src/capsprom/data/dependency.py` gains `cross_dataset_pair_counts` and
    `propose_clusters`, with a new test in `tests/test_dataset_dependency.py`.
  - The runner is `scripts/audit_ipro_mp_dependency.py`.
  - **Smoke test.** The runner was tested on bioserver03 with synthetic data and the
    pinned MMseqs2. A 15-record set at 96% identity was linked and flagged as primary
    scope in an approved cluster. A sensitivity set assigned to a candidate-only
    cluster was flagged. An unrelated set formed a new cluster.
- **Execution proposal.** bioserver03, in `~/workspace/capsprom_build_v6`. The 13
  build-v3 `records.csv` files (CDBProm and CNNProm sources; no RegulonDB acquisition)
  and the code are sent with SHA-256 checks. MMseqs2 `b7ef6e0e…`, 16 threads.
  Estimated under 1 h.
- **Open (owner).** Authorization to enable the gate and run.

## R-146 · 2026-11-10 · Decision D5: successive halving over inner folds

- **Decision (project owner).** D5 of `specs/model_group_selection_protocol.md` (R-130):
  G2b and G3 use the same synchronous successive halving, with inner folds as the
  resource. Rungs at 2, 4, and 5 folds in fixed order, best half kept after each of the
  first two rungs (rounded up), and the protocol criterion among the finalists. The owner
  chose a first rung of two folds over one fold to lower noise.
- **Why folds, not epochs.** Every fit still trains to the epoch rule, so finalists keep
  the five-fold criterion and the lower-median epoch. A cut by epochs would favor fast
  learners within each arm, and CapsProm converges more slowly per epoch than CNNProm
  (F-150).
- **Cost.** For K = 20 and 13 datasets: 845 inner fits instead of 1,300.
- **State.** Decided before any search or test result. D1 to D4, D6, and D7 stay open.
  No contract, run, or gate changed.

## R-147 · 2026-11-10 · Decisions D1 and D2: selection scope

- **Decision (project owner).** The recommendations of
  `specs/model_group_selection_protocol.md` (R-130) for D1 and D2 are approved.
- **D1, global selection for G2b and G3.** One configuration per group for all datasets,
  chosen by the median across datasets of the per-dataset criterion. Reasons: lower cost,
  less selection noise on small datasets, and the dataset is the inference unit. Per
  dataset selection is not used.
- **D2, per-dataset grids for G0.** Logistic regression and XGBoost select their
  configuration on each dataset's inner folds. The search budget of each side is stated
  next to every G0 contrast, because G0 is tuned per dataset while G2b and G3 are not.
- **State.** Decided before any search or test result. D3, D4, D6, and D7 stay open. No
  contract, run, or gate changed.

## R-148 · 2026-11-10 · Decision D3 deferred: G2a parameter matching

- **Decision (project owner).** D3 of `specs/model_group_selection_protocol.md` (how the
  G2a CNN matches CapsProm in parameters: tolerance and where the parameters go) is
  deferred.
- **Effect.** None on the current steps. G2a is derived from the locked G3 configuration,
  and its contract comes only after that lock, so screening, the G0, G2b, and G3
  contracts, and the G1 contracts do not depend on D3. D3 must be decided before the
  G2a contract and before any G3 test result.
- **State.** No contract, run, or gate changed. D4, D6, and D7 stay open.

## R-149 · 2026-11-10 · Research question reformulated: best CapsProm against the published CNNProm

- **Decision (project owner).** The thesis does not ask "best capsule network against best
  CNN" and no CNN is searched. It asks how the best CapsProm compares with CNNProm as
  published by Umarov and Solovyev (2017), in two settings:
  - *local*: one model per dataset; the published architecture for that dataset
    (`cnnprom_table2`, else `cnnprom_usual` by C1) against CapsProm searched on that
    dataset's inner folds;
  - *global*: one model trained on the pooled training data of all datasets and tested on
    each; `cnnprom_usual` against CapsProm searched on the pooled inner folds. The owner
    chose this meaning of "global" over one configuration shared by per-dataset models.
- **Search (owner choice).** CapsProm uses Optuna TPE, multivariate, seeded, sequential,
  K trials per study (13 local studies, 1 global), with the pilot configuration enqueued
  first. Pruning keeps folds as the resource and rungs at 2, 4, and 5 folds; a trial stops
  at rungs 2 and 4 if below the median of earlier trials there, after S start-up trials.
- **Effect on `specs/model_group_selection_protocol.md`.** G2b and D7 are removed. D1
  becomes local plus global, superseding R-147 for G3. D5 becomes sequential median
  pruning, superseding the synchronous form of R-146, which needs the full configuration
  list in advance. Primary contrasts: local G3 against local G1, global G3 against global
  G1 (Holm across the two). G2a stays as a secondary, derived control on the global lock,
  because G3 against G1 cannot attribute a difference to capsules. New D8: the R-100
  exclusion must be adopted before any global run.
- **Aligned.** `specs/cnnprom_published_architecture_baseline.md` (local and global
  settings) and the draft training contract `configs/prokaryotic_orig_common_training_v1.yaml`
  (pooled `cnnprom_usual` entry, pending R-100; 960 planned G1 fits).
- **Caveats recorded.** The primary contrasts compare a searched model with a fixed one,
  and the budget asymmetry is reported; the global CNN follows the article in architecture
  only, since the article trained one model per organism.
- **State.** Decided before any search or test result. No contract state, run, or gate
  changed. Open: D4, D6 (K, S, space), D8, and owner approval of the training contract.

## R-150 · 2026-11-10 · Decision D4: selection seed 42

- **Decision (project owner).** D4 of `specs/model_group_selection_protocol.md`: every
  search trial of a searching group (G0 where stochastic, G3) trains with seed 42. The
  locked configuration then runs the final fit with the ten predeclared seeds, which
  include 42, so its final-fit result is not reported apart from the others.
- **Not covered.** The Optuna sampler seed is a separate value, fixed in the G3 contract.
- **Aligned.** The draft training contract `configs/prokaryotic_orig_common_training_v1.yaml`
  moves the selection seed from pending to established; its spec and the roadmap follow.
- **State.** Decided before any search or test result. No contract state, run, or gate
  changed. Open: D6 (K, S, space, sampler seed) after screening, D8 (R-100), and owner
  approval of the training contract.

## R-151 · 2026-11-10 · Decision D6: search budget, axes, and screening design

- **Decision (project owner),** for G3 in `specs/model_group_selection_protocol.md`:
  - K = 50 trials per Optuna study (13 local, 1 global); S = 10 start-up trials, never
    pruned and sampled at random before TPE models;
  - sampler seed 20261110, a sampling seed under `specs/seed_policy.md`;
  - candidate axes: stem convolution (filters, kernel), primary capsules (channels,
    dimension, kernel, stride), routing (iterations, gradient mode; dynamic routing kept),
    and training (learning rate, batch size). The decoder stays disabled;
  - ranges come from screening: inner fold 0 of the 13 datasets, a scrambled Sobol sample
    of 64 configurations, seed 42, full epoch rule (ceiling 50, patience 15), 832 fits.
    Its output (narrowed ranges, and axes fixed where they show no effect) needs owner
    approval before the G3 contract.
- **Correction.** In the question on K, I first gave per-setting times of about 6 h local
  and 9 h global for K = 50. The pilot timing gives about 13.5 h and 11 h before pruning
  (3,250 fits of about 15 s; 250 pooled fits of about 160 s). The owner confirmed K = 50 on
  the corrected figures.
- **Caveats.** Ten axes leave TPE 40 guided trials per study, which is why screening may
  fix axes. Screening reuses the inner folds of the later search; it is exploratory and
  the space is frozen before any G3 trial. The Sobol seed is still to be set in the
  screening config: under the seed policy it must differ from 20261110.
- **State.** Decided before any search or test result. No config, run, or gate changed.

## R-152 · 2026-11-10 · G3 screening: ranges, Sobol seed, and host

- **Decision (project owner),** for the screening of `specs/model_group_selection_protocol.md`
  (R-151):
  - ranges: convolution filters 64-512 (log, multiples of 32), kernel 5-21 (odd); primary
    channels 8-64 (log), dimension 4-16, kernel 5-15 (odd), stride 1-3; routing
    iterations 1-5, gradient mode `final_iteration` or `full`; learning rate 1e-5 to 1e-3
    (log); batch size 16, 32, 64, or 128;
  - Sobol seed 2026111002. `specs/seed_policy.md` gains a same-day rule: a second
    configuration-sampling procedure designed on a date already used takes the date plus
    a two-digit suffix from `02`;
  - host: bioserver03 with all 13 datasets, CNNProm *E. coli* included. The E. coli folds
    derive from RegulonDB; `docs/regulondb_license_compliance.md` records the choice.
    Nothing is sent before the run is authorized.
- **Checks.** Every point of the box is a valid CapsProm (primary positions 16 to 73).
  Corner models have about 37,000 and 9.4 million parameters against 869,888 in the
  pilot, so the 3.5 h estimate is a lower bound.
- **State.** Decided before any search or test result. No config, run, or gate changed.
  Next: the screening config, then its authorized run.

## R-153 · 2026-11-10 · G3 screening config drafted

- **Request.** The owner asked for the screening config of R-151 and R-152.
- **Design (draft).** `configs/capsprom_g3_screening_v1.yaml` pins the draft training
  contract (`573bd28d…`) and lists the 64 configurations of a scrambled Sobol sample
  (seed 2026111002, `scipy.stats.qmc.Sobol`, scipy 1.18.0), generated and mapped by
  `scripts/generate_g3_screening_sample.py`. Each configuration trains on folds 1 to 4 and
  is scored on fold 0 of each of the 13 datasets with seed 42, ceiling 50, and patience
  15: 832 fits on bioserver03.
- **Sample.** Parameters range from 78,920 to 3,563,232 (median 656,382; pilot 869,888).
  Stride, routing iterations, gradient mode, and batch size are balanced within one
  point per value.
- **Checks.** `tests/test_g3_screening_config.py`: the listed configurations equal the
  generator's output, gates are closed, test partitions are never read, the training
  contract pin matches, seeds follow the policy, every point is a valid CapsProm inside
  the ranges, and the mapping reaches both ends of each range.
- **Pending.** Owner approval of this config and of the training contract; the
  `records.csv` reader and materialization; a screening runner that reuses
  `canonical_neural`; an authorized release for bioserver03.
- **State.** Nothing materialized, sent, or run. Every gate is false.

## R-154 · 2026-11-10 · Records reader and G3 screening runner

- **Request.** The owner asked for the two missing pieces of R-153.
- **Reader and materializer.** `src/capsprom/data/common_training.py` reads a grouped-build
  `records.csv` after checking its pinned hash, stops on any partition other than `test`
  and `train:0` to `train:4`, and writes each dataset with the pilot writer
  (`write_condition`): one training file, one test file, and the fold manifest. It runs
  only when the training contract opens `materialization_enabled` or an exact release
  opens that gate alone.
- **Screening runner.** `src/capsprom/g3_screening.py` pins the config, the training
  contract, and every materialized training file and fold manifest in a plan; trains one
  listed configuration on folds 1 to 4 and scores it on fold 0 with
  `run_training_with_validation`; logs one MLflow child run per job; and rewrites the plan
  atomically after each job. Completed and failed jobs are not rerun; an interrupted job
  resumes from its checkpoint. It runs only when the config opens `screening_enabled` or
  an exact release opens that gate alone. It never opens a test file.
  `scripts/run_g3_screening.py` exposes `materialize`, `prepare`, and `run`.
- **Contract updates.** The draft training contract records the reader and materializer
  and drops the reader from its open items; its new hash is pinned in
  `configs/capsprom_g3_screening_v1.yaml`, whose pending list now names the materialization
  run and the screening analysis.
- **Checks.** `tests/test_g3_screening_runner.py` on synthetic data in a temporary folder:
  hash and partition checks, gate and release checks for both steps, the configuration
  mapping, a full CPU materialize-prepare-run cycle with resume, and no test file in the
  plan.
- **State.** No real data materialized, nothing sent, nothing run. Every gate is false.

## R-155 · 2026-11-10 · Training contract and G3 screening config approved

- **Decision (project owner).** Approved:
  - `configs/prokaryotic_orig_common_training_v1.yaml` (R-136, as amended in R-149 to
    R-154), SHA-256 `dd0fe1ecf0b9872c0629a313e477c7ce6e77a46d9df566a9bbaf619712432ead`;
  - `configs/capsprom_g3_screening_v1.yaml` (R-153, R-154), SHA-256 `84d9b6face169330e67ccaf465888bba1489b72d524217095f93ef25d52bf317`, which
    pins the approved contract.
- **Effect.** Only `owner_contract_approval` and `owner_config_approval` open. Every
  execution gate stays false: materialization, screening, training, final fits, and test
  evaluation each need a separate authorized release. Neither file has a state file yet;
  once one exists, a change means a new version.
- **Still open.** D8 (the R-100 exclusion, for the global setting only), RegulonDB on
  remote hosts for the G1 runs, the gates of evaluation protocol v5, and the screening
  analysis that proposes ranges from the 832 scores.
- **State.** Decided before any search or test result. Nothing materialized, sent, or run.

## R-156 · 2026-11-11 · Dependency audit of the iPro-MP datasets executed (stage C6)

- **Authorization.** The owner authorized the audit on 2026-11-11. The gate was then
  set (`status: execution_enabled`, `audit_enabled: true`; SHA-256 `3f007d0a…`).
  Nothing else changed.
- **Execution.**
  - bioserver03, in `~/workspace/capsprom_build_v6`, 11:09 to 11:11 UTC (1 min 42 s,
    peak 1.4 GB).
  - The config, the code, the pinned manifests, the build v3 config and state, and the
    13 build-v3 `records.csv` files were sent (21 files, SHA-256 checked).
  - MMseqs2 `b7ef6e0e…`, 16 threads. No query reached `max_seqs`.
  - Exit 0.
- **Outputs.** `outputs/reports/ipro_mp_dependency_audit_v1/` holds `results.json`
  (`fc3571af…`) and `audit_manifest.json` (`930493ac…`). The copy in
  `manifests/provenance/ipro_mp_dependency_audit_v1/` holds dataset-level counts only.
  The hit table (30 MB) stays on the host. Findings are F-183 and F-184. No model
  output was read.
- **Outcome.** The declared rule cannot be applied as written. F-184 lists 17 links
  between approved clusters, which B2 forbids changing. The owner must choose the rule
  before dependency manifest v5 is drafted. Options:
  - (a) Keep the v4 rule. Approved clusters merge, and the cross-dataset comparison
    becomes descriptive under R-121.
  - (b) A new versioned rule with a proportional threshold: more than 1% of either
    dataset's records with a cross-dataset neighbour. The 1% value is shown in F-184
    as one example, not as a tuned choice.
  - (c) Clusters from shared strain or species only, with residual cross-dataset
    neighbours handled at record level by the R-100 exclusion.

  No test outcome or model output is involved. The counts describe dataset structure.

## R-157 · 2026-11-11 · Owner rule (c) and draft dependency manifest v5

- **Decision (project owner, 2026-11-11).** Option (c) of R-156: clusters by shared
  strain or species only. The v4 clusters stay fixed (B2). The a priori joins of R-118
  apply, and observed alignment links do not join clusters. Residual cross-dataset
  neighbours (F-183) are to be handled at record level by the cross-dataset neighbour
  exclusion of R-100, extended to the iPro-MP datasets in a separately authorized
  step before any confirmatory use. No model output or test outcome informed the
  decision.
- **Draft.** `configs/dataset_dependency_manifest_v5.yaml` (SHA-256 `80878fb4…`;
  `status: draft_pending_owner_approval`). It supersedes v4 (`e46826c6…`) once
  approved. It pins the audit config (`3f007d0a…`) and results (`fc3571af…`).
  - **Datasets.** 44: the 21 of v4, unchanged, and the 23 iPro-MP collections as
    candidates pending eligibility manifest v5, each with its `analysis_scope`.
  - **Clusters.** 27:
    - the 14 of v4;
    - the 6 sensitivity collections in their approved clusters (*E. coli* and
      *S. flexneri* in `enteric-cross-source`; *C. glutamicum*, *H. pylori*, *Nostoc*,
      and *B. subtilis* in theirs);
    - the four *C. jejuni* strains in the candidate cluster
      `graphpro-v3-campylobacter`;
    - the 13 other primary-scope collections, one cluster each.
    The 17 primary-scope collections thus form 14 clusters, none of which holds an
    eligible dataset.
  - **Overlaps.** The manifest keeps the observed overlaps of the 22 within-cluster
    pairs of the new joins. It also keeps the 42 cross-cluster pairs that pass the v4
    count of 10 records, as input for the record-level exclusion (221 cross-cluster
    pairs have at least one neighbour). The v4 overlap lists are carried over.
- **Test.** `tests/test_dataset_dependency.py` checks the following: v4 clusters are
  unchanged, the counts are as stated, primary-scope clusters hold no eligible
  dataset, sensitivity collections sit in eligible clusters, and every residual pair
  crosses clusters.
- **Open (owner).** Approval of the draft. Then come E12 (stage C7) and stage D, the
  eligibility manifest v5 draft. Extending the R-100 exclusion to the iPro-MP datasets
  is a later, separately authorized step.

## R-158 · 2026-11-11 · Dependency manifest v5 approved

- **Decision (project owner, 2026-11-11).** The draft of R-157 is approved as written.
  `configs/dataset_dependency_manifest_v5.yaml` now has `status: approved` (SHA-256
  `ba8c68b4…`; the draft was `80878fb4…`). Nothing else changed. It has 44 datasets in
  27 clusters. The 17 primary-scope iPro-MP collections form 14 clusters with no
  eligible dataset, and every v4 cluster is unchanged.
- **Binding.** v5 binds no protocol yet. Evaluation protocol v5 keeps v4 until its
  successor names v5. The 23 iPro-MP datasets stay candidates until eligibility
  manifest v5.
- **Next.** E12 (stage C7), then the eligibility manifest v5 draft (stage D), each
  authorized separately. Extending the R-100 record-level exclusion to the iPro-MP
  datasets remains a later step.

## R-159 · 2026-11-11 · E12 audit of the iPro-MP datasets (stage C7, design)

- **Contract.** `configs/ipro_mp_external_resource_audit_v1.yaml` (SHA-256
  `e1076c7d…`; gate `audit_enabled: false`). It pins:
  - grouped build v6 (config `50ffab68…`, state `e4941a37…`) and its audit results
    (`83b67be3…`);
  - homology grouping v2 and the canonical manifest;
  - the GUE archive (`581ba5a6…`, the R-032 download).
  With the gate false, the script stops before reading any record.
- **Question (E12).** Have the external training data of a released baseline seen
  the test partitions of build v6? Two resources are checked:
  - the released iPro-MP training split, the data behind its released weights: all
    23 collections, strict DNA;
  - the GUE promoter sets `prom_300_all` and `prom_core_all` (train, dev, and test),
    used to fine-tune DNABERT-2 and EDEN.
- **Counts.** For each dataset and label, the audit counts test records that:
  - are released-train records;
  - have an exact released-train identity on either strand, in the same collection
    and in any collection;
  - have an MMseqs2 neighbour in the released-train split, in the same collection and
    in any collection;
  - have a GUE neighbour.
- **Settings.** As in R-032, with the homology-grouping-v2 thresholds (identity and
  coverage 0.80, k 9, both strands, `max_seqs` 1000; the run fails if any query
  reaches it). Coverage applies to both sequences for iPro-MP and to the 81-nt query
  for GUE, whose windows are 300 and 70 nt.
- **Expectation.** About 80% of each test partition (51,756 of 64,458; F-181) is
  released-train data, so the iPro-MP released weights are expected to fail E12 on
  every iPro-MP dataset by construction. GUE is human-only (F-109), so few neighbours
  are expected.
- **Consequence rule** (unchanged from eligibility manifest v4). E12 is diagnostic:
  dataset eligibility does not change. A released weight is not evaluated on an
  affected test set, and baselines are trained from scratch on the project
  partitions.
- **Not audited.** Unlabelled genome pretraining corpora are a declared limitation.
  The project feature encoder `DNA_bert_6` was pretrained on the human genome only.
- **Code.** `scripts/audit_ipro_mp_external_resources.py` has its own query-versus-
  target MMseqs2 search with positional aliases. It was smoke-tested on bioserver03
  with synthetic data and the pinned MMseqs2:
  - released-train records were counted as record, exact match, and neighbour;
  - a reverse complement inside a 300-nt GUE window was found;
  - a 70-nt GUE copy with two mismatches was found.
- **Execution proposal.** bioserver03, in `~/workspace/capsprom_build_v6`. The
  script, the config, and the GUE archive (public, 298 MB) are sent with SHA-256
  checks. Estimated a few minutes.
- **Housekeeping.** The local copy of the GUE archive is at
  `data/acquired/gue_r032/GUE.zip`, an ignored path.
- **Open (owner).** Authorization to enable the gate and run.

## R-160 · 2026-11-11 · E12 audit of the iPro-MP datasets executed (stage C7)

- **Authorization.** The owner authorized the audit on 2026-11-11. The gate was then
  set (`status: execution_enabled`, `audit_enabled: true`; SHA-256 `c477292d…`).
  Nothing else changed.
- **Execution.**
  - bioserver03, in `~/workspace/capsprom_build_v6`, 16:25:25 to 16:25:51 UTC (26 s,
    peak 0.3 GB).
  - The config, the script (`4854cba3…`), and the GUE archive (`581ba5a6…`) were sent
    with SHA-256 checks.
  - MMseqs2 `b7ef6e0e…`, 16 threads. The largest hit count per query was 13, under the
    cap.
  - Exit 0.
- **Outputs.** `outputs/reports/ipro_mp_external_resource_audit_v1/` holds
  `results.json` (`f1ee2886…`) and `audit_manifest.json` (`8c3c206b…`). The copy in
  `manifests/provenance/ipro_mp_external_resource_audit_v1/` holds counts per dataset
  and label only. Finding F-185. No model output was read.
- **Consequence** (rule of R-159).
  - Every iPro-MP dataset stays as eligible as before; E12 changes no eligibility.
  - The released iPro-MP weights must not be evaluated on any build-v6 test partition.
  - A GUE-fine-tuned checkpoint shows no overlap with these partitions.
  - Baselines are trained from scratch on the project partitions.
- **Next.** Stage D: the draft of eligibility manifest v5 for owner approval, with its
  protocol successor and the update of `docs/dataset_eligibility.md`.

## R-161 · 2026-11-11 · Eligibility manifest v5 and evaluation protocol v6 (stage D, drafts)

- **Status.** Drafts only. Nothing is approved, and no gate is open.
- **Eligibility manifest v5.** `configs/dataset_eligibility_manifest_v5.yaml` (SHA-256
  `406c0826…`; `status: draft_pending_owner_approval`; training and confirmatory-use
  gates false).
  - **Supersedes** v4 (`273d1002…`). It inherits the 13 prokaryotic datasets unchanged.
    The 5 eukaryotic datasets, the GraphPro exclusions, and the development panel stay
    as in v4.
  - **Proposed.** All 23 iPro-MP datasets are eligible in their `orig-common-v1`
    identities, 17 primary and 6 sensitivity (B2). That makes 36 proposed eligible
    datasets.
  - **Per dataset**, from the build v6 manifests and the C5 to C7 audits:
    - build manifest hash, records, test counts by label, homology groups, and
      largest-group fraction;
    - dependency cluster (manifest v5);
    - organism block (F-179);
    - criteria E1 to E12 with their findings, E12 with its own counts (F-185);
    - comparability and limitations: declared exclusions with reasons, a large group
      above 5% (F-182), residual cross-cluster pairs, and the replaced or suppressed
      RefSeq records.
  - **Common new limitations.** One construction procedure, so results are also
    reported by source. Negatives are not screened against promoter loci. Contig-origin
    windows were not searched. Released iPro-MP weights are excluded (F-185). Residual
    cross-cluster neighbours remain until the record-level exclusion. About 80% of each
    test partition is released-train data.
  - **Primary-scope clusters.** 24: the 10 of v4 and 14 new.
- **Evaluation protocol v6.** `configs/evaluation_protocol_v6.yaml` (SHA-256
  `569ab8cb…`; `design_draft_execution_blocked`). It is generated from v5
  (`f0e7b343…`) by targeted edits. The changes:
  - builds v3 and v6;
  - eligibility manifest v5 and dependency manifest v5 (`ba8c68b4…`);
  - analysis scopes: primary, sensitivity datasets added, and by source;
  - the record-level cross-dataset exclusion required before confirmatory use
    (R-157);
  - released pretrained weights never evaluated on overlapping test partitions
    (E12);
  - the R-121 failure types and cluster-count contingency (at least 10 clusters,
    otherwise descriptive, and never the dataset as unit);
  - new gates for eligibility v5, build v6, and the record-level exclusion, all false.
  Everything else is unchanged from v5.
- **Documentation.** `docs/dataset_eligibility.md` now covers the iPro-MP state in §1,
  E11 and E12 in §3.1, and three new gaps in §5.
- **Test.** `tests/test_eligibility_manifest_v5.py` checks the hashes, counts, and
  clusters of both drafts, and that every gate stays closed.
- **Open (owner).**
  - Approve, amend, or reject the eligibility draft per dataset, and the protocol
    draft.
  - Decide whether a shared successor covers the eukaryotic stream. The draft is
    prokaryotic only, as v4 was.
  - Later, each authorized separately: extend the R-100 exclusion to the iPro-MP
    datasets, then open the gates and write a training contract.
  - The other stream's training contract binds protocol v5 and the 13 datasets. The
    v6 draft does not change it.

## R-162 · 2026-11-11 · Eligibility manifest v5 and evaluation protocol v6 approved

- **Decision (project owner, 2026-11-11).** Both drafts of R-161 are approved as written.
  No model performance or test outcome informed the decision.
- **Change.** `configs/dataset_eligibility_manifest_v5.yaml` now has status `reviewed`,
  `approved_on` 2026-11-11, `approved_by` project_owner, and `approval_log` R-162 (SHA-256
  `47dc35ff…`; the draft was `406c0826…`). `configs/evaluation_protocol_v6.yaml` now has
  status `design_approved_execution_blocked` with the same approval fields and
  `eligible_dataset_count: 36` (SHA-256 `20452007…`; the draft was `569ab8cb…`). No
  criterion, limitation, scope, or rule changed. Both files are now contracts; any change
  needs a new version.
- **Eligible.** The 13 datasets of manifest v4 and the 23 iPro-MP datasets of build v6:
  17 in the primary scope, 6 in the predeclared sensitivity. The primary analysis has
  24 dependency clusters.
- **Still closed.** The manifest's `training_enabled` and `confirmatory_use_enabled`, and
  every gate of protocol v6, including `eligibility_manifest_v5_approved`, stay false, as
  for v4 in R-108. Each gate is opened by a separate owner authorization.
- **Unchanged.** The 5 eukaryotic datasets, the 8 GraphPro exclusions, and the development
  panel stay as in manifest v4. Whether a shared successor covers the eukaryotic stream is
  still open. The other stream's training contract still binds protocol v5 and the 13
  datasets.
- **Next, each authorized separately.** Extend the R-100 record-level exclusion to the
  iPro-MP datasets, then open the protocol v6 gates and write a training contract.

## R-163 · 2026-11-11 · Global setting reformulated as cluster-out pretraining and fine-tuning (design draft)

- **Status.** Design draft, pending owner approval. Nothing ran. No contract, spec, state,
  or gate changed. It came out of the discussion of how to extend the R-100 exclusion to
  the 36 eligible datasets (R-162).
- **Problem.** The global setting of R-149 is one model trained on the pooled training data
  and tested on each dataset. With 36 datasets, each way of building the pool answers a
  different question:
  - **One pool per evaluated dataset** (R-100 §3.5): 36 training pools.
  - **A single union pool:** it removes most same-species records. For example, 51% to 58%
    of each *C. jejuni* strain has a neighbour in another strain (F-183).
  - **Biology:** the promoter grammars differ across taxa (σ factors; an archaeon in scope),
    so a single pooled model mixes them.
- **Proposal (owner, in discussion).** Replace the pooled global model with transfer from
  the other datasets. For each dependency cluster C of the primary scope and each dataset D
  in C:
  1. *Pretraining.* Train on the training partitions of every dataset outside C, minus the
     records linked to any record of C, train or test (E(C), with the R-100 edges and
     thresholds). Test partitions never enter. Model and epoch selection use inner folds of
     the pretraining pool only; no record of C is seen.
  2. *Fine-tuning.* Start from the pretrained weights. Train on train(D) and select on D's
     inner folds, exactly as the local setting does.
  3. *Test.* Open test(D) once, after the lock, under the gates of protocol v6.
  - **Why D's training records count in E(C).** D's inner validation folds select the
    fine-tuning, so their neighbours must not be in the pretraining pool.
  - **Why the cluster is left out, not only D.** Leaving out the whole cluster keeps
    same-species sister datasets (the four *C. jejuni* strains, *E. coli* and
    *S. flexneri*) out of pretraining. It matches the inference unit and needs 24
    pretrainings for the primary scope instead of 36.
- **Questions answered.**
  - *Primary:* does knowledge of other organisms help predict D beyond D's own data? This
    is measured by fine-tuned against local, as a paired effect per dataset, aggregated per
    cluster.
  - *Secondary:* zero-shot evaluation of the pretrained model on test(D), as cross-organism
    generalization to an unseen cluster. This replaces the pooled global model as the
    answer to "one model for all".
- **Symmetry.** CapsProm and CNNProm get the same pretraining and fine-tuning procedure.
  The article trained one model per organism, so transfer is a declared deviation for the
  published CNN, as the pooled entry already was (R-149).
- **To fix before any run** (owner decisions):
  1. Approval of the reformulation. It supersedes the global meaning of R-149 (D1), changes
     the primary contrast "global G3 against global G1" to "transfer G3 against transfer
     G1", and changes the anchor of G2a, which is derived from the global G3 lock.
  2. How the pretraining architecture and hyperparameters are chosen. The proposal is to
     reuse the locked local configuration, so no search runs per pretraining pool.
  3. The fine-tuning protocol: which layers are trained, learning rate, epoch budget, and
     selection on D's inner folds.
  4. Pretraining scope: all 36 datasets, or the primary scope only, with the 6
     sensitivity datasets included or excluded.
  5. The role of R-100 v2. It becomes the exclusion for pretraining pools (E(C)). The
     residual test-set dependence between clusters (R-157) remains a separate audit with a
     decision rule fixed before it runs (R-100 §6).
  6. Predeclared sensitivities: leave-one-dataset-out pretraining for a few datasets, and
     the looser thresholds (a1, a2) of R-100. Also bacterial pretraining without
     *H. volcanii*, with the archaeon's results read separately, because archaeal
     transcription (TBP, TFB, a TATA-like box) is closer to the eukaryotic machinery than to
     the bacterial σ factors.
- **Domains kept apart (owner, 2026-11-12).** Pretraining and fine-tuning stay within one
  domain. The prokaryotic stream (81 nt) goes ahead under protocol v6. The eukaryotic
  datasets (251 nt) get the same design in their own protocol once their assemblies are
  resolved; with 5 datasets they stay below the 10-cluster minimum and are descriptive only
  (R-121). The reasons are different promoter grammars (σ factors against the RNA Pol II
  core promoter), input lengths that the architectures do not share, and data that have not
  gone through the same pipeline. Transfer across domains is outside the confirmatory scope
  and at most a later exploratory analysis.
- **Negatives for pretraining (owner, 2026-11-12).** The pretraining pools use only the
  project's own negative control, the `genomic_gc_matched` condition of
  `specs/negative_control_protocol.md`: one genomic control per positive TSS, from the same
  assembly, same window length and strand policy, outside the TSS margin, within the GC
  caliper, with each promoter-control pair kept in one partition. Source negatives never
  enter pretraining.
  - **Why.** Source negatives differ by construction: iPro-MP uses unscreened CDS and
    convergent intergenic windows (R-118), and CDBProm and CNNProm use their own rules. In a
    pooled pool the label then correlates with the construction rule, and a model can learn
    the source's background (codon periodicity, composition) instead of promoter structure.
    iPro-MP would supply about 85% of each pretraining pool and would carry its shortcut to
    every dataset.
  - **Consequences.** Every dataset in a pretraining pool needs a new `recon` identity with
    its own control generation, homology-grouped build, ledger, and audits, each authorized
    separately. E(C) of R-100 v2 is computed on these records. Fine-tuning and the local
    setting keep the `orig-common-v1` identities and their source negatives, so the
    contrast with the published CNNProm is unchanged.
  - **Open (owner).**
    7. *TSS anchor.* The protocol asks for an independently verified TSS per positive. Only
       CDBProm *C. pneumoniae* is verified (F-154); iPro-MP indices are source-declared
       (F-179) and CNNProm windows are native. Proposal: anchor on the mapped coordinate
       and the declared index, with the lack of verification declared as a limitation,
       rather than restrict pretraining to verified datasets.
    8. *Zero-shot test negatives.* Proposal: report zero-shot on test(D) with
       `genomic_gc_matched` controls (a reconstructed test identity per dataset, the
       secondary result) and on test(D) with source negatives (a sensitivity measuring
       the negative-definition shift), separately.
  - **Limitations.** Without a full TSS inventory per organism, the margin excludes only
    known TSSs, so controls can fall on unannotated promoters (positive-unlabeled, already
    declared in the protocol); this is larger in poorly annotated organisms.
- **Affected documents, once approved.** `specs/model_group_selection_protocol.md` (D1, D8,
  contrasts, G2a), `specs/cnnprom_published_architecture_baseline.md` (global entry),
  `specs/cross_dataset_neighbor_exclusion.md` (successor v2), `specs/negative_control_protocol.md`
  (pretraining use and the TSS anchor), and a successor of the
  training contract `configs/prokaryotic_orig_common_training_v1.yaml`, which belongs to the
  other stream. Each change gets its own version and log entry.

## R-164 · 2026-11-12 · E9 v4 TSS verification: source inventory (stage T1)

- **Request (project owner).** Verify the TSS index of the positives of the 36 eligible
  prokaryotic datasets against published primary TSS maps. The verification does not
  block R-163: the primary analysis keeps the declared anchor, and verification feeds a
  predeclared "verified positives only" sensitivity.
- **Clarification.** `specs/sequence_window_policy.md` accepts a declared or verified
  index. The iPro-MP and CNNProm native windows therefore meet the rule. The real gap is
  the undocumented index 500 of the 10 unverified CDBProm datasets (F-018, F-154).
- **Inventory.** `docs/tss_primary_map_inventory.md`, from a literature search only.
  Nothing was downloaded and no record was read. Candidate maps exist for all 11 CDBProm
  organisms and for most iPro-MP organisms. None was found yet for *P. putida* KT2440,
  *C. diphtheriae*, or *X. campestris* B100. Strains and assembly versions are still to be
  confirmed for many rows.
- **Circularity.** iPro-MP positives come from PPD, which compiles these maps. A check
  against the same study is labelled `extraction_verified`, and only a check against
  another study is `independently_verified`.
- **Constraints.** *E. coli* through RegulonDB runs locally only. Each download needs
  owner authorization.
- **Next.** Confirm the `to_confirm` rows, then the design (T2) and the proposed downloads
  (T3), each authorized separately.

## R-165 · 2026-11-12 · E9 v4: confirmation (T1b), design (T2), and acquisition (T3)

- **T1b, confirmation (no download).** `docs/tss_primary_map_inventory.md` updated. CDBProm
  references 24–28 are genome papers, so no CDBProm TSS source is named (F-186). PMID
  27748404 is an *E. coli* O104:H4 plasmid study, not a K-12 map (F-187). The PPD source
  study of 22 iPro-MP collections was read from the archived PPD reference list (F-188);
  the three organisms without a map in T1 have one (the PPD source studies).
- **T2, design (owner approval 2026-11-12).** `configs/prokaryotic_eligibility_audit_v4.yaml`
  (SHA-256 `6c08d9437855ec4d2fd96a8c2fada8f8a1d0f8dd5eb2a5d34d3cc63bf2c1a3b8`, all gates false). Decisions: tolerance ±1 nt with the signed offset
  reported; same-accession versions by coordinate offset confirmed by sequence, other
  accessions by exact unique carry of a ±50 nt window, otherwise `ambiguous_locus`, the
  pinned *H. pylori* assembly kept (R-120); five record statuses with precedence
  independently_verified > extraction_verified > no_tss_in_tolerance > ambiguous_locus >
  no_map; R-163 sensitivity filters positives only (verified by either route; secondary
  analysis independently_verified only where available), and a dataset with less than 50%
  verified positives is reported and left out of the sensitivity with a declared reason.
- **T3, acquisition (owner authorization 2026-11-12: open-access items only).** Config
  `configs/tss_map_acquisition_v1.yaml` (SHA-256
  `e9ebf65ae84b94fc40001e884f7de1218d6b0281b6882123925809e1cd05cbe2`), 18 Europe PMC
  supplementary bundles (16 CC BY, 2 CC BY-NC), 18/18 downloaded and hashed; manifest copy
  `manifests/provenance/tss_map_acquisition_v1/acquisition_manifest.json` (SHA-256
  `f9b0d07de08425c922d17b86528636f0f21826484b3fc62e3c8b92228f6a9dbc`). Not acquired: four free-to-read but unlicensed PMC articles (Thomason 2015,
  Mitschke 2011a and 2011b, Kröger 2012) and five paywalled ones (Bischler 2015, Sharma
  2010, D'Arrigo 2016, Alkhateeb 2016, Nicolas 2012, PMID 26133043). *E. coli* uses the
  existing local RegulonDB acquisition (`regulondb_tss_acquisition_v1`).
- **Code.** Uncommitted; base commit d57954e. No code changed.
- **Next.** T4 needs code (tolerance, statuses, carry of map TSSs) and a per-bundle table
  choice; both are brought to the owner before execution.

## R-166 · 2026-11-12 · E9 v4: audit code and map check (T4 preparation)

- **Owner decision.** Proceed without the nine maps that were not acquired (R-165).
- **Code (uncommitted).** `src/capsprom/data/tss_maps.py` (standard-library xlsx reader,
  table and GFF parsers, declared-base check, ±50 nt carry, record classification) and
  `scripts/audit_tss_verification.py` (`--maps-only`, per-dataset atomic state, resumable),
  tests `tests/test_tss_maps.py`; `make check` passes (455 passed, 1 skipped).
- **Config.** `configs/prokaryotic_eligibility_audit_v4.yaml` (SHA-256 `98bd1dc2…`) now lists
  36 datasets and 25 map specifications; 26 datasets have a map, 10 are `no_map`. Gate
  `map_check_enabled` true (reads maps and assemblies only); `audit_enabled` false.
- **Map check (no record read).** `outputs/reports/prokaryotic_eligibility_audit_v4/map_check.json`
  (SHA-256 `0f747d32…`): every parsed TSS falls on a contig of the pinned assembly. Where the
  table declares the TSS base, it agrees with the assembly: Prados 2016 7,696/7,696, Kim 2012
  3,143/3,143, Pfeifer-Sancar 2013 2,590/2,591, Schlüter 2013 16,992/17,001 (which also fixes
  the minus-strand column). RegulonDB was read locally only.
- **Open.** Kröger 2018 (independent map for iPro-MP 01) is on strain 17978-mff and needs the
  CP012004.1 genome to be carried; not included. The GFF TSS of Čuklina 2016 are 2-nt features;
  the 5' end is used, within the ±1 nt tolerance.

## R-167 · 2026-11-12 · E9 v4: Kröger 2018 added as independent map for iPro-MP 01

- **Owner decision.** Add Kröger 2018 before T4 execution.
- **Acquisition.** `configs/tss_map_acquisition_v2.yaml` (SHA-256 `230308e3…`): GenBank assembly
  GCA_001077675.1 (A. baumannii ATCC 17978-mff, CP012004.1 and plasmid CP012005.1), found by
  NCBI esearch on CP012004.1; NCBI MD5 verified. Genomic FASTA SHA-256 `e721fb48…`; manifest
  copy in `manifests/provenance/tss_map_acquisition_v2/`.
- **Map.** Table S2 of the existing d02 bundle (3,734 rows, TSS coordinate and strand on
  CP012004.1), role `independent`, carried to GCF_000015425.1 by exact unique ±50 nt match:
  3,660 carried, 58 not found, 13 not unique (3,659 distinct TSS after carry).
- **Convention check (maps only).** Of 1,540 Prados 2016 TSS, 631 have a carried Kröger TSS at
  offset 0, 122 at −1 and 119 at +1, with no shift bias; the 1-based reading is consistent.
- **Config.** `configs/prokaryotic_eligibility_audit_v4.yaml` now SHA-256 `5fcee600…` (26 map
  specifications); `map_check.json` regenerated, SHA-256 `78ffe56e…`. `audit_enabled` still
  false. `make check` passes (455 passed, 1 skipped). Nothing committed.

## R-168 · 2026-11-12 · E9 v4: first T4 pass and two coordinate-convention issues

- **Owner decision.** T4 authorized; gates `audit_enabled`, `remote_execution_enabled` and
  `regulondb_local_run_enabled` set true. 34 datasets ran on bioserver03
  (`~/workspace/capsprom_e9_v4`, tar with SHA256SUMS, no RegulonDB file shipped; `xlrd==2.0.2`
  from the project lock installed in the remote env); the two E. coli datasets ran locally.
- **Issue 1, CNNProm E. coli.** Its records map to NC_000913.2 (mapping v3), RegulonDB to
  NC_000913.3, so the first pass found no map contig (837 `no_tss_in_tolerance`). Fixed under
  D-T2-2 (same accession, other version, confirmed by sequence): the RegulonDB union is carried
  to NC_000913.2 by exact unique ±50 nt match (34,397 carried, 388 not unique, 13 not found,
  2 edge). Code: `same_as` aliases may carry; the RegulonDB map honours `carry`.
- **Issue 2, Čuklina 2016 GFF (iPro-MP 02).** TSS are 2-nt features. With the 5' end, every
  minus-strand record sits exactly 2 nt from the map TSS (7,557 of 7,559 uniquely mapped minus
  records at −2; plus strand 7,086 at 0). This is a strand-specific feature convention, not
  biology. Correcting it from record coordinates would be circular; held for the owner.
- **Status.** The config changed, so the first-pass results are superseded and every dataset
  reruns under the final config SHA. Nothing committed.

## R-169 · 2026-11-12 · E9 v4: T4 executed under the final config

- **Owner decision.** Fix the Čuklina 2016 minus-strand shift from the authors' own convention.
- **Evidence (no record used).** Additional file 3, Table S3 gives one coordinate per TSS. Against
  the GFF 2-nt features, all 15,923 TSS agree as: plus strand = GFF start, minus strand = GFF
  start − 1. The map now reads Table S3 (`kind: table`) instead of the GFF.
- **Config.** `configs/prokaryotic_eligibility_audit_v4.yaml` final SHA-256 `21200884…`;
  `map_check.json` SHA-256 `fca27532…`. All 36 dataset results under this SHA in
  `outputs/reports/prokaryotic_eligibility_audit_v4/datasets/` (34 on bioserver03, digests
  verified on return; the two E. coli datasets locally only).
- **Result (positives verified, independent + extraction, within ±1 nt).**
  - CDBProm with a map (7): 99.9–100% `independently_verified`, all at offset 0.
  - iPro-MP 01: 651 independent (Kröger) + 459 extraction of 1,111 (99.9%).
  - iPro-MP 02–07, 10, 11, 14, 16–21: 91.8–100% `extraction_verified`.
  - iPro-MP 08 (Wittchen 2018): 25.8%; iPro-MP 09 (Pfeifer-Sancar 2013, σA-motif TSS only):
    72.9%.
  - CNNProm E. coli: 834 of 839 (99.4%), after the NC_000913.2 carry (R-168).
  - `no_map` (10): iPro-MP 12, 13, 15, 22, 23; CNNProm B. subtilis; CDBProm H. pylori,
    Anabaena, S. Typhimurium, B. amyloliquefaciens.
- **Offsets.** Offset 0 dominates, except iPro-MP 16 (S. flexneri): all 9,386 at +1, a uniform
  1-nt convention difference between the Cervantes-Rivera 2020 table and the PPD windows, inside
  the approved tolerance. iPro-MP 10 has 1,617 at +1 against the RegulonDB union.
- **Under D-T2-4.** iPro-MP 08 (<50%) is reported and left out of the sensitivity; the ten
  `no_map` datasets have no verification. Model results were not read.
- **Next.** T5 (findings, `docs/dataset_eligibility.md` E9 row and §5, roadmap). Nothing committed.

## R-170 · 2026-11-12 · E9 v4: records and documents (T5)

- **Owner decision.** Start T5.
- **Findings.** F-189 (E9 v4 result), F-190 (Čuklina GFF convention), F-191 (CNNProm E. coli
  against RegulonDB on NC_000913.2), F-192 (uniform 1-nt offsets).
- **R-163 sensitivity (D-T2-4, fixed before results).** Primary: positives with
  `independently_verified` or `extraction_verified`, in the 25 datasets with a map and at least
  50% verified. Secondary: `independently_verified` only, in the 8 datasets where it reaches 50%
  (CDBProm 7 with a map, iPro-MP 01). Left out with reason: iPro-MP 08 (25.8%) and the ten
  `no_map` datasets. Per-record statuses are the `*.records.csv` files of the audit output.
- **Documents.** `docs/dataset_eligibility.md` E9 row and §5, the E9 v4 bullet of
  `docs/roadmap.md`, and an outcome section in `docs/tss_primary_map_inventory.md`. No label or
  eligibility change; eligibility manifest v5 is not edited and needs no successor.
- **Nothing committed.**

## R-171 · 2026-11-13 · Builds v5 and recon v2 outcome; recon build v3

- **Build v5 (bioserver03).** All five eukaryotic datasets of `grouped_domain_window_v5`
  completed under config `fa93a366…` (Human non-TATA manifest `96b452a1…`).
- **Recon v2 failed.** Job `eukaryotic-builds-v5-recon-v2` exited 1 after 33 min on its first
  dataset: `cnnprom-human-non-tata-reconstructed-v2: recon edges cross inherited partitions:
  {'train_test': 1, 'inner_fold': 3}`. No recon v2 dataset was written.
- **Diagnosis.** A patched copy of the builder (outside the repo, run only on bioserver03) listed
  the four crossing edges. All are alignment edges, and each has one endpoint that the B3 rule
  changed (`single_accepted_b3_locus`, 1 to 3 differences, negatives from v5 group 3):
  `nonprom_big:0002638`, `0002838`, `0002692` (train:0) each align with the identical positive
  `human_non_tata:0010322` (train:1), and `nonprom_big:0022029` (train:0) aligns with the
  identical negative `nonprom_big:0026471` (test). Per-record inheritance cannot absorb edges that
  the reconstruction itself creates.
- **Decision (owner).** Exclude the changed endpoint of every crossing edge, with reason
  `recon_edge_crosses_inherited_partition`, and regroup until no edge crosses; identical records
  keep their v5 partition, and a crossing edge between two identical records still fails.
- **Recon build v3.** `configs/cnnprom_eukaryotic_reconstructed_build_v3.yaml` (SHA `d2887ba7…`,
  gate opened 2026-11-13 by the owner) adds `crossing_policy: exclude_changed_endpoint`; the builder records the
  exclusions in `ledger.json` (`crossing_exclusion`) and the stage `after_crossing_exclusion`.
  Without `crossing_policy`, v2 behaviour is unchanged. Run authorized by the owner on 2026-11-13.
- **Recon v3 outcome (2026-11-13, bioserver03).** All five datasets completed (exit 0) with zero
  cross-partition edges. Records, crossing exclusions, and largest group: Human non-TATA 40,085,
  4 (the four diagnosed records), 3,047; Mouse non-TATA 37,425, 2, 272; Mouse TATA 4,362, 0, 7;
  Arabidopsis TATA 4,343, 0, 4; Arabidopsis non-TATA 17,225, 1, 9. Changed records are almost all
  negatives (Human 3,556 of 0 vs 52 of 1; Mouse non-TATA 2,475 vs 3; the others 290, 37, 121
  negatives and no positives). Outputs remain on bioserver03.

## R-172 · 2026-11-14 · Host for the CNNProm *E. coli* G1 runs

- **Decision (project owner).** The G1 CNNProm runs on CNNProm *E. coli*
  (`cnnprom_table2` and the S1 `cnnprom_usual`) may run on bioserver03, as the G3 screening
  may (R-152). This closes the open item `training.pending.regulondb_on_remote_hosts` of
  `configs/prokaryotic_orig_common_training_v1.yaml` and must be carried into its successor.
  The contract is not edited, because `configs/capsprom_g3_screening_v1.yaml` pins its hash.
- **Limits.** Only training and test panels go to the host, never an acquired RegulonDB
  file. Nothing is sent before the run is authorized. The CCG-UNAM question stays open.
- **G1 waits for protocol v6 (owner decision).** The prokaryotic stream goes ahead under
  protocol v6 with 36 datasets (R-162, R-163), while the approved training contract binds
  protocol v5 and 13 datasets. No G1 execution contract is drafted on that contract. G1 is
  specified once, for the 36 datasets, in the v6 training contract: `cnnprom_table2` on
  CNNProm *E. coli* and *B. subtilis*, `cnnprom_usual` elsewhere by C1, S1 on the two CNNProm
  datasets, and the transfer form of G1 once the R-163 decisions are made.
- **Deferred.** The pilot test evaluation; the pilot folders on bioserver03 stay (R-095).
- **State.** No contract, run, or transfer.

## R-173 · 2026-11-14 · R-163: transfer of the published CNNProm is a declared deviation

- **Decision (project owner, 2026-11-14).** Under the cluster-out design of R-163, G1 (the
  published CNNProm) gets the same pretraining and fine-tuning procedure as CapsProm. This is
  a declared deviation from Umarov and Solovyev (2017): the article trained one model per
  organism from scratch. The architecture follows the article; the training procedure does
  not. Only the local setting reproduces the article's procedure. The reason is symmetry:
  transfer G3 against local G1 would confound the capsule architecture with transfer.
- **Open.** The architecture used in pretraining when a cluster mixes `cnnprom_table2` and
  `cnnprom_usual` datasets (`enteric-cross-source` with CNNProm *E. coli*,
  `bacillus-cross-source` with CNNProm *B. subtilis*), to be decided with R-163 point 2.
- **State.** R-163 stays a draft pending approval of point 1. No contract, spec, run, or gate
  changed.

## R-174 · 2026-11-14 · Final-fit strategy pilot (design)

- **Status.** Design draft requested by the owner, pending approval. Nothing ran, and no
  contract, state, or gate changed.
- **Question.** After inner-fold selection, how should the evaluated model be produced?
  The three strategies are A, the current refit for the lower-median fold best epoch;
  B, a refit early-stopped on a grouped holdout; and C, an ensemble of the inner-fold
  best checkpoints. C costs only inference, because every fold job already saves its best
  checkpoint.
- **Design.** `specs/final_fit_strategy_pilot.md` and
  `configs/final_fit_strategy_pilot_v1.yaml` (draft, gates false). No test partition is
  read. Each of the 5 existing inner folds of train(D) serves in turn as the pilot block,
  with 4-fold selection on the rest. A, B, and C are scored on the block with MCC as the
  primary measure, plus AUPRC, Brier, calibration, seed stability, and GPU time. The
  decision rule is fixed before execution: C if it is non-inferior to A within 0.01 MCC
  in every dataset; B only if it beats A by more than 0.01; otherwise A.
- **Proposed.** Three datasets of different sizes (a small CDBProm dataset, CNNProm
  *E. coli* run locally because of RegulonDB, and a large iPro-MP dataset), CapsProm and
  CNNProm, seeds 42 to 44, and h ∈ {0.10, 0.20}, about 630 fits in total.
- **Open (owner).** Datasets, seeds, h, δ, and approval. The outcome only feeds a
  successor of the `final_fit` rule (training contract, R-163 point 3).

## R-175 · 2026-11-14 · Final-fit strategy pilot approved; host bioserver03

- **Decision (project owner).** The design of R-174 is approved as proposed, including
  the datasets by size class, CapsProm and CNNProm, seeds 42 to 44, h ∈ {0.10, 0.20}, and
  δ = 0.01. Every run is on bioserver03, on the GPU.
- **RegulonDB.** As in R-152 and R-172, only CNNProm *E. coli* training-partition panels go
  to the host, never an acquired RegulonDB file. No test partition is sent or read.
- **Change.** `configs/final_fit_strategy_pilot_v1.yaml` now has status
  `design_approved_execution_blocked` with the approval fields, host bioserver03 on cuda,
  and `owner_design_approval: true`. `training_enabled` stays false. The spec states the
  approval and the host.
- **Next.** Name the three concrete datasets and the CapsProm configuration, write the
  pilot runner, and test it on fixtures. The release (materialization, transfer, and
  training) needs its own authorization.

## R-176 · 2026-11-14 · Final-fit pilot: datasets and models

- **Decision (project owner).** The three pilot datasets are CDBProm *C. pneumoniae*
  (small, 808 records), CNNProm *E. coli* (medium, 3,839), and iPro-MP 15 *P. putida*
  KT2440 (large, 20,598; primary scope, largest homology group 2.8%). *B. japonicum* was
  set aside because its largest group holds 8.4% of its records and would unbalance the
  rotations. The choice rests on size and fold balance only, not on any model result.
- **Models.** CapsProm uses the pilot reference
  `configs/capsprom_basic_canonical_gpu_execution_v4.yaml`. CNNProm uses `cnnprom_table2`
  on *E. coli* and `cnnprom_usual` on the other two, by rule C1.
- **Change.** `configs/final_fit_strategy_pilot_v1.yaml` (SHA-256 `88452dd3…`). The other
  approved settings are unchanged, and `training_enabled` stays false.
- **Next.** The pilot runner, with fixture tests, then a separately authorized release.

## R-177 · 2026-11-14 · Final-fit pilot runner

- **Code.** `src/capsprom/final_fit_pilot.py` and `scripts/run_final_fit_pilot.py`
  (`prepare`, `run`, `decide`).
  - **Records.** The runner reads each pilot dataset's grouped-build `records.csv`, with
    the hash pinned in the plan. Test rows are skipped while the file is read and are
    never kept, scored, or written.
  - **Units.** One unit is a (dataset, model, seed, rotation k). It runs 4 inner jobs
    (`run_training_with_validation`), A (`run_fixed_epoch_training` at the lower-median
    best epoch), and B at each h with a grouped, label-stratified holdout of whole
    homology groups (seed `seed + 1000·k`). It then scores A, B, and C (the mean positive
    score of the 4 inner best checkpoints) on pilot block k.
  - **Scores and metrics.** Block scores are written per record. The metrics are MCC at
    a positive score above 0.5 (exact ties go to class 0, as in `raw_score_argmax`),
    AUPRC, Brier, and calibration slope. For CapsProm, the positive score is the relative
    capsule length, which is not a calibrated probability.
  - **Decision.** `decide` applies the rule of R-174.
  - **Resumability.** The plan is rewritten atomically after each job, and completed
    jobs are skipped.
  - **Gate.** Training is blocked unless the config gate is open, or a release opens
    `training_enabled` only.
  - **CNNProm.** It uses the layered model, with `cnnprom_table2_ecoli` on *E. coli* and
    `cnnprom_usual` elsewhere, and the G1 training settings.
- **Tests.** `tests/test_final_fit_pilot.py` uses fixtures on CPU with 2 epochs. It covers
  test-row exclusion, the grouped holdout, the tie rule, the gate and release checks, a
  full unit with resume, and the decision.
- **Declared choice.** The pilot logs to its plan and output files, not to MLflow. It is
  exploratory and selects only the final-fit rule.
- **Next.** A release that opens `training_enabled` for config `88452dd3…`, then the
  transfer to bioserver03 and the run, each authorized by the owner.

## R-178 · 2026-11-14 · Final-fit pilot release (draft)

- **Status.** Draft, pending owner authorization. Nothing was sent or run.
- **Release.** `configs/final_fit_strategy_pilot_release_v1.yaml`. It targets pilot config
  `88452dd3…` and, once authorized, opens only `training_enabled`. The scope is 90 units
  and at most 630 fits on bioserver03 (cuda), smallest dataset first.
- **Transfer rule.** Each `records.csv` holds test rows, so it is never sent as is. A
  train-only copy (test rows removed, columns unchanged) is written locally, hashed, and
  sent over ssh with SHA256SUMS. The plan is prepared on the host and pins those copies.
  For CNNProm *E. coli*, this keeps the R-175 limit: training-partition rows only, and no
  acquired RegulonDB file.
- **Retention.** Checkpoints stay on the host. Only `plan_state.json` and the
  block-score files come back. The host copy of the training rows is removed after the
  pilot unless the owner decides otherwise.
- **To authorize.** Set `training_enabled: true` and `status: authorized`, record the
  date, then make the transfer and start the run, each step logged.

## R-179 · 2026-11-14 · Final-fit pilot authorized, transferred, and started

- **Decision (project owner).** "Authorize and run." `configs/final_fit_strategy_pilot_release_v1.yaml`
  now has status `authorized` and `training_enabled: true` (SHA-256 `ca74c072…`). The
  pilot config `88452dd3…` is unchanged.
- **Transfer.** The bundle went to bioserver03 over ssh `cat`, as `pilot.tar` (SHA-256
  `2d09f209…`), and was checked there with SHA256SUMS. Its contents are `src`, `scripts`,
  `configs`, and `pyproject.toml` from commit `b587683`, the release, and three train-only
  copies of the records (test rows removed, partitions train:0 to train:4 only):
  - CDBProm *C. pneumoniae*: 646 rows, `dde9d56e…` (162 test rows not sent);
  - CNNProm *E. coli*: 3,071 rows, `053e0ba9…` (768 not sent). These are training rows
    only; no acquired RegulonDB file was sent;
  - iPro-MP 15 *P. putida*: 16,477 rows, `6e0a9c6a…` (4,121 not sent).
- **Run.** On the host, in `~/workspace/capsprom_final_fit_pilot_v1`, `prepare` wrote 90
  units. `run --release` was started with `nohup setsid` on the RTX 3060 (pid 1073208),
  with its log at `logs/run.log`. The first units completed within a minute.
- **Next.** When the run ends, bring back `plan_state.json` and the block-score files,
  apply `decide`, and log the outcome as F and R entries.

## R-180 · 2026-11-14 · R-163 point 1 approved: cluster-out transfer replaces the pooled global setting

- **Decision (project owner, 2026-11-14).** Point 1 of R-163 is approved. The global setting
  of R-149 (one model trained on the pooled training data and tested on each dataset) is
  superseded by cluster-out transfer: for each primary-scope dependency cluster C and each
  dataset D in C, pretraining on the training partitions outside C minus E(C), fine-tuning
  on train(D) with selection on D's inner folds, and one opening of test(D) after the lock.
  Zero-shot evaluation of the pretrained model on test(D) is a secondary result. No model
  output or test outcome informed the decision.
- **Contrasts.** The primary contrasts are local G3 against local G1 and transfer G3
  against transfer G1, with Holm across the two. Transfer of G1 is the declared deviation
  of R-173.
- **Notes recorded with the approval.**
  - *G2a anchor.* G2a, derived until now from the global G3 lock, is derived from the
    local G3 lock and stays out of the transfer setting.
  - *Pretraining without iPro-MP.* A predeclared sensitivity pretrains on the 13 datasets
    of eligibility manifest v4 only (minus E(C)), because about 85% of the pretraining
    positives come from one source procedure (PPD, R-118). It is added to the list of
    point 6 and fixed before any run.
- **Still open in R-163.** Points 2 to 8; R-173 adds the pretraining architecture for
  clusters that mix `cnnprom_table2` and `cnnprom_usual` datasets (point 2). Points 2 and 3
  are to be decided after the final-fit strategy pilot (R-174 to R-179), so that local
  training and fine-tuning use the same final-fit rule.
- **State.** No contract, spec, state, run, or gate changed. The documents listed in R-163
  (model group selection protocol, CNNProm baseline spec, exclusion v2, negative control
  protocol, training-contract successor) are updated when R-163 is complete, each with its
  own version and log entry.

## R-181 · 2026-11-14 · R-163 point 4: pretraining donors and targets

- **Decision (project owner, 2026-11-14).** All 36 eligible datasets of eligibility
  manifest v5 are pretraining donors. When cluster C is evaluated, the pretraining pool is
  the training partitions of every eligible dataset outside C, minus E(C). Test partitions
  never enter. No model output or test outcome informed the decision.
- **Targets.** In the primary analysis the fine-tuning and test targets are the 30
  primary-scope datasets (the 13 of manifest v4 and the 17 primary iPro-MP collections),
  in 24 clusters. The 6 sensitivity collections are targets only in the predeclared
  sensitivity (B2, R-120).
- **Why.** The 6 left the primary analysis because each shares a cluster with a v4
  dataset, a question of the inference unit, not of data quality. As donors they add no
  leakage: when their own cluster is evaluated they leave with it, and otherwise E(C)
  removes their neighbours of C. As targets they need no extra pretraining, because their
  clusters are among the 24 and they reuse that cluster's pretrained model.
- **Scope note.** Donors still enter in their `recon` identities with `genomic_gc_matched`
  negatives (R-163, negatives for pretraining). The sensitivity of R-180 (pretraining on the
  13 v4 datasets only) restricts the donors, not the targets.
- **State.** No contract, spec, state, run, or gate changed. R-163 points 2, 3, 5, 6, 7,
  and 8 remain open.

## R-182 · 2026-11-14 · R-163 point 5: exclusion v2 for pretraining pools and the residual test-dependence audit

- **Decision (project owner, 2026-11-14).** Both parts of point 5 are adopted as proposed.
  No model output or test outcome informed the decision.
- **5a. Exclusion E(C) (leakage barrier).** The successor of the R-100 exclusion (v2)
  defines the pretraining pools. E(C) is every donor record, of either label, linked to any
  record of cluster C, train or test, in both identities of C: `orig-common-v1` (fine-tuning
  and the main test) and `recon` (zero-shot, if point 8 is approved). Edges and thresholds
  stay those of R-100: exact and reverse-complement identity, Hamming ≤ ⌊0.20 × L⌋ on either
  strand, and MMseqs2 identity and coverage ≥ 0.80 on both strands. The pooled search covers
  the donors' `recon` records and both identities of every target.
- **5b. Residual test dependence (inference unit).** A separate audit, fixed before it runs
  and before any test result (R-100 §6), measures:
  - cross-cluster neighbour pairs between test(D) and test(D′) for every pair of datasets in
    different clusters, by edge type and label;
  - the overlap between the pretraining pools of every pair of evaluated clusters.
  Decision rule (ii): the primary analysis is unchanged. A predeclared sensitivity
  recomputes the test metrics of each dataset without its test records that have a
  neighbour in the test partition of another cluster, and repeats the cross-cluster
  aggregation. No model is retrained; only test records are filtered. Rule (c) of R-157 is
  supported if the conclusion does not change; any change is reported, not used to select.
- **Rejected.** A descriptive-only audit (independence would stay an assumption) and
  merging clusters above a threshold (it reopens rule (c), and F-184 shows it chains most
  datasets into one cluster).
- **State.** No contract, spec, state, run, or gate changed. The v2 spec and contract are
  written when R-163 is complete. Points 2, 3, 6, 7, and 8 remain open.

## R-183 · 2026-11-14 · R-163 point 6: predeclared sensitivities in two tiers

- **Decision (project owner, 2026-11-14).** The sensitivities of the transfer design are
  fixed in two tiers, with paired seeds and a robustness criterion written before any run.
  No model output or test outcome informed the decision.
- **Tier 1 (threats to validity): 24 clusters, all 10 seeds, G3 and G1, transfer setting.**
  - Pretraining without iPro-MP: donors are the 13 datasets of eligibility manifest v4
    only, minus E(C) (R-180).
  - Pretraining and fine-tuning on positives with a verified TSS, in the datasets and
    statuses fixed in R-170.
  - Test records with a neighbour in the test partition of another cluster removed
    (R-182, rule ii); no retraining.
- **Tier 2 (parameter and taxonomy checks): 24 clusters, seeds 42 to 44, G3 and G1,
  transfer setting.**
  - Looser exclusion thresholds (a1) and (a2) of R-100.
  - Pretraining without *H. volcanii*; the archaeon's own results are read separately.
  - Leaving out only D instead of its cluster, in the clusters with more than one dataset.
  - *Pool-change rule.* Before any training, the change of each pretraining pool is
    computed. A cluster is retrained only if its pool changes by more than 1% of its
    records; otherwise the primary result is reused and the change is reported. The
    change is reported for every cluster, retrained or not.
- **Removed.** Whole-cluster exclusion (b) of R-100, which the cluster-out design already
  is.
- **Seeds.** Tier 2 uses seeds 42 to 44 of the primary analysis, so each sensitivity is
  compared with the primary seed by seed. Each seed runs the whole pipeline (pretraining and
  fine-tuning), so pretraining variance enters the seed-to-seed variation (also binding for
  point 2). The seed count of a tier is fixed here and does not depend on any result;
  escalating seeds after a result was considered and rejected as adaptive.
- **Robustness criterion.** A primary conclusion is robust to a sensitivity when (1) the
  median over clusters of the paired difference keeps its sign and (2) the primary point
  estimate lies within the sensitivity's 95% cluster bootstrap interval. It applies to
  local G3 against local G1, transfer G3 against transfer G1, and transfer against local.
- **Inference.** Sensitivities have no confirmatory p-value, do not enter the Holm family,
  and select nothing. They are reported beside the primary results.
- **Cost note.** Tier 1 adds about 1.1 times the primary transfer cost (the iPro-MP-free
  pools are about a tenth of the full pools); tier 2 is bounded by 3 seeds and the
  pool-change rule.
- **State.** No contract, spec, state, run, or gate changed. Points 2, 3, 7, and 8 remain
  open; points 2 and 3 wait for the final-fit strategy pilot (R-174 to R-179).

## R-184 · 2026-11-14 · R-163 point 7: TSS anchor on the declared index, no re-centring

- **Decision (project owner, 2026-11-14).** Every window, in the `orig-common-v1` and in the
  `recon` identities, is anchored on the mapped coordinate and the declared TSS index of its
  source. Windows are not re-centred on a map TSS. No model output or test outcome informed
  the decision.
- **Correction to R-163.** Point 7 of R-163 says the protocol asks for an independently
  verified TSS per positive. It does not: `specs/sequence_window_policy.md` accepts a native
  window or a crop around a `declared` or `verified` index and forbids only an undocumented
  index. R-163 is not edited; this entry records the correction.
- **Evidence (E9 v4, F-189).** The 7 CDBProm datasets with a map are 99.9–100% verified at
  offset 0, so index 500 is the TSS there; iPro-MP 01 is 99.9% verified; iPro-MP 02–07, 10,
  11, 14, 16–21 and CNNProm *E. coli* are 91.8–100% verified against the PPD source study or
  RegulonDB; iPro-MP 09 reaches 72.9% and iPro-MP 08 25.8%; 10 datasets have no map and stay
  `declared`.
- **Why no re-centring.** Fine-tuning and the main test use the `orig-common-v1` windows at
  the declared index; re-centring only the pretraining windows would add a systematic 1-nt
  mismatch in some datasets. The uniform offsets of F-192 (all *S. flexneri* positives at +1,
  about a quarter of iPro-MP *E. coli*) lie within the ±1 nt tolerance and most likely
  reflect a map coordinate convention, as in F-190. The TSS margin of the
  `genomic_gc_matched` controls is computed from the declared coordinate; a 1-nt offset does
  not change it in practice.
- **Reporting.** Per-record E9 statuses stay as evidence, and the offset distribution is
  reported per dataset. iPro-MP 08 and the 10 datasets without a map stay in the primary
  analysis with a declared anchor and leave only the verified-TSS sensitivity (R-170, tier 1
  of R-183). No label changes.
- **State.** No contract, spec, state, run, or gate changed. Points 2, 3, and 8 remain open.

## R-185 · 2026-11-14 · R-163 point 8: zero-shot test negatives

- **Decision (project owner, 2026-11-14).** Zero-shot evaluation of the pretrained model is
  reported on two test sets of each target D, separately. No model output or test outcome
  informed the decision.
  - *Secondary result:* test(D) in the `recon` identity, with `genomic_gc_matched` controls,
    the negative definition of pretraining (cross-organism generalization).
  - *Sensitivity:* test(D) in the `orig-common-v1` identity, with the source negatives (shift
    of the negative definition).
- **Shared positives.** The `recon` test(D) holds exactly the positives of the
  `orig-common-v1` test(D): `recon` builds inherit the partition of each positive, and each
  control sits in its positive's partition. If a control is homology-linked to a record of
  another partition, it is replaced by the next candidate of its own candidate set (same
  assembly and strand policy, outside the TSS margin, within the GC caliper), in a seeded
  deterministic order, subject to the same check; the replacement is recorded in the ledger.
  If no candidate passes, the pair leaves the `recon` test with reason
  `no_partition_safe_control`. The comparison between the two zero-shot evaluations uses
  only positives with a valid pair in both, and the excluded positives are reported per
  dataset. No label changes; the main `orig-common-v1` test(D) is unchanged.
- **Metric.** `recon` tests are 1:1 by construction and source tests are not (about 1:2 in
  iPro-MP), so MCC mixes the negative definition with class balance. AUROC is reported
  beside MCC in every comparison across identities.
- **State.** No contract, spec, state, run, or gate changed. Points 2 and 3 remain open and
  wait for the final-fit strategy pilot (R-174 to R-179).

## R-186 · 2026-11-14 · R-163 point 2a: pretraining architecture follows each target's lock

- **Decision (project owner, 2026-11-14).** Pretraining runs once per target dataset D,
  with the architecture and hyperparameters of D's locked local configuration: the local
  G3 lock of D for CapsProm, and D's published CNNProm entry for G1 (`cnnprom_table2` where
  the article gives one, otherwise `cnnprom_usual`, by C1). The pretraining pool is still
  the training partitions outside D's cluster C, minus E(C) (R-181, R-182). No model output
  or test outcome informed the decision.
- **Why.** Fine-tuning starts from the pretrained weights, so the pretraining architecture
  must equal D's. Local locks are per dataset and may differ inside a cluster, so one
  pretraining per cluster cannot serve every target.
- **Deduplication.** Targets of one cluster whose locked configurations have the same hash
  share one pretraining per seed.
- **R-173 closed.** In clusters that mix `cnnprom_table2` and `cnnprom_usual` datasets
  (`enteric-cross-source`, `bacillus-cross-source`), each G1 target is pretrained with its
  own published architecture; no extra rule is needed.
- **Cost.** At most 30 pretrainings per seed and model group in the primary analysis
  instead of 24, and at most 6 more for the sensitivity targets.
- **Rejected.** One architecture per cluster (an arbitrary rule over which lock wins, and a
  mismatch with some targets' local locks) and a separate search per pretraining pool (24
  times the search cost and an asymmetry with G1, which is not searched).
- **Limitation.** The local lock is selected on train(D), and a pretraining pool is about
  ten times larger, so the configuration may underfit the pool. It applies to G3 and to the
  fixed G1 alike and is declared.
- **Still open.** Point 2b (epoch selection and final-fit rule for pretraining) and point 3
  (fine-tuning protocol), after the final-fit strategy pilot (R-174 to R-179).
- **State.** No contract, spec, state, run, or gate changed.

## R-187 · 2026-11-14 · Cross-dataset neighbour exclusion v2 (design draft)

- **Status.** Design draft, requested by the owner. Nothing ran: no search, build, ledger,
  or training, and no test file was opened. No existing contract changed; v1 (R-100) stays
  as written and is superseded once v2 is approved.
- **Files.** `specs/cross_dataset_neighbor_exclusion_v2.md` and
  `configs/cross_dataset_neighbor_exclusion_v2.yaml` (SHA-256 `d3766e20…`;
  `draft_execution_blocked`, every gate false, no state). Test
  `tests/test_cross_dataset_exclusion_v2_contract.py` checks the input hashes, the 36
  datasets and their v5 clusters, the 30 primary targets in 24 clusters, and closed gates.
- **Content.** It applies R-180 to R-186:
  - the unit left out is the target's dependency cluster C;
  - E(C) holds the records of datasets outside C linked to any record of C, train or test,
    in both identities (`orig-common-v1`, `recon`), with the v1 edges and thresholds;
  - pool(C) is the `recon` train partitions of the 36 donors outside C minus E(C), with
    `genomic_gc_matched` negatives only, and is shared by every target of C;
  - shared source pools are subsumed by leaving the cluster out, with no cross-cluster
    pair declared;
  - pretraining selects on inner folds of pool(C) only;
  - the residual test-dependence audit uses rule (ii);
  - the two sensitivity tiers of R-183, with the pool-change rule and the robustness
    criterion; sensitivity (b) of v1 is removed, since it is the primary design.
- **Dependencies found.** The 36 `recon` builds do not exist yet. `specs/negative_control_protocol.md`
  still asks for one control per independently verified TSS, which R-184 replaced by the
  declared index; it needs a successor before any `recon` build. The interface of
  `src/capsprom/data/cross_dataset_exclusion.py` is per dataset and one identity; it needs
  a cluster-level exclusion set, identity namespacing, and the residual audit tables,
  after approval.
- **Open (owner).** Approval of the design; no shared-source pair across clusters; the
  pretraining inner-fold construction; R-163 point 2b after the final-fit pilot; the
  negative-control protocol successor and the `recon` builds; and the search, ledger, and
  audit runs, each authorized separately.

## R-188 · 2026-11-14 · Cross-dataset neighbour exclusion v2 approved

- **Decision (project owner, 2026-11-14).** The design of R-187 is approved as written. No
  model output or test outcome informed the decision.
- **Change.** `configs/cross_dataset_neighbor_exclusion_v2.yaml` now has status
  `design_approved_execution_blocked`, `approved_on` 2026-11-14, `approved_by` project_owner,
  `approval_log` R-188, and gate `design_approved: true` (SHA-256 `18475055…`; the draft was
  `d3766e20…`). The gate records the approval only and enables nothing. The spec status
  line now names this approval. No rule, threshold, scope, or sensitivity changed. v2 now
  supersedes v1 (R-100), which stays unchanged.
- **Still closed.** Every other gate: shared-source pairs, pretraining fold construction,
  epoch and final-fit rule, negative-control protocol successor, `recon` builds, interface
  fixture, search, ledger, residual audit, pretraining, and test evaluation. Each needs its
  own owner authorization. The contract has no state, so a change before execution still
  needs a new log entry and, once it has state, a new version.
- **Next, each authorized separately.** R-163 point 2b and point 3 after the final-fit pilot;
  the successor of `specs/negative_control_protocol.md` (declared TSS anchor, R-184); the 36
  `recon` builds; the cluster-level interface in `src/capsprom/data/cross_dataset_exclusion.py`.

## R-189 · 2026-11-14 · Final-fit pilot outcome: A primary, C as a predeclared sensitivity

- **Results.** The pilot finished on bioserver03 (90 units, 720 jobs, no error). Only
  `plan_state.json` and the 90 `block_scores.csv` files came back, checksum-verified, to
  `outputs/remote_snapshots/final_fit_strategy_pilot_v1/` (ignored path, not committed).
  `scripts/run_final_fit_pilot.py decide` gives **A** (F-193). A descriptive group bootstrap
  and per-seed reading are in F-194. No test row was read.
- **Decision (project owner, 2026-11-14).** The predeclared rule stands.
  - *Primary final fit:* A, the refit on all training rows for the lower-median inner-fold
    best epoch, as in the current contract (`fixed_selected_epoch_on_all_training_rows`).
    It applies alike to the local setting and to fine-tuning (R-180, symmetry).
  - *Predeclared sensitivity:* C, the mean positive score of the inner-fold best
    checkpoints, reported beside A wherever a model is fitted on D (local and fine-tuning),
    and for zero-shot from the pretraining inner-fold checkpoints. It needs no extra
    training. It is read with the robustness criterion of R-183, has no confirmatory
    p-value, does not enter the Holm family, and selects nothing.
  - *Rejected:* B (never superior); an ensemble of A with the fold models (a new strategy
    the pilot did not test; choosing it after these data would be post-hoc selection); any
    estimator that combines A and C (averaging or picking the better), because A and C share
    data and fold models and are strongly correlated; co-primary A and C, which would double
    the Holm family for little new information; adopting C as a deviation; a second pilot
    to retest the SD clause.
- **Why not C despite F-194.** The rule was fixed before execution, and C fails it. The
  interval reading agrees for CNNProm *E. coli*, so the outcome does not rest on the SD
  clause alone. C's stability where A is fragile is kept as a sensitivity instead.
- **Effect.** The final-fit part of R-163 points 2b and 3 is set to A, with C as
  sensitivity. The remaining parts stay open: the pretraining epoch budget, and for
  fine-tuning the trained layers, learning rate, and epoch budget. The successor training
  contract under protocol v6 carries A and the C sensitivity.
- **Retention.** Checkpoints stay on bioserver03. The host copy of the train-only records
  is removed after the pilot unless the owner decides otherwise (R-178); not yet done.
- **State.** No contract, spec, gate, or run changed. The pilot release
  (`configs/final_fit_strategy_pilot_release_v1.yaml`) and R-178 and R-179 belong to the
  pilot stream and are still uncommitted.

## R-190 · 2026-11-14 · Final-fit pilot: host copy of the training rows removed

- **Decision (project owner, 2026-11-14).** Remove the host copy of the pilot's training
  rows, as R-178 planned.
- **Removed on bioserver03** (`~/workspace/capsprom_final_fit_pilot_v1`): the three
  train-only `records.csv` copies, whose hashes matched R-179 before removal (CDBProm
  *C. pneumoniae* `dde9d56e…`, CNNProm *E. coli* `053e0ba9…`, iPro-MP 15 *P. putida*
  `6e0a9c6a…`), and the transfer bundle `pilot.tar` (`2d09f209…`), which also held them.
  No `records.csv` or tar file is left outside `outputs/`.
- **Kept on the host.** `outputs/final_fit_strategy_pilot_v1/` (about 11 GB): the plan, the
  checkpoints, and the block scores (record ids, groups, labels, and scores, no sequences),
  as R-178 states. The code copy and the release stay too. The pilot cannot be resumed on
  the host without a new transfer, which it does not need.
- **State.** No contract, run, or gate changed.

## R-191 · 2026-11-14 · Negative-control protocol v2 for the 36 prokaryotic datasets (design draft)

- **Status.** Design draft, requested by the owner. Nothing ran and no control was generated.
  No existing contract changed; version 1 stays in force outside this scope.
- **Files.** `specs/negative_control_protocol_v2.md` and `configs/negative_control_evaluation_v3.yaml`
  (SHA-256 `2872da3a…`; `draft_execution_blocked`, every gate false, no state). Test
  `tests/test_negative_control_evaluation_v3.py`.
- **Scope.** The `genomic_gc_matched` condition for the 36 prokaryotic 81-nt datasets of
  eligibility manifest v5, for the pretraining pools (R-163) and the zero-shot test panel
  (R-185) only. Local training, fine-tuning, and the main test keep the source negatives.
- **Changes from version 1.**
  - Every positive with a usable mapped locus gets a control, anchored on the declared TSS
    index (R-184); independent verification is no longer required, and the E9 v4 status is
    recorded per record for the R-170 sensitivity.
  - Construction rules are those of the *E. coli* pilot (R-064 to R-067): same assembly and
    replicon, same strand, 100-nt margin on both strands around every positive locus on the
    assembly and every TSS of the E9 v4 maps (the RegulonDB union for *E. coli*), no overlap
    with native negatives or other controls, no identity with any active 81-nt positive,
    nearest GC first within 4 bases. Proposed sampling seed `20261114` and identity
    `<dataset_id>.recon-genomic-v3`.
  - Partitions are inherited from the `orig-common-v1` positive; a control linked across
    partitions is replaced from its own candidate set (R-185) instead of dropping the pair
    as the pilot did; zero cross-partition edges are required.
  - The execution gates are rewritten for this scope: approval, a capacity inventory without
    generation, the RegulonDB decision, a fixture-tested builder, the authorized build, an
    independent audit, and an eligibility manifest successor for the `recon` identities.
- **RegulonDB.** CNNProm *E. coli* and iPro-MP 10 need the RegulonDB union for their margin,
  so their builds are local unless the owner decides otherwise.
- **Open (owner).** Approval of the protocol, the seed, and the identity name; the RegulonDB
  decision.

## R-192 · 2026-11-14 · Recon capacity inventory (protocol v2, gate 2)

- **Authorization (owner, 2026-11-14).** "Proceed to the capacity inventory, together with
  the RegulonDB decision; cheap, and without generating any control."
- **Run.** `configs/recon_capacity_inventory_v1.yaml` with `scripts/inventory_recon_capacity.py`
  and `src/capsprom/data/recon_capacity.py` (fixture tests in `tests/test_recon_capacity.py`).
  Per-dataset inputs come from the E9 v4 config (`21200884…`): canonical tables, mapping
  loci, pinned assemblies, and TSS maps. It ran on this machine for all 36 datasets,
  because two need the RegulonDB union and the run is cheap. It read no build, partition,
  or model output and generated no control. Outputs: 36 JSON files (concatenated
  `50b896e4…`), code at `187cf81` plus the new uncommitted files.
- **Result (F-195).** Capacity does not block any dataset. 122,259 single-locus positives
  can be served, 1 *H. volcanii* positive has no window within the caliper, and 1,880
  positives leave `recon` by rule (1,391 multi-locus, 489 without a locus). Five iPro-MP
  datasets have fewer than 5 disjoint slots per positive, so competition will raise GC
  distances there; the builder counts real failures.
- **Multi-locus positives.** iPro-MP records carry no source coordinate, so the pilot's
  resolution rule cannot single out a locus; all 1,391 leave `recon` with reason
  `multiple_loci_unresolved` and stay in their native identity.
- **RegulonDB, options for the owner.**
  - (a) Build CNNProm *E. coli* and iPro-MP 10 on this machine, then send their `recon`
    panels (genome windows of the NCBI assembly, no acquired file) to bioserver03 as
    training and test panels, as R-085, R-152, and R-172 did for panels that used the
    exclusion set. Proposed.
  - (b) Build them on this machine and keep their panels local; pretraining that uses them
    as donors would then run here.
  - (c) Send the exclusion intervals to the host: rejected, because the intervals encode
    the RegulonDB TSS coordinates (rule 3 of `docs/regulondb_license_compliance.md`).
- **State.** No control, build, contract state, or gate changed beyond the inventory gate.

## R-193 · 2026-11-14 · Recon genomic build v1: config draft and fixture-tested builder

- **Request (owner, 2026-11-14).** "The prokaryotic recon build configuration, with fixture
  tests." Nothing ran on real data and no control was generated.
- **Builder.** `src/capsprom/data/recon_build.py` (`build_pairs`, `pair_rows`), fixture
  tests in `tests/test_recon_build.py`. Each single-locus positive whose locus window equals
  its `orig-common-v1` record gets one control from its replicon and strand, nearest GC
  first within the caliper, outside the margin and the blocked intervals, with seeded tie
  order. The control inherits the positive's group and partition. Cross-partition edges,
  from an edge function the caller supplies, ban that control start for its positive, and
  selection repeats until no edge crosses (R-185). A positive left without a candidate
  leaves with `no_admissible_control` or `no_partition_safe_control`. Labels never change.
  `select_nearest_gc_controls` in `ecoli_genomic_pilot.py` gains an optional `banned`
  argument; its behaviour without it is unchanged.
- **Config.** `configs/recon_genomic_build_v1.yaml` (`draft_execution_blocked`,
  `construction_enabled: false`). It pins protocol v3 config, the E9 v4 per-dataset
  sources, the inventory config, builds v3 and v6, and homology grouping v2, lists the 36
  datasets with their `recon-genomic-v3` identity and host class, and names what is still
  to implement before any run: the real-data entry point (input pinning, edge composition
  from homology grouping v2, outputs, per-dataset atomic state) and the independent audit.
  Test `tests/test_recon_genomic_build_config.py`.
- **Open (owner).** Approval of protocol v2 (seed `20261114`, identity name), the RegulonDB
  option of R-192, and the inventory review; then the entry point and a run authorization.

## R-194 · 2026-11-14 · Protocol v2: multi-locus positives resolved within a replicon

- **Decision (project owner, 2026-11-14).** Amend the draft of negative-control protocol v2
  before approval (F-196). A multi-locus positive whose copies all lie on one replicon is
  resolved to the lowest start, then the + strand (`multiple_resolved_same_replicon`) and is
  left out of positional analyses; one whose copies span replicons leaves `recon` with
  `multiple_loci_cross_replicon`. High-copy records (5 or more loci) are kept, because
  homology grouping joins identical copies. Every locus stays in the exclusion set. No
  model output or test outcome informed the decision.
- **Effect.** 1,099 of the 1,391 multi-locus positives enter `recon` instead of leaving it;
  292 still leave.
- **Changes.** `specs/negative_control_protocol_v2.md` §2; `configs/negative_control_evaluation_v3.yaml`
  (now `7e7d6d00…`, was `2872da3a…`); `configs/recon_genomic_build_v1.yaml` (repinned, now
  `7f3c254f…`); `resolve_loci` in `src/capsprom/data/recon_build.py` with a fixture test. Both
  configs stay drafts with every gate closed.

## R-195 · 2026-11-14 · TSS map convention check before any positive-window correction

- **Request (owner, 2026-11-14).** Check whether the E9 offsets of the positives are real
  before deciding whether to correct the window of `recon` positives. Nothing was built and
  no record was read; only maps and assemblies.
- **Method.** `scripts/check_tss_map_convention.py` reads every E9 v4 map on its pinned
  assembly and reports the purine fraction at offsets -3..+3 of each map TSS on its strand;
  run on this machine (two RegulonDB maps, aggregates only).
- **Result (F-197).** 25 of 27 maps carry the TSS signature at their own coordinate, so
  where they give offset 0 the windows sit on the TSS. The *S. flexneri* map does not mark
  the TSS base under any one-base convention, and the *B. japonicum* map is
  strand-dependent.
- **Consequence for the correction.** No dataset has evidence of a real shift of its
  windows: the only uniform offset (*S. flexneri*, F-192) is measured against a map whose
  convention is unresolved. Re-centring there would move the windows to a position that is
  not shown to be the TSS. R-184 (no re-centring) stands; no correction is proposed.
- **Open.** Whether the *S. flexneri* and *B. japonicum* E9 statuses keep their meaning
  (their `extraction_verified` records agree with a map of unresolved convention) is an
  owner decision for the R-170 sensitivity. The window-side check (purine at index 60 of
  training positives only) would test the windows directly; not run, pending the owner.

## R-196 · 2026-11-14 · Window-side TSS check on training positives

- **Request (owner, 2026-11-14).** "Run the check." Purine fraction at offsets -10..+10 of
  index 60 in the training positives of builds v3 and v6 (partitions train:0 to train:4);
  no test row, no model output. Aggregates in `outputs/reports/tss_window_convention_train_v1.json`.
- **Result (F-198).** The declared anchor holds in 31 of 36 datasets. CNNProm *B. subtilis*
  has a uniform +1 shift. Four datasets (CDBProm *B. amyloliquefaciens*, iPro-MP 02, 15,
  16) carry no TSS signature near index 60, so their anchor is not shown to be a TSS within
  a few bases. iPro-MP 10 looks mixed.
- **Reading.** A correction is supported for CNNProm *B. subtilis* only. For the four
  datasets without a signature, re-centring has no target. R-184 is unchanged until the
  owner decides.
- **Options for the owner.** (1) Keep R-184 and add the five datasets to the reported
  anchor limitations and to the offset stratification. (2) A `recon` sensitivity that
  re-extracts CNNProm *B. subtilis* windows at index 61. (3) Exclude the four
  no-signature datasets from the R-170 verified-TSS sensitivity, whatever their E9 status.

## R-197 · 2026-11-14 · Anchor findings: options 1 and 3 of R-196

- **Decision (owner, 2026-11-14).** "Prossiga com 1 e 3, como sugerido." Option 2 (a
  re-extracted CNNProm *B. subtilis* sensitivity) is not adopted: it would correct one small
  dataset and break its match with the fine-tuning windows.
- **Option 1.** R-184 stands: no window is re-centred. Five datasets are reported as anchor
  limitations and enter the offset stratification as their own class:
  - CNNProm *B. subtilis*: uniform +1 shift (F-198);
  - CDBProm *B. amyloliquefaciens*, iPro-MP 02, iPro-MP 15, iPro-MP 16: no TSS signature
    near index 60 (F-198).
- **Option 3.** The four no-signature datasets are excluded from the R-170 verified-TSS
  sensitivity, whatever their E9 v4 status. Their records keep the status in the ledger;
  only the sensitivity filter changes. Labels, partitions, and builds are unchanged.
- **Supporting view.** Sequence logos of the training positives of the four datasets
  (`outputs/reports/tss_nosignal_logos_train_v1.png`, not committed) show no index-60 promoter;
  iPro-MP 16 carries a strong downstream motif at +1..+10, noted as a possible shortcut
  signal in its limitation.
- **Pending.** The text of the limitations and the R-170 filter enter the next version of
  the protocol and evaluation contract that read them; no contract with state is edited.

## R-198 · 2026-11-15 · RegulonDB option for the recon builds: option (a)

- **Owner decision (2026-11-15).** "Option (a)", answering the options of R-192.
- **Rule.** CNNProm *E. coli* and iPro-MP 10 are built on this machine, where the RegulonDB
  union enters the TSS margin. The exclusion intervals and every acquired file stay here
  (option (c) stays rejected). Their `recon` panels, genome windows of the NCBI assembly
  with no acquired file, may go to bioserver03 as training and test panels, extending
  R-085, R-152, and R-172. The pair and exclusion ledger stays local when it names a
  RegulonDB-derived reason or interval. Nothing is sent before the run that uses the
  panels is authorized.
- **Changes.** `specs/negative_control_protocol_v2.md` §7,
  `configs/negative_control_evaluation_v3.yaml` and `configs/recon_genomic_build_v1.yaml`
  (both drafts without state; gate `regulondb_decision_made` set true), and rule 3 of
  `docs/regulondb_license_compliance.md`.
- **Open.** Owner action 2 of the compliance document (derivative-work use of the
  controls) remains unanswered; this decision does not settle it.
- **State.** No build, control, transfer, or other gate changed.

## R-199 · 2026-11-15 · Negative-control protocol v2 approved

- **Owner decision (2026-11-15).** "Approve protocol v2." It covers the protocol as
  drafted in R-191 with:
  - the sampling seed `20261114`;
  - the identity name `<dataset_id>.recon-genomic-v3`;
  - the multi-locus rule of R-194;
  - the RegulonDB option of R-198;
  - the anchor rules of R-197, added here: the five anchor-limitation datasets form their
    own offset-stratification class, and the four without a TSS signature leave the R-170
    verified-TSS sensitivity.
- **Changes.** `specs/negative_control_protocol_v2.md` (status, §2 anchor classes and
  filter, §8 limitation, references). `configs/negative_control_evaluation_v3.yaml`
  (status `approved_execution_blocked`; `anchor_limitation_class` and
  `verified_tss_sensitivity_excludes`; gates `protocol_approved`,
  `seed_and_identity_confirmed`, `inventory_complete` (R-192) and `builder_fixture_tested`
  (R-193) set true; SHA-256 `ab701bc7…`). `configs/recon_genomic_build_v1.yaml` (gate
  `protocol_approved` true; protocol hash updated). Neither contract has a state file.
- **Still closed.** The build config's `inventory_reviewed`, `entry_point_fixture_tested`,
  and `construction_enabled`; the contract's construction, audit, eligibility successor,
  pretraining, and zero-shot gates. Next: the real-data entry point
  `scripts/build_recon_genomic_v1.py` and the independent audit.
- **State.** No control, build, transfer, or run.

## R-200 · 2026-11-15 · Recon build entry point (protocol v2, gate 4)

- **Request (owner, 2026-11-15).** "Write entry point."
- **Code.** `scripts/build_recon_genomic_v1.py` and three additions to
  `src/capsprom/data/recon_build.py`:
  - `resolve_positives`: the locus of each `orig-common-v1` positive (R-194);
  - `control_edges`: the homology grouping v2 edges (alignment, Hamming, and every-locus
    genomic overlap) among every native record and every control, keeping the edges that
    touch a control;
  - `build_dataset`: one dataset's outputs (`records.csv`, `pair_ledger.csv`,
    `exclusions.csv`, `replacement_log.csv`, `build_manifest.json`), written to a staging
    folder and moved by one rename, manifest last, never over an existing folder.

  `build_pairs` now also keeps the rejection counters per pair and a replacement log.
- **Inputs pinned per dataset.** The protocol, the E9 v4 config and per-record statuses
  (each `records.csv` against its summary JSON), the inventory config, homology grouping v2,
  the MMseqs2 binary (`b7ef6e0e…`, as builds v3 and v6), and the `orig-common-v1`
  `records.csv` and `loci.csv` against their build manifest. The exclusion set and blocked
  intervals are recomputed exactly as in the inventory (R-192). Forbidden identities are
  every positive of the 36 datasets.
- **RegulonDB (R-198).** The two E. coli datasets withhold the E9 status from
  `records.csv` (`withheld_local`) and list only `records.csv` as transferable;
  `--skip-regulondb` leaves them out on a remote host.
- **Checks.** Fixture tests in `tests/test_recon_build.py`:
  - every output written once, with its hash;
  - replacement over two rounds;
  - the exclusion reasons;
  - withheld status;
  - edge filtering;
  - refusal while gates are closed.

  A pin check over the 36 real datasets, which built nothing, found every input present
  and matching. E9 statuses cover every positive except 6 in CDBProm *H. pylori* and 1 in
  CDBProm *P. aeruginosa*, which get an empty status.
- **Config.** `configs/recon_genomic_build_v1.yaml` (SHA-256 `f96b523b…`, no state):
  - it names the entry point and the MMseqs2 pin;
  - the seed is confirmed (R-199);
  - gate `entry_point_fixture_tested` is set true.

  Still closed: `inventory_reviewed` and `construction_enabled`. The independent audit
  (gate 6) remains to be written.
- **State.** No control, build, or run.

## R-201 · 2026-11-15 · Recon independent audit (protocol v2, gate 6)

- **Request (owner, 2026-11-15).** "Write the audit."
- **Code.**
  - `src/capsprom/data/recon_audit.py` (`audit_dataset`) re-derives every rule from the
    inputs rather than trusting the builder. It counts violations of 22 checks:
    - output hashes;
    - accounting of every positive;
    - declared reasons;
    - unchanged positive rows;
    - inherited group and partition;
    - control equal to the genome window at its coordinates, in strict DNA;
    - GC distance and caliper;
    - TSS margin;
    - blocked intervals;
    - overlap between controls;
    - identity with any positive of the 36 datasets and between controls;
    - withheld E9 status for E. coli;
    - manifest counts.

    It counts the cross-partition edges from a fresh homology grouping v2 run (MMseqs2,
    Hamming, every-locus overlap). A panel passes when every count is zero.
  - `scripts/audit_recon_genomic_v1.py` writes one JSON per dataset atomically, under
    `outputs/reports/recon_genomic_audit_v1/` (not committed).
  - `scripts/build_recon_genomic_v1.py` now exposes `load_anchors`, `exclusion_inputs`, and
    `forbidden_positives`, so the builder and the audit read the same pinned inputs.
- **Test records.** Distributions are computed on training pairs only:
  - mean GC;
  - GC-distance histogram;
  - per-position base composition;
  - distance from each control to its positive.

  Test pairs are checked by rule only, as pass/fail counts, so no test content enters a
  statistic.
- **Checks.** `tests/test_recon_audit.py`:
  - a correct fixture build passes;
  - a tampered control fails the hash and genome checks;
  - a margin, identity, and cross-partition violation are each caught;
  - the withheld status is checked;
  - the script refuses while `audit_enabled` is false.
- **Configs.**
  - `configs/recon_genomic_audit_v1.yaml` (`3a2e6508…`, `draft_execution_blocked`, no
    state). Gates: `checks_fixture_tested` is true; `build_config_repinned` and
    `audit_enabled` are false. The build config's hash changes when its gates open, so the
    audit is re-pinned to the hash the builds ran under before it is enabled.
  - `configs/recon_genomic_build_v1.yaml` (`d3ef0b59…`) now points to the audit config.
- **Next.** The owner's review of the inventory (F-195, gate `inventory_reviewed`), then
  authorization of the build (`construction_enabled`).
- **State.** No control, build, or run.

## R-202 · 2026-11-15 · Recon capacity inventory reviewed

- **Owner decision (2026-11-15).** "Approve review", on the review of F-195 with the
  suggestions below.
- **Review.**
  - Capacity blocks no dataset: one *H. volcanii* positive has no window within the
    caliper, and 7 positives have no window at GC distance 0.
  - Five iPro-MP datasets are tight, with fewer than 5 disjoint slots per positive: 10, 16,
    17, 13, and 02. The *S. epidermidis* plasmid is tighter still (1.38).
  - The static count overstates the load, because it counted source positives rather than
    the filtered `orig-common-v1` positives.
  - The 1,099 same-replicon multi-locus positives of R-194 add under 3% to the load.
  - The 480 *B. cenocepacia* positives outside the declared assembly leave `recon`.
  - The 10 datasets without a map keep the F-189 limitation.
- **Rules fixed before any control exists.**
  - The caliper (4), the margin (100 nt), and the seed (`20261114`) are not relaxed after
    the build's failures are seen.
  - The build reports failures, replacements, and the GC-distance histogram separately for
    a watch list: the five tight datasets, *S. epidermidis*, and *H. volcanii*.
  - A dataset whose `recon` panel loses more than 5% of its positives (failures plus rule
    exclusions) is reported as a limitation of its zero-shot reading, not excluded. The
    comparison across identities already uses only positives paired in both (R-185).
- **Config.** `configs/recon_genomic_build_v1.yaml` (SHA-256 `29d1dc0b…`, no state). It gains
  the `inventory_review` block and opens gate `inventory_reviewed`.
  `configs/recon_genomic_audit_v1.yaml` is re-pinned to that hash.
- **Still closed.** `construction_enabled`, which needs the owner's authorization of the
  build.
- **State.** No control, build, or run.

## R-203 · 2026-11-15 · Recon build authorized (protocol v2, gate 5)

- **Owner decision (2026-11-15).** "Authorize build."
- **Fix before the run.** The alignment step now uses positional aliases
  (`recon_build.aliased_alignment_edges`), in both the builder and the audit. iPro-MP
  `record_id`s contain spaces, which MMseqs2 truncates, as in R-142. Checks:
  - a unit test;
  - a smoke run of the real binary on ids with spaces.
- **Provenance outside git.** A host copy is not a git checkout, so `git status` would
  print nothing and falsely mark the code clean. Outside git, the manifest now records
  the commit the copy was SHA-256-verified against (`CAPSPROM_CODE_COMMIT`), with
  `code_clean: null`.
- **Pre-flight, which built nothing.**
  - In all 36 datasets, every resolvable positive reproduces its anchored window
    exactly; no mismatch.
  - 7 positives have no locus (6 CDBProm *H. pylori*, 1 *P. aeruginosa*).
  - 290 positives have cross-replicon loci: *S. flexneri* 127, *B. cenocepacia* 117,
    *H. volcanii* 19, *Nostoc* 18, *S. meliloti* 9.
- **Config.**
  - `configs/recon_genomic_build_v1.yaml` (SHA-256 `c183004d…`): status
    `authorized_execution`, gate `construction_enabled` true.
  - `configs/recon_genomic_audit_v1.yaml`: re-pinned to that hash, gate
    `build_config_repinned` true. `audit_enabled` stays false until the builds finish.
- **Hosts (R-198).**
  - CNNProm *E. coli* and iPro-MP 10 build on this machine.
  - The other 34 build on bioserver03 in a new folder, `~/workspace/capsprom_recon_v3`,
    with `--skip-regulondb`.
  - The host copy holds 403 files (321 MB, SHA-256 checked on arrival): code, configs,
    canonical tables, mapping loci, genomes and maps of the 34, their E9 v4 results, and
    the 36 `orig-common-v1` builds.
  - No RegulonDB file, E. coli E9 result, or E. coli genome goes to the host.
- **State.** Runs start after this entry is committed; outputs are not committed.

## R-204 · 2026-11-15 · Recon build restarted with matrix Hamming and parallel datasets

- **Owner decision (2026-11-15).** Speed up the build with the GPU and several cores, on
  bioserver03 only ("Only bioserver03"; bioserver04 not used).
- **First run stopped.** The R-203 run (code `fa2f9f9`) was stopped at about 14:45 UTC.
  - **Done by then:** 13 of the 34 host datasets, all 11 CDBProm plus CNNProm
    *B. subtilis* and iPro-MP 01, and CNNProm *E. coli* locally.
  - **Stopped mid-dataset:** iPro-MP 02 on the host and iPro-MP 10 locally. Their staging
    folders were deleted.
  - **Cause of the slowness.** The Hamming step compared every record with every other in
    Python on one core, every round. Timed on iPro-MP 02 sequences, it took 2.5 s for
    2,666 records and 8.0 s for 5,333 (quadratic), about 17 min a round at 59k records.
  - **Finished outputs.** They were moved to `recon_genomic_v3_prev_fa2f9f9/` (host and
    local, not committed) for the comparison below.
- **Change.** `recon_build.control_hamming_edges` gives the same Hamming edges as
  `homology_grouping.hamming_edges`, restricted to pairs that touch a control, the only
  edges the build uses.
  - It computes them exactly as one-hot matrix products (`gpu_hamming`): integer match
    counts, both strands, threshold 16 of 81.
  - Controls are the query rows, so native-to-native pairs are never computed.
  - It runs on a GPU when present, else on every CPU core.
  - **Equivalence.** A fixture test compares it with the reference: planted neighbours at
    16 and 17 mismatches on both strands, a control-control pair, and an excluded
    native-native pair.
  - **Speed.** 25.5 s on this machine's CPU for 15,000 controls against 59,268 records.
- **Run.** All 36 datasets are rebuilt under one commit:
  - the 34 on bioserver03, in 4 parallel processes with disjoint dataset lists, the GPU,
    and MMseqs2 at 5 threads each;
  - the two E. coli datasets here, on the CPU path.
- **Check of equivalence on real data.** The 14 datasets built under `fa2f9f9` are
  compared by output hash with their rebuilds. Hamming edges are identical by
  construction, and selection, alignment, and overlap are unchanged, so the hashes should
  match. A mismatch stops the run for review.
- **State.** Config and gates unchanged (`configs/recon_genomic_build_v1.yaml`
  `c183004d…`).

## R-205 · 2026-11-15 · Modeling methodology draft and the parsimony rule for G3

- **Draft.** `specs/modeling_methodology.md` (design draft, modeling stream). It
  consolidates the model roster and roles, the input and architecture matrix, the
  hyperparameter-optimization rules, and the prioritized comparisons, and it lists open
  decisions M-1 to M-17. Dataset lists, identities, and partitions are inputs from the
  data stream and are not redefined. Only M-17 is decided; the rest of the draft awaits
  owner review.
- **Decision (project owner, 2026-11-15), M-17.** The capsule models should be as lean as
  possible. Two rules apply it, with one tolerance δ = 0.01 inner MCC (the margin of
  R-174):
  - *Rule A, screening analysis.* A configuration's score is the median across datasets of
    its fold-0 best inner MCC. The equivalent set holds the configurations within δ of the
    best score; the lean set is its half with the fewest parameters (at least 8
    configurations, or all if fewer). The proposed frozen space takes the range of the
    lean set on the size axes (`convolution_filters`, `primary_channels`, `primary_dim`,
    `primary_kernel`, `primary_stride`) and the range of the equivalent set on the other
    axes. The owner still approves the space (R-151).
  - *Rule B, the lock.* The locked configuration of a study is the completed five-fold
    trial with the fewest trainable parameters among those within δ of the study's best
    criterion; equal counts go to the lower trial number. This supersedes the tie rule of
    `specs/model_group_selection_protocol.md` (within 0.005 MCC).
- **Not changed.** The approved screening sample of 64 configurations
  (`configs/capsprom_g3_screening_v1.yaml`, `84d9b6fa…`) and its ranges; no parameter cap.
- **Declared consequences.** "Best CapsProm" (R-149) now means the smallest CapsProm
  within 0.01 inner MCC of the best found. Median pruning cuts by score alone, so a lean
  trial below the median at a rung cannot be locked. If the reference configuration falls
  outside the frozen space it is not enqueued as trial 0 and stays a descriptive arm.
  Whether the rule holds for the larger iPro-MP datasets is part of M-11. Every G3 against
  G1 contrast reports both parameter counts.
- **State.** Decided before any screening score, search, or test result. No model output
  informed the decision. No config, contract, state, run, or gate changed. The selection
  protocol spec is updated with its other pending changes (R-180), under its own entry.

## R-206 · 2026-11-15 · Build config v2: one-side replacement, family ban, and a cap

- **Trigger.** Under build config v1 (`c183004d…`, commit `20b091a`) the cross-partition
  replacement did not converge in four iPro-MP datasets (F-199). Host lane 0 was stopped at
  16:55 UTC on owner instruction; unfinished staging folders were removed. 19 datasets had
  finished under v1, and the 14 also built under `fa2f9f9` matched it byte for byte (R-204).
- **Owner decision (2026-11-15).** Options B, C, and the family ban ("B + C + family ban").
  Alternatives considered and not taken:
  - raising the round limit alone (unbounded cost, same exclusions in the end);
  - masking repeats globally, which would make repeats a positive-only feature and so a
    shortcut for the model.
- **Rule (spec §4 amendment).**
  - **One side.** One control per control-control edge is replaced, the smaller SHA-256 of
    `<seed>:<control id>`, blind to partition. A control linked to a native record is always
    replaced.
  - **Family ban.** A replaced start bans, for that positive, every window that shares a
    canonical 21-mer with it.
  - **Cap.** After 50 replacements a positive leaves with reason `replacement_cap_reached`.
  - **Safeguard.** The round limit is raised to 300.
  - **Fixed before the v2 build.** The cap and k were fixed before any v2 output existed.
- **Code.** `recon_build.build_pairs` gains `one_side`, `family_kmer`, and
  `max_replacements`. Their defaults reproduce v1. The new pieces are
  `replacement_targets` and `KmerIndex`, and `replacement_log.csv` gains
  `family_banned_starts`. The entry point reads the v2 rules and requires every gate the
  config lists. Five fixture tests cover:
  - partition-blind side choice;
  - family starts against a brute-force search on both strands;
  - one-side replacement;
  - the move to another family;
  - the cap.
- **Config.** `configs/recon_genomic_build_v2.yaml` supersedes v1. It has a new state path,
  `recon_genomic_v3_build_v2`; inputs, datasets, hosts, and the inventory review are
  unchanged.
- **Validation (scratch, no outputs kept).** On iPro-MP 11, v2 converged in 27 rounds
  (21 min, CPU).
  - **Pairs.** 4,342 of 4,390 positives paired.
  - **Exclusions.** 19 `multiple_loci_cross_replicon`, 28 `no_admissible_control`, 1
    `no_partition_safe_control`, and 0 `replacement_cap_reached`. That is a 1.1% loss, under
    the 5% threshold.
  - **Replacements.** 429 replacements over 322 positives, at most 5 for one positive.
  - **GC match.** GC distance was 0 for 4,271 pairs.
- **Authorization (owner, 2026-11-15, "Commit and authorize").** Build config v2 status
  `authorized_execution`, every gate true, SHA-256 `8c71f266…`. The rebuild of all 36
  datasets runs as in R-204: 34 on bioserver03 in four lanes, and the two *E. coli*
  datasets locally (R-198).
- **Audit.** `configs/recon_genomic_audit_v1.yaml` is re-pinned to build config v2;
  `audit_enabled` stays false.
- **Superseded outputs.** The v1 outputs (`recon_genomic_v3/`, host and local) are
  superseded and are not used downstream. They are deleted once v2 completes.
- **Downstream demand.** The modeling stream records DEP-8 (R-207): a training contract on
  the recon builds. The recon `records.csv` already carries the inherited `test` and
  `train:0` to `train:4` partitions, with zero edges across all six. That contract can
  read the folds instead of re-materializing them.

## R-207 · 2026-11-15 · Global configuration setting on recon: searched CapsProm and searched CNN

- **Decision (project owner, 2026-11-15), M-18.** The claim "one CapsProm architecture
  serves every organism" is evaluated with a global CapsProm configuration obtained by
  optimization on all datasets. "Global" means one configuration (architecture and
  training hyperparameters) shared by all datasets, with one model trained per dataset;
  no pooled model is trained. The search objective weights the datasets so that their
  unequal row counts do not decide the result. These evaluations use `recon` datasets
  only.
- **Decision (project owner, 2026-11-15), M-19.** The CNN side of that setting is also
  optimized: the project searches its own CNN configuration for all datasets, under the
  same protocol and budget. This restores the searched CNN group G2b of R-146 and R-147,
  which lapsed with R-149, for the global setting on `recon` only. It is the project's
  model and does not carry a `cnnprom_*` label; G1 stays the literature baseline.
- **Decision (project owner, 2026-11-15), M-19a.** The CNN study starts from enqueued
  trials that include the matched CNN of the reference CapsProm configuration, not the
  matched CNN of the global CapsProm lock. The two studies stay independent and no result
  of the capsule study enters the CNN study.
- **Design recorded.** `specs/modeling_methodology.md`, Part 3, sections "Global
  configuration on `recon`" and "Optimized global CNN on `recon`"; experiments E15 and
  E16; dependency DEP-8 (a training contract for the `recon` builds with partitions and
  inner folds per dataset), not yet requested from the data stream.
- **Still open.** M-18a to M-18f (weighting unit, score scale, pruning, budget and space,
  status and added comparisons, scope of "recon only") and M-19b to M-19e (CNN space,
  parsimony, comparator of E15, scope). The proposals in the spec are not decisions. The
  matching rule D3 (M-7) must be decided before the CNN study contract.
- **Not changed.** The primary contrasts and their comparator (R-149, R-173, R-180), the
  local and transfer settings, and the approved screening config.
- **State.** Decided before any screening score, search, or test result. No model output
  informed the decisions. No config, contract, state, run, dataset, partition, or gate
  changed.

## R-208 · 2026-11-15 · Recon build v2 complete; the independent audit is enabled

- **Build result (F-200).** All 36 datasets were built under build config v2, all under
  one config hash and one commit. Only iPro-MP 10 is above the 5% loss threshold (8.3%).
  Under R-202 it stays in the study and is reported as a zero-shot limitation.
- **Owner decision (2026-11-15, "Ligar auditoria").** `configs/recon_genomic_audit_v1.yaml`
  status `authorized_execution`, `audit_enabled` true. No audit output existed before
  this change.
- **Audit amended to the v2 rules before its first run.**
  - The reason `replacement_cap_reached` is now a declared exclusion reason.
  - A new check, `replacement_cap_exceeded`, re-counts the replacement log per positive.
    No positive may exceed the cap of the build config, and every capped exclusion must
    sit exactly at the cap.
  - `control_contig_not_in_assembly` is now reported even when it is zero, so the report
    lists every check in the config. A test pins that list to the config.
- **Execution.** The 34 host datasets are audited on bioserver03 and the two *E. coli*
  datasets locally (R-198). The cross-partition edges come from a fresh MMseqs2 run.
  Distributions are computed on training pairs only; test pairs are checked by rule only.
- **Pass rule.** Every violation count is zero. A failing dataset is reported to the owner
  before any rebuild.

## R-209 · 2026-11-15 · Build config v3: control identity across contigs; audit config v2

- **Trigger.** Audit v1 passed 35 of 36 panels; iPro-MP 17 had two identical controls on
  different replicons (F-201). The protocol rule (§3, identity with another control) was
  right; the builder enforced it per contig only.
- **Owner decision (2026-11-15, "Sim, config v3").** Fix the builder in a new build config
  and rebuild all 36 datasets, then audit again. Alternatives not taken:
  - excluding one of the two positives by hand, outside the protocol;
  - accepting the violation as a limitation, against the audit pass rule.
- **Code.** `build_pairs` gains `dataset_identity` (default off, which reproduces v2). When
  on, the controls chosen on earlier contigs of a round are forbidden on later ones. The
  entry point maps `control_identity_scope: dataset` to it. Fixture tests cover:
  - two identical replicons, where v2 picks the same window twice and v3 excludes the
    second positive with `no_admissible_control`;
  - the rule mapping, which rejects an unknown scope.
- **Configs.**
  - `configs/recon_genomic_build_v3.yaml` supersedes v2. The only rule change is
    `control_identity_scope: dataset`. The new state path is `recon_genomic_v3_build_v3`.
  - `configs/recon_genomic_audit_v2.yaml` supersedes audit v1, which now has state. It has
    the same checks, is pinned to build v3, and writes to `recon_genomic_audit_v2`.
  - Identities stay `<id>.recon-genomic-v3`.
- **Expected effect.** Single-contig datasets select exactly as under v2; multi-contig
  datasets change only where a cross-contig duplicate arose in some round. The pair
  ledgers and records of v3 are compared with v2 per dataset, and every difference is
  reported.
- **Superseded outputs.** The v2 build outputs and the audit v1 reports are superseded and
  are not used downstream. They are kept until v3 is audited.

## R-210 · 2026-11-16 · Recon build v3 complete; audit v2 passes all 36 panels

- **Result (F-202).** All 36 `recon-genomic-v3` panels of build config v3 pass audit v2.
  The gate `negative_control_evaluation_v3.independent_audit_complete` is met for build
  config v3 (`f0f2ce43…`).
- **Change against v2.** 33 panels are byte-identical; iPro-MP 03, 11, and 17 changed,
  as R-209 expected for multi-replicon genomes. Pair counts and losses are unchanged.
- **Limitation carried forward.** iPro-MP 10 (*E. coli* K-12) loses 8.3% of its positives
  to candidate exhaustion (F-195, F-200). Under R-202 it stays and is reported as a
  zero-shot limitation, with the order effect of sequential nearest-GC selection.
- **Execution.** Code was copied to bioserver03 and verified file by file by SHA-256
  against commit `5ddc61f`; the *E. coli* builds and audits ran locally only (R-198).
- **Superseded outputs.** Build v1 and v2 outputs and the audit v1 reports are not used
  downstream; their deletion waits for the owner's confirmation.
- **Downstream.** No training or evaluation gate opens here. A recon training contract
  (DEP-8, R-207) needs its own authorization.

## R-211 · 2026-11-16 · CDS-only reference for the recon panels

- **Trigger.** Three descriptive reviews of the training pairs:
  - F-203: GC is matched and composition differs only on promoter elements.
  - F-204: controls fall in coding sequence at the genome rate and positives far less, a
    gap of 16 to 74 points.
  - F-205: matching controls on CDS class does not fit in most dense iPro-MP datasets,
    with fewer than one disjoint intergenic window per intergenic positive in seven of
    them.
- **Owner decision (2026-11-16, "Referência CDS-only").** Keep the build v3 panels
  GC-matched only and handle coding status at evaluation (spec §6 amendment):
  - a CDS covariate per window;
  - a one-feature CDS logistic reference fitted on training only, reported beside every
    model with MCC and AUROC;
  - metrics on the coding and non-coding strata.
- **Alternatives not taken.**
  - **A CDS-matched rebuild of all 36 datasets** would drop many intergenic positives in
    dense iPro-MP sets and change their positive composition.
  - **A CDS-matched sensitivity build on the nine datasets with room** stays possible
    later.
- **Annotation.** `configs/reference_acquisition_v16.yaml` declares the six missing
  annotations: five RefSeq GFF3 files with published MD5 digests, and the GenBank record
  of NC_000913.2, which has no assembly GFF3.
- **Acquisition (owner permission, 2026-11-16, "Sim, baixar").**
  - **v16.** The five GFF3 files match their published MD5 digests, and their replicons
    and lengths match each assembly FASTA.
  - **NC_000913.2.** Fetched with `rettype=gb`, it came back as a CON record with no
    feature. It stays recorded in v16 and is unused.
  - **v17** (`configs/reference_acquisition_v17.yaml`) fetches it with
    `rettype=gbwithparts`. That gives 4,321 CDS, and its sequence is identical to the v11
    FASTA used by the builds.
  - **Manifests** are copied to `manifests/provenance/reference_acquisition_v16/` and
    `v17/`. All 36 datasets now have an exact annotation, and F-204 covers all of them.
- **Contracts.** No build, audit, or state changes. `negative_control_evaluation_v3.yaml` is
  pinned by the builds and stays unchanged; the recon training and evaluation contract
  (DEP-8) carries the reference when it is written.

## R-212 · 2026-11-16 · Eligibility manifest v6 drafted (protocol v2, gate 7)

- **Trigger.** The owner asked to proceed to gate 7 after the audit (R-210) and the
  descriptive reviews (R-211).
- **Draft.** `configs/dataset_eligibility_manifest_v6.yaml` supersedes v5 and keeps every v5
  identity unchanged. It adds the 36 `recon-genomic-v3` identities of build config v3 with
  decision `admitted_pretraining_and_zero_shot_only`.
  - **Permitted uses.** Pretraining in the `genomic_gc_matched` condition, and the zero-shot
    recon test panel as the secondary result of R-185.
  - **Not permitted.** Confirmatory primary analysis, replacing the source identity,
    selection on any test partition, and label changes.
  - **Reporting rules.**
    - MCC per panel, with AUROC beside it.
    - The orig-common-v1 comparison only on shared positives.
    - The GC-only and CDS-only references, with CDS strata.
    - The weak-contrast datasets reported apart.
    - The per-dataset limitations.
  - **Evidence pinned by hash.** Protocol contract, capacity inventory, build config v3 and
    its commit, audit config v2, and the digest of the 36 audit results.
  - **Per entry.** Each dataset records its build manifest and audit result hashes, its
    counts, whether a primary TSS map exists, and its limitations. Those are iPro-MP 10
    loss, weak contrast (F-203), the anchor cases (F-198, R-197), no primary map (F-189),
    and the RegulonDB host rule (R-198).
- **Gates.** `pretraining_enabled` and `zero_shot_use_enabled` stay false. Each use needs its
  own authorized contract (DEP-8). Drafted as `draft_pending_owner_approval`; approved in
  R-213.
- **Tests.** `tests/test_eligibility_manifest_v6.py` checks:
  - the pinned hashes and the dataset order against build config v3;
  - the source identities against v4 and v5, and the count arithmetic;
  - the loss-threshold limitation and the audit digest;
  - the local build and audit hashes where this machine holds them.

## R-213 · 2026-11-16 · Eligibility manifest v6 approved

- **Owner decision (2026-11-16, "Aprovar e commitar").** Manifest v6 (R-212) is approved as
  drafted: status `reviewed`, SHA-256 `d432ca78…`. Gate 7 of negative-control protocol v2 is
  met.
- **Scope of the approval.** The approval admits the 36 `recon-genomic-v3` identities for
  pretraining and the zero-shot recon test panel only, under the reporting rules and
  limitations the manifest lists.
  - **Still closed.** `pretraining_enabled` and `zero_shot_use_enabled` stay false.
  - **Nothing else changes.** No contract, state, partition, or label changes, and no
    training or evaluation run is authorized.
- **Next.** The recon training and evaluation contract (DEP-8, R-207) belongs to the modeling
  stream and needs its own authorization. It must carry the CDS-only reference (R-211) and
  the manifest's reporting rules.

## R-214 · 2026-11-16 · Cross-dataset neighbour exclusion: v2 interface, owner confirmations, contract v3

- **Interface.** `capsprom.data.cross_dataset_exclusion` gains the v2 cluster-out pieces:
  - `ClusterRecord`, with the namespace `<dataset_id>.<identity>:<record_id>`;
  - `cluster_exclusion_ledger`, which builds E(C) from every record of C, train and test,
    in both identities; edges inside one cluster are not exclusions;
  - `pretraining_pool`, which gives pool(C): recon train records of donors outside C,
    minus E(C), and refuses a ledger that excludes records of C;
  - `pool_sha256`, `residual_test_neighbours` (rule ii), and `write_cluster_ledger` with
    the contract columns.
  - `cross_dataset_edges` accepts precomputed Hamming pairs from the GPU kernel. The v1
    functions are unchanged.
  - Six fixture tests in `tests/test_cross_dataset_exclusion_v2.py` cover the interface.
- **Shared sources (§3.4, F-206).** No assembly or species crosses clusters. Three
  same-genus pairs of different species cross clusters: *S. aureus* and *S. epidermidis*,
  *P. aeruginosa* and *P. putida*, *C. glutamicum* and *C. diphtheriae*.
- **Owner decision (2026-11-16, "Confirmar ambos").**
  - **§3.4.** Confirmed with no cluster merged. The cluster rule (c) was declared before the
    link counts (R-157). The record-level exclusion removes those neighbours from each pool,
    and the rule (ii) audit measures what remains between test sets.
  - **§3.5.** The pretraining inner-fold construction is approved: 5 folds, seed 42,
    stratified by dataset and label, grouped with zero cross-fold edges.
- **Contract v3.** `configs/cross_dataset_neighbor_exclusion_v3.yaml` keeps the v2 design.
  - **Re-pinned inputs.** Eligibility manifest v6, and the recon build v3 with audit v2.
  - **Gates opened.** `shared_source_pairs_confirmed`,
    `pretraining_fold_construction_approved`, `negative_control_protocol_successor_approved`
    (R-199), `recon_builds_complete` (R-210, R-213), and `interface_fixture_validated`.
  - **Still closed.** `epoch_and_final_fit_rule_decided` (R-163 point 2b, modeling stream;
    it blocks pretraining only), and `search_enabled`, `ledger_build_enabled`,
    `residual_audit_enabled`, `pretraining_enabled`, and `test_evaluation_enabled`.
  - **Test.** `tests/test_cross_dataset_exclusion_v3_contract.py` checks the pins, the gate
    set, and that the design sections equal v2.
- **Next, each authorized separately.**
  1. A runner for the pooled search over both identities of the 36 datasets: MMseqs2 plus
     the GPU Hamming kernel, on bioserver03.
  2. The search itself.
  3. The ledger.
  4. The residual audit.

## R-215 · 2026-11-16 · Pooled neighbour search runner (exclusion contract v3)

- **Owner request (2026-11-16, "Sim, escrever").** Write the runner of the pooled search,
  code and tests only, without running it.
- **Code.**
  - **`capsprom.data.neighbor_search`.** `run_pooled_search` runs or resumes three steps
    and persists its state atomically after each:
    1. one MMseqs2 search on positional aliases, with the hit table hashed;
    2. the GPU Hamming kernel, one hashed file per row block;
    3. the cross-dataset edge table, which holds identifiers and measurements only.

    The state is bound to the SHA-256 of the ordered record identifiers and sequences.
    `read_edges` reads the table back for the ledger step.
  - **`scripts/run_cross_dataset_neighbor_search.py`.** It refuses to run while
    `search_enabled` is false. It checks each build manifest against its eligibility
    manifest entry (v6 for recon; v5 and v4 for orig-common-v1) and each `records.csv`
    against its build manifest. It also checks the pinned MMseqs2 binary.
- **Contract v3.** A `runner` section is added: script, module, output directory,
  resumable steps, and the R-198 rule for the two *E. coli* recon panels. It was added
  before any state existed; no design section changes.
- **Tests (`tests/test_neighbor_search.py`).**
  - The pooled run equals the direct edge computation.
  - Resuming after a stop in the Hamming step gives the same edge table with no new
    alignment.
  - The state refuses another record set or a changed hit table, and records are read only
    when their hash matches.
  - All 36 datasets have pinned build manifests in both identities, and the script refuses
    while the gate is closed.
- **Local preflight (no search).** The 36 orig-common-v1 inputs match their pins: 357,245
  records, as in F-183, all 81 nt and strict DNA. The two local *E. coli* recon inputs also
  match. bioserver03 holds builds v3, v6, and the recon build v3, and an RTX 3060 with
  12 GB.
- **Gates.** `search_enabled`, `ledger_build_enabled`, and `residual_audit_enabled` stay
  false. Running the search needs the owner's authorization, which would also allow the
  two *E. coli* recon `records.csv` to go to bioserver03 (R-198).

## R-216 · 2026-11-16 · Pooled neighbour search authorized

- **Owner decision (2026-11-16, "Commitar e autorizar").** The pooled search of exclusion
  contract v3 is authorized: `search_enabled` is true.
  - **Still closed.** The ledger, residual audit, pretraining, and test gates.
  - **Still open.** The epoch and final-fit rule (R-163 point 2b).
- **R-198 transfer.** Under this authorization the two *E. coli* recon `records.csv` files
  go to bioserver03, and nothing else from their build folders. Their E9 status is already
  withheld. The build manifests, pair ledgers, exclusions, and replacement logs stay local.
  The contract pins these two `records.csv` by SHA-256 (`runner.local_only_recon_records_sha256`),
  and the runner checks them against those pins on the host. A test checks the pins against
  the local build manifests.
- **Host.** bioserver03: MMseqs2 `b7ef6e0e…` on the CPU cores, and the Hamming kernel on the
  RTX 3060. The code is copied from the commit and verified file by file by SHA-256, as in
  R-204.

## R-217 · 2026-11-16 · Pooled neighbour search executed (exclusion contract v3)

- **Run.** bioserver03, `~/workspace/capsprom_recon_v3`, 20:03:55 to 20:09:02 UTC, exit 0.
  - The code was copied from commit `49eed22` and verified file by file by SHA-256 (467
    files).
  - The two *E. coli* recon `records.csv` files were sent alone (R-216) and checked by the
    runner against their contract pins.
  - Every build manifest and `records.csv` passed its pin.
  - Resources: MMseqs2 with 16 threads and Hamming on the RTX 3060; peak memory 3.5 GB.
- **Result (F-207).**
  - **Scale.** 600,361 records and 110,038 cross-dataset edges.
  - **Across clusters.** 7,471 edges, touching 5,278 orig-common-v1 and 2,118 recon
    records.
  - **Within a cluster.** The rest; those records leave with their cluster.
- **Outputs.**
  - **On the host, not committed.** The edge table, the hit table, and the Hamming blocks,
    under `outputs/reports/cross_dataset_neighbor_exclusion_v3/search/`.
  - **Committed state copy.** In `manifests/provenance/cross_dataset_neighbor_exclusion_v3_search/`.
    Its MMseqs2 binary path is replaced by a marker; the original host file is
    `4dc3f2ec…`.
- **Provenance gap and fix.** The host copy is not a git checkout, so the state recorded
  `code_commit: null`. The run log and `CODE_COMMIT` on the host name `49eed22`. The runner
  now falls back to `CAPSPROM_CODE_COMMIT`, as the recon builder does.
- **Next, authorized separately.**
  - The ledger (`ledger_build_enabled`): E(C) for the 24 primary clusters and pool(C).
  - The residual test-dependence audit (`residual_audit_enabled`).

## R-218 · 2026-11-16 · Ledger step of exclusion contract v3 added and authorized

- **Decision (project owner, 2026-11-16).** The ledger step runs: E(C) and pool(C) for the 24
  primary clusters, with all 36 datasets as donors (R-181). The residual audit, pretraining,
  and test evaluation stay closed.
- **Release, not a contract edit.** Contract v3 already has a search state bound to its hash
  `bde9d1a5…` (R-217). The single gate opens in
  `configs/cross_dataset_neighbor_exclusion_v3_ledger_release_v1.yaml`, which pins the
  contract, the search state (`4dc3f2ec…`), the edge table (`27ff50ec…`), and the records
  digest (`da86ffcc…`). It adds no rule.
- **Code.** `capsprom.data.neighbor_search.build_cluster_ledger` and
  `scripts/build_cross_dataset_exclusion_ledger.py`. The record loader moved from the search
  script to the module without change, so both steps read records with the same code. The
  script refuses to run unless the records match the search digest.
- **Outputs.** `ledger.csv`, `pools/<cluster>.txt`, and `ledger_state.json` (hashes and counts),
  on the host. Only a copy of the state is committed.
- **Diagnostic, reported not acted on.** Per cluster, the excluded `orig-common-v1` positives
  whose `recon` copy stays in the pool (`orig_positive_excluded_recon_twin_pooled`). The rule
  is the contract's; a twin-exclusion sensitivity would be declared before any training.

## R-219 · 2026-11-16 · Exclusion ledger built (contract v3, release v1)

- **Run.** bioserver03, `~/workspace/capsprom_recon_v3`, 00:59:55 to 01:00:13 UTC on
  2026-11-17, exit 0, 18 s, peak memory 0.8 GB.
  - Code from commit `e029465`, copied as a `git archive` and verified file by file by
    SHA-256 (851 files).
  - The records matched the search digest `da86ffcc…`, and the edge table and search state
    matched their release pins.
- **First attempt refused (00:59:10 UTC).** The first archive was written with CRLF line ends
  (`core.autocrlf`), so the contract hash differed and the script stopped at the pin check
  before reading any record. The archive was rebuilt with `core.autocrlf=false`, and no file
  on the host keeps a CR.
- **Result (F-208).**
  - **Ledger.** 14,942 rows (`0cba9053…`).
  - **Pools.** Each pool(C) loses at most 0.23% of its eligible records.
  - **Composition.** iPro-MP records are 84 to 88% of every pool.
  - **Twin diagnostic.** 0 in every cluster.
- **Outputs.**
  - **On the host, not committed.** `ledger.csv` and `pools/<cluster>.txt`, under
    `outputs/reports/cross_dataset_neighbor_exclusion_v3/ledger/`.
  - **Committed state copy.** `ledger_state.json` (`79764d3c…`) in
    `manifests/provenance/cross_dataset_neighbor_exclusion_v3_ledger/`.
- **Reading.**
  - **Leakage barrier.** The barrier removes little because cross-cluster links are rare
    (F-207). The expected bias stays conservative.
  - **Pool composition.** iPro-MP dominates every pool. The predeclared tier-1 sensitivity
    `no_ipro_mp_donors` (R-180) is the check on that composition.
- **Still closed.**
  - The residual test-dependence audit.
  - Pretraining, which also waits on R-163 point 2b.
  - Test evaluation.

## R-220 · 2026-11-16 · Residual test-dependence audit added and authorized (exclusion contract v3)

- **Decision (project owner, 2026-11-16).** The residual audit of spec section 6 runs, with
  decision rule (ii) as fixed in R-182, before any test result exists. Pretraining and test
  evaluation stay closed.
- **Release.** `configs/cross_dataset_neighbor_exclusion_v3_residual_audit_release_v1.yaml`
  opens the single gate `residual_audit_enabled`. It pins the contract, the search state,
  the edge table, the records digest, and the ledger state (`79764d3c…`, R-219). It adds no
  rule.
- **Code.** `capsprom.data.neighbor_search.residual_dependence_audit` and `read_pools`, and
  `scripts/run_cross_dataset_residual_audit.py`. Every pool file is checked against its hash
  in the ledger state.
- **Reports.**
  - `test_pairs.csv`: cross-cluster test-to-test neighbour pairs by dataset pair, identity,
    edge types, and the two labels.
  - `test_removal.csv`: test records, and those that rule (ii) drops, by dataset, identity,
    and label.
  - `pool_overlap.csv`: pool overlap for the 276 pairs of the 24 clusters.
- **Identities.** `orig-common-v1` (the main test) and `recon` (zero-shot).
- **What it reads.** Identifiers, partitions, labels, and edges. No prediction or test metric
  exists, and nothing is used for selection.
- **Outputs.**
  - The removal lists hold record ids and stay on the host.
  - The count tables and the state are committed as copies.
- **Reading fixed before the run.**
  - **Pool overlap.** It is expected to be high by construction, since every pool takes all
    donors outside its cluster. It reports dependence between the cluster estimates on the
    pretraining side, which the cluster bootstrap accounts for. It does not show a fault of
    the exclusion.
  - **Removal by label.** It is reported because a label-skewed removal changes the test
    class balance, which affects AP more than AUROC.

## R-221 · 2026-11-16 · Residual test-dependence audit executed (exclusion contract v3)

- **Run.** bioserver03, 01:15:44 to 01:16:07 UTC on 2026-11-17, exit 0, 23 s.
  - Code from commit `f6b430f`, copied as an LF `git archive` and verified file by file (855
    files).
  - Every pin matched: the records digest, the edge table, the search state, the ledger
    state, and each pool file against its ledger hash.
- **First attempt refused (01:11:17 UTC).** Some record ids hold spaces. `read_pools` split
  pool files on whitespace, so the pool hash check failed before any report was written. The
  pool files were intact: their file hashes match the ledger state. Commit `f6b430f` reads
  them by line and adds a regression test.
- **Result (F-209).**
  - **Removal.** Rule (ii) would drop 0.41% of the `orig-common-v1` test records and 0.14%
    of the `recon` test records, at most 1.1% of any one dataset.
  - **Pool overlap.** Median Jaccard 0.93.
- **Outputs.**
  - **On the host, not committed.** The removal lists (`removed/<identity>.txt`, `4ad483a1…`
    and `a2061755…`).
  - **Committed copies.** The state (`15023ada…`) and the three count tables.
- **Reading, under the rules fixed in R-182 and R-220.**
  - **Primary analysis.** Unchanged.
  - **Rule (ii) sensitivity.** It will filter few records, so it can change little. The
    removed `orig-common-v1` records are mostly negatives (244 of 293), which shifts test
    class balance by at most a few tenths of a point.
  - **Pool overlap.** High, as expected by construction. The cluster bootstrap accounts for
    it.
  - **Positive-negative pairs.** 54 pairs join a positive in one cluster's test set to a
    negative in another's. This is a label disagreement across sources for near-identical
    windows. It is reported here and not acted on; it does not change any label.
- **Still closed.**
  - Pretraining, which also waits on R-163 point 2b.
  - Test evaluation.

## R-222 · 2026-11-17 · Opposite-label cross-cluster test pairs described (F-209 follow-up)

- **Request (project owner, 2026-11-17).** Describe the 54 cross-cluster test-to-test
  neighbour pairs of F-209 whose labels disagree.
- **Procedure.** Descriptive only. It reads record identity, partition, label, source class,
  and coordinates, and no model output exists.
  - **Step 1, on bioserver03 (code `f6b430f`).** A one-off script selected the pairs from the
    pinned edge table and records, and wrote `pairs.csv`. It took the source class and
    coordinates from the `orig-common-v1` builds and the control coordinates from the recon
    pair ledgers.
  - **Step 2, local.** Each window was matched to the registered annotation of its exact
    assembly, as for F-204: GFF or `gbwithparts`, with CDS, rRNA, tRNA, ncRNA, and repeat
    features.
  - **Recon ledgers.** The pair ledgers of five non-E. coli recon datasets were copied to a
    temporary local folder for this step and deleted afterwards.
  - **E. coli.** Rows that touch an E. coli recon panel used the local ledgers and are
    reported only in aggregate (R-198).
  - **Scripts.** They live in the session scratchpad and are not committed.
- **Outputs.** `outputs/reports/cross_dataset_neighbor_exclusion_v3/label_conflicts/`
  (`pairs.csv` `85d84a94…`, `pairs_features.csv` `c9469629…`), local and on the host. Not
  committed, because they hold record ids.
- **Result (F-210).** The pairs come from conserved housekeeping genes. A TSS inside a gene in
  one species aligns to the orthologous coding window of another species, where that window
  is a negative.
- **Reading.**
  - **Not label noise.** These are not windows with contradictory labels. The two windows
    share coding sequence and differ in TSS evidence. Labels stay as they are.
  - **Ties to the CDS confound.** It is a cross-species face of the confound in F-204 and
    R-211. In dense iPro-MP sets, positives inside conserved genes resemble coding windows
    that are negatives elsewhere.
  - **Effect on the audit.** Rule (ii) already drops these test records in its sensitivity.
    The effect is at most 54 pairs.
- **Suggestion, not adopted.** A descriptive stratum by whether a positive window lies inside
  a gene would make this visible in the transfer results. It would be fixed before any test
  result, under the CDS-only reference strata of R-211.
- **State.** No contract, config, gate, state, dataset, or label changed.

## R-223 · 2026-11-17 · Intragenic and intergenic positive stratum fixed (81 nt windows)

- **Decision (project owner, 2026-11-17, "Aprovar proposta").** The stratum suggested in R-222
  is adopted as proposed (D1 to D6). It was fixed before any test result exists, and no
  model output informed it.
- **Content.** `specs/negative_control_protocol_v2.md` §6, bullet "Intragenic and intergenic
  positives (R-223)":
  - **D1, definition.** The R-211 coding rule is used unchanged.
  - **D2, scope.** The R-211 coding and non-coding strata extend to every 81 nt test panel:
    both identities, both settings, and every model group.
  - **D3, positive-side split.** AUROC and recall are reported for intragenic positives
    and for intergenic positives, each against all negatives.
  - **D4, several loci.** A record is coding only if coding at every locus; a record whose
    loci disagree goes to a `mixed` stratum. This concerns 283 of the 24,847
    `orig-common-v1` test positives.
  - **D5, status.** Descriptive: outside Holm, and never used for selection. A stratum with
    fewer than 30 positives or 30 negatives gets counts only.
  - **D6, placement.** A spec amendment only; DEP-8 and the transfer evaluation contracts
    carry the reports when they are written.
- **Scope caveat (owner, relayed from a side session, 2026-11-17).** Only the 81 nt
  prokaryotic windows are covered. The 251 nt eukaryotic windows follow their own protocol
  (R-163). A separate descriptive item will propose their covariate, after checking how
  their negatives are built and which exact annotations exist.
- **Alternatives not taken.**
  - A gene definition that adds tRNA and rRNA. It would create a second coding definition
    next to R-211.
  - MCC on the positive-side split. It would need an arbitrary negative subset.
- **State.** No contract, config, gate, state, dataset, or label changed.

## R-224 · 2026-11-17 · Training-only covariates of the 251 nt eukaryotic windows measured

- **Request (project owner, 2026-11-17, "Sim, medir no treino").** Before fixing a covariate
  for the eukaryotic item opened beside R-223, measure the candidates on training partitions
  only.
- **Procedure.** Descriptive.
  - **Where.** bioserver03, `~/workspace/capsprom_build_v5`, with the reader
    `capsprom.data.twobit` from code `f6b430f`.
  - **Records.** Orig build v5 (`grouped_domain_window_v5`) and recon build v3
    (`cnnprom_eukaryotic_reconstructed_v3`), records with a partition other than test only.
    No test record was read beyond its partition field, and no model output exists.
  - **Covariates.**
    - E1: the fraction of the window inside any annotated transcript span (either strand),
      and the exon fraction.
    - E2: GC content and CpG observed/expected, from the sequence.
    - E3: the soft-masked fraction, from the reference twoBit at the locus.
  - **Annotations.** hg38 `ncbiRefSeqCurated` (`67090326…`) and mm10 `ncbiRefSeq`
    (`8f3aace6…`) from reference acquisition v1, and the TAIR10 RefSeq GTF (`f51fe7d4…`)
    from v6. They were copied to `~/workspace/euk_covariates/annotations/` on the host, and
    the copies match by SHA-256.
  - **Scripts and outputs.** The script (`eab2eca8…`) and the result JSON (`1e031d31…`) are
    in the session scratchpad, not committed.
- **Result (F-211).**
  - **Transcript span.** It separates the classes strongly, by construction of the
    negatives. A non-genic stratum would hold almost no negatives (4 in Human), so
    genic/non-genic strata cannot follow the R-223 pattern.
  - **Sequence.** GC and CpG o/e separate the classes in mammals. In *Arabidopsis*, CpG o/e
    separates them and positives are AT-richer.
  - **Repeat masking.** In *Arabidopsis*, positives are more soft-masked than negatives.
    That probably reflects low-complexity masking of AT-rich promoters. It is unexplained
    and is reported, not used.
- **State.** No contract, config, gate, state, dataset, or label changed. The covariate is
  proposed separately and fixed only on owner approval, before any test result.

## R-225 · 2026-11-17 · Covariates for the 251 nt eukaryotic windows fixed

- **Decision (project owner, 2026-11-17, "Fixar proposta").** The revised proposal that
  followed F-211 is adopted. It was fixed before any test result exists, and no model output
  informed it.
- **Content.** New spec `specs/eukaryotic_annotation_covariates.md`:
  - **References.** Two, each fitted on training only and reported beside every model on
    every 251 nt test panel:
    - a transcript-fraction reference (E1);
    - a sequence-only reference on GC and CpG observed/expected (E2).
  - **Positive-side split.** Genic positives and non-genic positives, each against all
    negatives.
  - **Descriptive only.** The repeat fraction (E3) and the exon fraction.
  - **Strata.** `unlocated` and `mixed` strata, and a minimum of 30 per class.
- **Change from the first proposal.** The genic and non-genic window strata are dropped.
  Almost every negative is genic by construction (F-211), so the non-genic stratum would be
  empty.
- **Placement.** No eukaryotic protocol exists yet (R-163, DEP-5). The spec stands alone, and
  the future protocol and its contracts carry it. Prokaryotic windows stay under
  `specs/negative_control_protocol_v2.md` §6.
- **State.** No contract, config, gate, state, dataset, or label changed.

## R-226 · 2026-11-17 · Modeling pilot P approved with its implementation details

- **Decision (project owner, 2026-11-17, "Aprovar todas").** These were approved before any
  pilot P fit exists:
  - **M-15.** Pilot P runs as written in `specs/modeling_methodology.md`:
    - arms A0 to A6 on the CapsProm reference configuration;
    - the three datasets of the final-fit pilot (R-176);
    - seeds 42 to 44 and the five inherited inner folds, 315 fits on training rows only;
    - the promotion rule as written (paired median difference against A0 of at least
      +0.01 MCC in two datasets and not below −0.01 in the third; A1 only as a control
      of A2; A4 also against A6);
    - host bioserver03, as in R-175.
  - **M-10.** Each variant is a separately named model in a new module. The `CapsProm` class
    and its contracts stay unchanged.
  - **M-4.** The rank of the 16 × 38 dinucleotide table is computed and recorded before A3
    is frozen, with all 38 properties.
- **Details the spec left open, fixed now.**
  1. **Embeddings.** A1 has `d = 4` and A2 has `d = 16`. Both are bias-free tables with the
     PyTorch default initialization.
  2. **Vector branch of A4 to A6.**
     - Input: 3-mer frequencies (64 values) plus GC and skew, from the G0 feature builder
       blocks `kmer_frequency_3` and `gc_content_skew`.
     - Standardization: mean and SD fitted on the training rows of each fold.
     - Layers: dense 64 with ReLU, then dense to 8 capsules of dimension 8, squashed.
  3. **A5.** The 32 class-capsule values are concatenated with the 64 hidden vector
     units, then pass through a linear layer to 2 outputs, with softmax and cross-entropy.
     The score is the softmax positive probability and the prediction is the argmax.
  4. **A6.** Each fold job gets one fixed permutation of the vector rows, seeded by seed
     and fold. Training and validation rows are permuted separately, and the permutation
     is the same in every epoch.
  5. **Pilot score.**
     - Each fold uses its validation MCC at its best epoch, under the reference epoch
       rule (ceiling 50, patience 15).
     - The fold values are averaged over the 5 folds.
     - The pilot takes the median over seeds of the paired difference against A0. A4 is
       also compared with A6, and A5 with A4.
  6. **Order.** P runs before E0 to E2. This is a declared deviation from the proposed
     order of execution: P needs only the reference configuration and training rows, so
     it depends on none of them.
- **Next.** The variant code with shape, gradient, and resume tests; the M-4 rank; then the
  pilot contract and a release with its training gate closed until the owner authorizes
  it.
- **State.** No contract, config, gate, state, dataset, or label changed. The modeling spec
  is not edited here, because it carries uncommitted work of another stream (R-207).

## R-227 · 2026-11-17 · Modeling pilot P implemented; contract and release drafted

- **Code (M-10).**
  - **Variants.** `src/capsprom/models/capsprom_variants.py` adds six separately named
    models:
    - `capsprom_embed_k1` (A1), `capsprom_embed_k2` (A2), and `capsprom_physchem_dinuc`
      (A3), which use tokens;
    - `capsprom_branch_capsule` (A4), `capsprom_branch_decision` (A5), and
      `capsprom_branch_capsule_permuted` (A6), which add the vector branch.

    `CapsProm` is unchanged.
  - **Engine.** `neural_training.py` gains three things:
    - an optional `capsprom_variant` block, dropped from the contract when absent, so
      earlier state hashes stay valid;
    - an optional per-fold `encode` hook on `ModelAdapter`, used only by
      `run_training_with_validation`; the other entry points refuse models that use it;
    - the six registrations.
  - **Runner.** `src/capsprom/modeling_pilot.py` and `scripts/run_modeling_pilot.py`, with
    the promotion rule of R-226. A difference that equals δ within 1e-12 counts as reaching
    it.
- **Tests.** Forward shapes, gradients, and parameter counts:
  - A1 has 16 parameters more than A0;
  - A6 has as many parameters as A4.

  Also tested:
  - the frozen A3 table;
  - vector standardization on training rows only;
  - the A6 permutation;
  - training through the engine for every arm, and exact resume after an interruption;
  - the promotion rule.

  `make check` passes.
- **M-4 (F-212).** The 16 × 38 dinucleotide table, `normalized-dinuc.tsv` (`6aa11cc3…`), has
  rank 12, so A3 is a real constraint and not a reparameterization of A2. The 12th singular
  value is small (0.027). The table has 14 distinct rows; AC and GT, and GA and TC, are
  reverse-complement pairs with equal properties.
- **Contract and release.**
  - `configs/modeling_pilot_p_v1.yaml` (`8baf02fc…`) is approved in design and has its
    training gate closed.
  - `configs/modeling_pilot_p_release_v1.yaml` is drafted with its training gate closed.
    It covers 63 units and 315 fits on bioserver03, with train-only copies as in R-178.
- **State.** No gate opened and no fit run.

## R-228 · 2026-11-17 · Modeling pilot P authorized

- **Decision (project owner, 2026-11-17, "Commitar e autorizar").** The pilot P release
  `configs/modeling_pilot_p_release_v1.yaml` is authorized. It opens only the training
  gate of `configs/modeling_pilot_p_v1.yaml` (`8baf02fc…`). The pilot config keeps
  `training_enabled: false`.
- **Execution.** The run uses bioserver03 with CUDA.
  - Train-only copies of the three records files are made as in R-178. The CNNProm
    *E. coli* copy holds training-partition rows only, and no acquired RegulonDB file is
    sent.
  - The dinucleotide property table is sent with its hash.
  - The code is the commit that adds this entry, sent as an LF git archive and verified
    file by file.
  - Transfer hashes, the start, and the outcome are logged in the next entries.
- **Unchanged.** The pilot scores are exploratory and never reported as performance. No
  test row is read.

## R-229 · 2026-11-17 · Modeling pilot P transferred and started

- **Transfer (R-228).** Host bioserver03, `~/workspace/capsprom_modeling_pilot_p_v1`, a new
  folder.
  - **Code.** Commit `86b640d`, sent as an LF `git archive` and verified file by file by
    SHA-256 (867 files, no CR).
  - **Train-only copies.** Test rows were removed and the columns and order are unchanged:
    - CDBProm *C. pneumoniae*: 646 rows, 162 test rows dropped, `dde9d56e…`;
    - CNNProm *E. coli*: 3,071 rows, 768 dropped, `053e0ba9…`;
    - iPro-MP 15: 16,477 rows, 4,121 dropped, `6e0a9c6a…`.

    Every row is in `train:0` to `train:4`, and the counts match R-176.
  - **Property table.** `normalized-dinuc.tsv` (`6aa11cc3…`).
  - **Check.** The host verified every file against its SHA256SUMS. No acquired RegulonDB
    file was sent.
- **Plan.** `prepare` wrote 63 units with 5 fold jobs each (`plan_state.json`
  `101168cf…`). It pins the config `8baf02fc…` and the three train-only copies.
- **Start.** 11:49:00 UTC. The run is `run --release configs/modeling_pilot_p_release_v1.yaml`
  on the RTX 3060, smallest dataset first. The log is `logs/run.log` on the host.
- **Next.** When the run ends, only `plan_state.json` comes back, checksum-verified. Then
  `decide` applies the promotion rule of R-226, and the result is logged.

## R-230 · 2026-11-17 · Modeling methodology brought up to date

- **Request (project owner, 2026-11-17, "Sim, atualizar").** Bring
  `specs/modeling_methodology.md` up to the state of R-208 to R-229, and commit it with
  R-207.
- **Changes to the spec (state only, no new decision).**
  - **Status.** It lists the decided items: M-4, M-10, M-15, M-17, and M-18, M-19, and
    M-19a in outline.
  - **Dependencies.** DEP-2 is delivered (recon build v3, audit v2, manifest v6; R-210,
    R-213). DEP-3 is delivered (exclusion contract v3 search, ledger, and residual audit;
    R-217 to R-221). DEP-8 has its inputs ready and its contract unwritten.
  - **Part 2.** The rank of the dinucleotide table (12, F-212) replaces the open rank note,
    and the variant details fixed in R-226 and the model names of R-227 are recorded.
  - **Part 4.** A section collects the reporting obligations of the data stream: the GC-only
    and CDS-only references (R-211), the coding and intragenic strata (R-223), the manifest
    v6 rules, the rule (ii) sensitivity (R-182), and the 251-nt covariates (R-225). Pilot P
    is marked approved and running, with the order deviation of R-226.
- **Not changed.** No decision, contract, config, gate, state, dataset, partition, or label.
  Pilot P has no result yet.

## R-231 · 2026-11-17 · CapsProm learning-rate by batch-size sweep (design, code, closed release)

- **Request and decisions (project owner, 2026-11-17).** See how the results of the CapsProm
  reference vary with learning rate and batch size on three datasets. The owner chose:
  - the 4 × 4 grid: learning rate 3e-5, 1e-4, 3e-4, 1e-3 × batch size 16, 32, 64, 128;
  - seeds 42 to 44, to see the variance between seeds;
  - the run on bioserver03 only after pilot P has finished;
  - reuse of the data already generated where it is equivalent.
- **Design.** `configs/capsprom_lr_batch_sweep_v1.yaml` (`be921b31…`), status
  `design_approved_execution_blocked`:
  - the CapsProm reference of pilot P with only the learning rate and the batch size changed;
  - the three pilot P datasets (R-176), the five inherited inner folds, and the reference epoch
    rule (ceiling 50, patience 15);
  - 3 × 16 × 3 × 5 = 720 fold jobs, training rows only, no test row read.
- **Reuse.** The cell (1e-4, 64) is arm A0 of pilot P. Its 45 jobs are imported from the pilot
  P outputs on the host only if the stored training contract of each pilot job equals the
  sweep job's contract except for the checkpoint and state paths, and its stored best epoch and
  MCC equal the pilot plan's. Any other case trains the job here. Each job records its source
  and the pilot state hash. With full reuse the sweep trains 675 new jobs.
- **Reading, fixed before any run.** Descriptive only: per cell and dataset, the seed means of
  the fold best validation MCC, their median and SD, collapsed folds, folds at the epoch
  ceiling, median best epoch, and training time. There is no promotion rule, no selection, and
  no p-value. The scores are never reported as performance. They may be read beside the G3
  screening analysis (E2); they enter a G3 study only if its contract declares that before any
  trial. The inner folds are the ones the later search reuses.
- **Code.** `src/capsprom/lr_batch_sweep.py` and `scripts/run_lr_batch_sweep.py` (`prepare`,
  `run`, `summarize`). `tests/test_lr_batch_sweep.py` checks the closed gates and the grid, that
  each cell changes only the learning rate and batch size, that the reference cell's contract
  equals pilot A0's, the training gate, an import that trains nothing, and a pilot job with a
  different contract that is trained instead of imported.
- **Release.** `configs/capsprom_lr_batch_sweep_release_v1.yaml` is drafted with its training
  gate closed. It reuses the pilot P train-only copies on the host after a hash check against
  R-229. Authorization is a separate owner step, after pilot P ends.
- **Cost.** Rough estimate: about 10 to 15 GPU hours; batch 16 and iPro-MP 15 dominate.
- **State.** No gate opened, nothing sent, and no fit run.

## R-232 · 2026-11-17 · Decisions M-8 and M-11: transfer training rules and the G3 search scope

- **Decision (project owner, 2026-11-17, menu of `specs/modeling_methodology.md`).** Each
  choice was the recommended option. All were made before any pilot P result, screening
  score, search, pretraining, or test result; no model output informed them.
- **M-8a, pretraining epoch selection (R-163 point 2b).** One fit per pretraining: train on
  folds 1 to 4 of pool(C) (folds of R-214) and keep the best fold-0 MCC checkpoint, with the
  runner's tie rule (validation loss, then earlier epoch). No refit.
  - *Why.* Rule A on the pool would take about 3,600 fits (about 1,300 h on one RTX 3060)
    against about 600; a fold-0 validation of about 40,000 records estimates the epoch well.
  - *Declared deviation.* Pretraining differs from rule A, which stays for the local and
    fine-tuned models (R-189).
  - *Consequence.* The zero-shot form of sensitivity C (R-189) lapses, because each seed has
    one pretrained checkpoint. C stays for the local and fine-tuned models.
  - *Not taken.* Rule A on the pool (cost); a fixed epoch count (no evidence for the count,
    and CapsProm and CNNProm converge at different rates, F-149, F-150).
- **M-8b, pretraining budget.** Ceiling 20 epochs, patience 5. A pool epoch has about 3,000
  updates at batch 64; CapsProm reached 90% of its best fold MCC in about 460 updates
  (F-150). Ceiling contact is recorded only, as in R-098. *Not taken:* 50 and 15 as in the
  local setting (2 to 3 times the cost); a budget in updates (a new runner rule for little
  gain, since pool sizes differ by at most 0.23%).
- **M-8c, fine-tuning (R-163 point 3).** Every layer is trained with the learning rate, batch
  size, and optimizer of the target's lock, and a fresh optimizer state; only the
  initialization differs from the local setting. Epochs follow rule A on D's inner folds
  (ceiling 50, patience 15, lower-median epoch); each inner fold and the refit start from the
  same pretrained weights of that seed. *Not taken:* learning rate divided by 10 (confounds
  initialization with the rate; CapsProm would train at 1e-5); a frozen stem (not equivalent
  between CapsProm and the layered CNNProm).
- **M-11, G3 search scope.** All 36 datasets get a local study with K = 50 (about 133 h
  before pruning). Before the space is frozen, a screening v2 runs the 64 configurations of
  screening v1 on fold 0 of the 23 iPro-MP datasets (about 31 h), and rule A of M-17 reads
  the scores of all 36. *Why:* the transfer setting needs a local lock per target (R-186),
  and a space read from datasets 4 to 50 times smaller could make the parsimony rule
  choose models too small for iPro-MP. *Not taken:* screening on the 13 only; K = 25 on
  iPro-MP (unequal budgets); search on the 13 only (no lock for 23 targets).
- **Effect on R-163.** Points 2b and 3 are decided, so R-163 is complete. The documents it
  names (selection protocol, CNNProm baseline spec, training-contract successor) can now get
  their versioned updates, each under its own entry.
- **Next, each authorized separately.**
  - The exclusion contract v3 gate `epoch_and_final_fit_rule_decided` needs a successor or a
    release that records this entry; the contract has state, so it is not edited.
  - A screening v2 config for the 23 iPro-MP datasets, pinned to their materialized
    training folds (DEP-1 or an equivalent materialization).
  - The pretraining and fine-tuning contract, after the E3 locks.
- **Changes.** `specs/modeling_methodology.md` (Transfer setting, E2, E3, E6, order of
  execution, open decisions). No config, contract, gate, state, dataset, partition, or
  label changed.

## R-233 · 2026-11-17 · G3 screening v2 for the 23 iPro-MP datasets (draft)

- **Request (project owner, 2026-11-17, "Sim, rascunhar").** Draft the screening v2 that
  M-11 requires (R-232).
- **Draft.** `configs/capsprom_g3_screening_v2.yaml`, status `draft_pending_owner_approval`,
  every gate false, including `owner_config_approval`.
  - **Same as screening v1.** The 64 configurations (byte-for-byte list), the Sobol seed
    2026111002, seed 42, runner contract 7, ceiling 50, patience 15, training on folds 1 to 4
    and scoring on fold 0, and the failure rule. v1 (`84d9b6fa…`) is pinned and unchanged.
  - **Data.** The 23 iPro-MP datasets of eligibility manifest v5 (`47dc35ff…`), primary and
    sensitivity scope, in their grouped-build-v6 `orig-common-v1` identities. Each entry pins
    its `records.csv` and build manifest by SHA-256 and states its training and fold-0 rows:
    256,559 training rows, 205,477 in folds 1 to 4. The sensitivity datasets are screened
    because each is a transfer target with its own local lock (R-181, R-186).
  - **Fits and cost.** 1,472 fits (64 × 23), about 31 h on the RTX 3060, a rough figure
    scaled by training rows.
  - **Host.** bioserver03, train-only copies as in R-178. The `orig-common-v1` iPro-MP records
    hold no RegulonDB file or interval; R-198 concerns the recon panels, which are not used.
  - **Separate identities.** Output root, MLflow store, and experiment name differ from v1.
  - **Analysis.** One joint analysis of the 832 v1 fits and these 1,472: rule A of M-17 with
    the median over all 36 datasets, and inner MCC by axis, by source, and by scope. The scope
    reading is reported only and chooses nothing.
- **Dependency.** The screening runner materializes and pins datasets through a training
  contract, and the 23 iPro-MP datasets have none yet. The config names
  `training_contract: pending_DEP-1`; the successor training contract under evaluation
  protocol v6 is pinned before approval, and its dataset list and records hashes must equal
  this config's. No runner change was made.
- **Tests.** `tests/test_g3_screening_v2_config.py`: configurations and training settings
  equal v1; separate tracking identities; closed gates and no test read; every input pin; the
  23 datasets, their build manifests, and scopes against manifest v5 and the row arithmetic;
  and the local `records.csv` hashes, where this machine holds them.
- **State.** Nothing materialized, sent, or run. No other config, contract, gate, dataset, or
  partition changed.

## R-234 · 2026-11-17 · Training contract v2 for the 36 prokaryotic datasets (draft, DEP-1)

- **Request (project owner, 2026-11-17, "Sim, aqui").** Draft DEP-1 in the modeling stream.
- **Draft.** `configs/prokaryotic_orig_common_training_v2.yaml` (`76a43a22…`), status
  `draft_pending_owner_approval`, every gate false. It supersedes v1 once approved; v1
  (`dd0fe1ec…`) stays unchanged because screening v1 pins it.
  - **Scope.** 36 datasets: the 13 of build v3 with the v1 records hashes and the 23 iPro-MP
    datasets of build v6, each with its build and analysis scope (30 primary, 6 sensitivity).
    It pins evaluation protocol v6, eligibility manifests v5 and v4, dependency manifest v5,
    homology grouping v2, and both builds with their states and audits. Manifest v6 is not
    pinned: protocol v6 accepts no successor, and v6 adds only `recon` identities.
  - **Rules.** Protocol v6 epochs (50, 15, lower-median epoch), its failure types (R-121),
    final-fit A with C as sensitivity (R-189), run seeds, selection seed 42.
  - **G1.** `cnnprom_table2` on the two CNNProm datasets, `cnnprom_usual` on the other 34 by
    C1, and S1: 38 pairs and 2,280 fits. The pooled global entry of v1 is removed (R-180); the
    transfer form gets its own contract after the E3 locks.
  - **Host and reports.** RegulonDB on bioserver03 as in R-172; the GC-only and CDS-only
    references, coding and intragenic strata, and rule (ii) sensitivity on every test panel.
- **Code (no change of behaviour for v1 contracts).**
  - `common_training.records_path_pattern`: an entry with a `build` key reads through
    `records_path_patterns[build]`; entries without it use the shared v1 pattern.
  - `g3_screening.screened_entries`: a screening config with `data.datasets_pinned` covers
    only those datasets and fails when a pin is absent from the contract or its records hash
    differs. Screening v1 has no such key and covers its whole contract as before.
- **Screening v2.** `configs/capsprom_g3_screening_v2.yaml` now pins this contract in place of
  `pending_DEP-1`; both are drafts without state.
- **Tests.** `tests/test_prokaryotic_training_contract_v2.py` (pins, the 36 datasets against
  manifests v4 and v5, scopes, v1 equality of the 13 entries, local records hashes, protocol v6
  rules, G1 coverage and fit count); two fixture tests in `tests/test_g3_screening_runner.py`
  (per-build reading, pinned subsets); the screening v2 test checks the contract pin and that
  its 23 datasets resolve in the contract.
- **Spec.** `specs/prokaryotic_orig_common_training.md`, section "Version 2";
  `specs/modeling_methodology.md`, DEP-1 and the order of execution.
- **State.** Nothing materialized, sent, or run. No approved contract, gate, dataset, or
  partition changed.

## R-235 · 2026-11-17 · Training contract v2 and G3 screening v2 approved

- **Decision (project owner, 2026-11-17, "Aprovar ambos").** Approved as drafted in R-233 and
  R-234, before any screening score, search, or test result:
  - `configs/prokaryotic_orig_common_training_v2.yaml`, SHA-256 `a40f76347a16430247c938e8ce0efb43e490bed6c303f6ad55c9b0113bf83e94`;
  - `configs/capsprom_g3_screening_v2.yaml`, SHA-256 `2f30c4cc9e0f97f3c89a2cb3f17d38aaf29f5b9e3e2f7dee71976438d3be6e44`, which pins that contract.
- **Changes.** Both files have status `design_approved_execution_blocked`, `approved_on`
  2026-11-17, `approved_by` project_owner, and `approval_log` R-235. Only
  `owner_contract_approval` and `owner_config_approval` open. The screening re-pins the
  contract hash, which changed with the approval fields; no rule, dataset, pin, or count
  changed. DEP-1 is met in design.
- **Still closed.** Materialization, training, final fits, and test evaluation under the
  contract; materialization and screening under the screening config. Each needs its own
  authorized release, and once either file has state a change means a new version.
- **Next, each authorized separately.** A materialization release for contract v2 (36
  datasets, local), then a screening v2 release for bioserver03 with train-only copies, after
  pilot P and the R-231 sweep if the GPU is shared.

## R-236 · 2026-11-17 · Materialization release for training contract v2 (draft)

- **Request (project owner, 2026-11-17, "Sim, rascunhar").**
- **Draft.** `configs/prokaryotic_orig_common_training_v2_materialization_release_v1.yaml`,
  status `draft_pending_owner_authorization`, every gate false. Once authorized it opens only
  `materialization_enabled` of contract v2 (`a40f7634…`).
- **Scope.** All 36 datasets, on this workstation only, into
  `data/interim/prokaryotic_orig_common_training_v2` (ignored by git). Each `records.csv` is
  checked against its contract hash before any write; each dataset gets a training file, a
  test file, and a fold manifest from `pilot_panels.write_condition`. Test rows go to their
  own files and are read for no decision. No label or partition changes.
- **Failure rule.** Folders are written whole through staging and never overwritten. The
  materializer has no resume, so a stopped run is reported to the owner before any folder is
  removed or any code changes.
- **Record.** The run's log entry lists, per dataset, the three file hashes and the row
  counts against the contract records.
- **Test.** `tests/test_prokaryotic_training_contract_v2.py` checks that the release pins the
  current contract hash, that `check_materialization_release` refuses the draft, and that the
  same release with only the materialization gate open passes.
- **State.** Nothing materialized. No contract, config, gate, dataset, or partition changed.

## R-237 · 2026-11-17 · Training contract v2 materialized (36 datasets, local)

- **Decision (project owner, 2026-11-17, "Autorizar e rodar").** The materialization release of
  R-236 is authorized: status `authorized`, `materialization_enabled` true, SHA-256 `01d01b9f…`
  (commit `925e8c1`). It opens only that gate of contract v2 (`a40f7634…`).
- **Run.** This workstation (WSL), commit `925e8c1`, 18:00:09 to 18:00:43 UTC, through
  `scripts/run_g3_screening.py materialize --contract configs/prokaryotic_orig_common_training_v2.yaml
  --release <release>`. Every `records.csv` passed its contract hash before any write. Nothing
  was sent to a host.
- **Result.** 36 folders under `data/interim/prokaryotic_orig_common_training_v2` (ignored by git),
  each with a training file, a test file, and a fold manifest.
  - **Counts.** Every training file and fold manifest has the rows of `train:0` to `train:4` of its
    records, and every test file the rows of `test`: 285,540 training and 71,705 test rows in
    total, with zero mismatches.
  - **Hashes.** The three file hashes and row counts per dataset are in
    `manifests/provenance/prokaryotic_orig_common_training_v2_materialization/materialization.json`
    (`40fc34b8…`).
- **Boundaries.** Test rows were written to their own files and read only to count lines; no label
  or partition changed.
- **Next, authorized separately.** A screening v2 release for bioserver03 with train-only copies of
  the 23 iPro-MP training files, scheduled after pilot P and the R-231 sweep if they share the GPU.
- **State.** Training, final fits, and test evaluation stay closed. No other contract or gate changed.

## R-238 · 2026-11-17 · G3 screening v2 release (draft)

- **Request (project owner, 2026-11-17, "Sim, rascunhar").**
- **Draft.** `configs/capsprom_g3_screening_v2_release_v1.yaml`, status
  `draft_pending_owner_authorization`, with its only gate `screening_enabled` false. Once
  authorized it opens that gate of screening v2 (`2f30c4cc…`), which pins contract v2
  (`a40f7634…`) and the materialization record of R-237 (`40fc34b8…`).
- **Scope.** The 23 iPro-MP datasets, 1,472 fits on bioserver03 (CUDA), about 31 GPU hours.
  It starts only after pilot P has finished and returned, and when no other authorized job
  holds the RTX 3060; the order against the R-231 sweep is the owner's choice.
- **Transfer.** Only the 23 materialized training files and fold manifests, each checked against
  the materialization record, with SHA256SUMS; no test file, `records.csv`, or acquired file. The
  code goes as an LF git archive verified file by file. `prepare` runs on the host.
- **Operations.** Remote usage policy v3: a disconnect-safe launcher that writes its exit code, a
  `manifests/remote_jobs.json` entry at start, and completion checked by exit code, the 1,472 job
  statuses, and the returned plan hash. `plan_state.json` and the MLflow store come back;
  checkpoints stay on the host; the host copy of the training rows is removed after the analysis
  unless the owner decides otherwise.
- **Finding while drafting.** Screening v2 declares `training.schedule:
  smallest_dataset_first`, but the runner runs the plan configuration by configuration, with
  datasets in contract order. The release states the real order. The scores do not depend on
  the order, since each job is independent with seed 42; it matters only for how far a stopped
  run has reached. The approved config is not edited here.
- **Tests.** `tests/test_g3_screening_v2_config.py` checks the release pins (config, contract,
  materialization record), that `check_screening_release` refuses the draft and accepts the same
  release with only its gate open, and that the record's training and fold rows equal the
  config's per-dataset training rows.
- **State.** Nothing sent or run. No contract, config, or gate changed.

## R-239 · 2026-11-17 · Modeling pilot P outcome: A4 promoted

- **Request (project owner, 2026-11-17, "Verifique").** Check the registered pilot P job.
- **Check.** bioserver03 at 23:12:59 UTC: process 1201111 gone; `logs/run.log` ends with exit
  status 0 at 14:49:31 UTC; GPU idle. `plan_state.json` (`5f164ef1…`) was copied to
  `outputs/remote_snapshots/modeling_pilot_p_v1/` (ignored path) and matched the host hash. It
  pins config `8baf02fc…`; all 63 units and 315 fold jobs are `completed`, none failed. No test
  row was read.
- **Decision rule applied.** `scripts/run_modeling_pilot.py decide` with the rule of R-226
  (`decision.json` `596634e8…`). Values in F-213.
  - **Promoted:** A4, the multi-branch CapsProm with one-hot and the 3-mer and GC vector
    branch fused at the capsule set. A4 − A0 is +0.010, +0.030, and +0.026, and A4 − A6 is
    −0.006, +0.042, and +0.031, so both readings meet the rule (two datasets at or above
    δ = 0.01, none below −δ).
  - **Not promoted:** A1 and A2 (embeddings), A3 (frozen physicochemical table), A5 (decision-level
    fusion; A5 − A4 is negative in all three datasets).
- **Reading, descriptive only.** A1 adds no capacity over A0 and still moves by −0.014 to −0.031,
  so differences near δ are within reparameterization noise at three seeds. A4 against A6 in
  *C. pneumoniae* is −0.006, so the information gain of the second input rests on the two larger
  datasets. A3 − A2 is positive in all three (+0.021, +0.031, +0.001), but A3 does not beat A0 by
  the rule. Nothing here is reported as performance.
- **Effect.** A4 enters E10 as an ablation at each G3 lock, with A6 as its information control
  (specs/modeling_methodology.md, Part 2 and Part 4). E9 has no promoted arm; R3c and trinucleotide
  tokens stay deferred, as the recommendation of that spec conditioned them on A2 or A3 moving.
  Whether A4 becomes a candidate variant with its own study is a separate owner decision.
- **Registry.** The `modeling-pilot-p-v1` entry of `manifests/remote_jobs.json` is now
  `completed` with its finish time and check.
- **Retention.** Checkpoints and the train-only copies stay on the host, because the R-231 sweep
  reuses the A0 jobs and copies. Their removal follows that sweep or an owner decision.
- **State.** No contract, config, gate, dataset, or partition changed.

## R-240 · 2026-11-17 · GPU order on bioserver03: the R-231 sweep before screening v2

- **Decision (project owner, 2026-11-17, "Varredura R-231 antes").** With pilot P finished
  (R-239), the learning-rate by batch-size sweep of R-231 runs on the RTX 3060 before the G3
  screening v2 of R-238.
- **Change.** The start condition of the draft release
  `configs/capsprom_g3_screening_v2_release_v1.yaml` now names this order. The release has no
  state and its gate stays false.
- **Not decided here.** The authorization of the sweep release
  (`configs/capsprom_lr_batch_sweep_release_v1.yaml`, R-231), which stays a separate owner step.
  The sweep's code and configs are still uncommitted from the session that drafted them.
- **State.** Nothing sent or run. No contract, config pin, gate, dataset, or partition changed.

## R-241 · 2026-11-17 · Learning-rate by batch-size sweep authorized

- **Decision (project owner, 2026-11-17, "Autorizar e rodar").** The sweep release
  `configs/capsprom_lr_batch_sweep_release_v1.yaml` of R-231 is authorized: status `authorized`,
  `training_enabled` true. It opens only the training gate of `configs/capsprom_lr_batch_sweep_v1.yaml`
  (`be921b31…`), whose own gate stays false. It runs before screening v2 (R-240).
- **Commit.** The sweep's config, release, runner, script, and tests, drafted in a side session
  (R-231), are committed with this entry and with R-231, so the run binds to a commit.
- **Host check before transfer.** On bioserver03 the pilot P train-only copies match R-229
  (`dde9d56e…`, `053e0ba9…`, `6e0a9c6a…`), and the pilot outputs are in place for the A0 import.
  The host disk has 43 GB free (90% used); the sweep's checkpoints are expected to take on the
  order of 15 GB.
- **Execution.** A new host folder with the committed code as an LF git archive verified file by
  file; the pilot P data and outputs are linked read-only at their relative paths, not copied. A
  disconnect-safe launcher writes its exit code, and the job is registered in
  `manifests/remote_jobs.json`. Transfer hashes and the start are logged in the next entry.
- **Unchanged.** The sweep is descriptive, selects nothing, and reads no test row.

## R-242 · 2026-11-17 · Learning-rate by batch-size sweep transferred and started

- **Transfer (R-241).** Host bioserver03, `~/workspace/capsprom_lr_batch_sweep_v1`, a new folder.
  - **Code.** Commit `3cce3c4`, sent as an LF `git archive` (`fc632f31…`) and verified file by
    file by SHA-256 (879 files). The archive has no CR in `configs/`, `src/`, or `scripts/`; a
    few documentation and requirements files are stored with CRLF in git itself and are not
    read by the run.
  - **Data.** No data file was sent. The three pilot P train-only `records.csv` copies and the
    pilot P outputs are symlinked from `~/workspace/capsprom_modeling_pilot_p_v1`; the copies
    match R-229 (`dde9d56e…`, `053e0ba9…`, `6e0a9c6a…`). No test row and no acquired RegulonDB
    file is on the host.
- **Plan.** `prepare` wrote 144 units of 5 fold jobs (`plan_state.json` `bc1ea5a3…`), pinning
  config `be921b31…` and the three records files.
- **Start.** 23:26:31 UTC, `run_sweep.sh` under `nohup setsid` (python pid 1204128) on the RTX
  3060, log `logs/run.log`, exit code to `logs/exit_code`. Registered in
  `manifests/remote_jobs.json` as `capsprom-lr-batch-sweep-v1`. At 23:28:08 UTC, 7 of 720 jobs
  were completed. The A0 import from pilot P happens when the run reaches the reference cell
  and is checked in the outcome entry.
- **Next.** When the run ends: bring back `plan_state.json` checksum-verified, run `summarize`,
  log the result, and then the screening v2 release (R-238, R-240) can be authorized. Host disk
  had 43 GB free at start.

## R-243 · 2026-11-18 · Learning-rate by batch-size sweep outcome

- **Check (project owner, 2026-11-18, "Status em bioserver03", then "Sim, trazer").** At 09:43:49
  UTC the run had ended: `exit=0` at 03:47:23 UTC after 4 h 20 min 51 s (about a third of the
  R-231 estimate), peak resident memory 1.8 GB, GPU idle. `logs/exit_code` holds 0.
- **Return.** `plan_state.json` (`21aa3b96…`) was copied to
  `outputs/remote_snapshots/capsprom_lr_batch_sweep_v1/` (ignored path) and matched the host hash.
  All 720 fold jobs are `completed`: 675 trained and 45 imported from pilot P A0, so every
  reference-cell job passed the equivalence rule of R-231.
- **Summary.** `scripts/run_lr_batch_sweep.py summarize` (`summary.json` `d9c6ed9a…`). Values in
  F-214. Descriptive reading, fixed in R-231 as selecting nothing:
  - The best learning rate depends on the dataset. At 1e-3 the small *C. pneumoniae* set collapses
    in 20 of 60 folds, while *E. coli* has its best cells there (0.802 to 0.821).
  - *P. putida* is nearly flat (0.376 to 0.396) and peaks at 3e-5; at higher rates its best epoch
    falls to 2 to 6.
  - The reference cell (1e-4, 64) is within 0.01 of the best cell in two datasets and 0.033 below
    in *E. coli*.
  - Larger batches need larger learning rates to reach the same epoch count, as expected from the
    number of updates per epoch (F-150).
- **Use.** The scores may be read beside the G3 screening analysis (E2). They enter a G3 study
  only if its contract declares it before any trial (R-231). The screening ranges of R-152
  (learning rate 1e-5 to 1e-3, batch 16 to 128) already cover the grid; the collapse at 1e-3 on a
  small dataset is expected to appear in screening points too and is reported, not filtered.
- **Registry.** `capsprom-lr-batch-sweep-v1` in `manifests/remote_jobs.json` is now `completed`.
- **Host.** Outputs and checkpoints stay in `~/workspace/capsprom_lr_batch_sweep_v1`; the pilot P
  data are links and were not copied. Host disk has 30 GB free (94% used). Removal of the pilot P
  and sweep checkpoints and of the train-only copies is an owner decision.
- **Next.** The screening v2 release (R-238) can be authorized: its start condition (R-240) is met.
- **State.** No contract, config, gate, dataset, or partition changed.

## R-244 · 2026-11-18 · Host disk freed and G3 screening v2 authorized

- **Host disk (owner decision, 2026-11-18, "Remover as três").** bioserver03 had 30 GB free and
  screening v2 needs about 30 GB of checkpoints (about 20 MB per fit, measured on the sweep). The
  checkpoint files (`*.pt`) of three finished runs were deleted, after each host
  `plan_state.json` matched its local copy:
  - final-fit pilot (`4ec4f550…`, R-189): 1,260 files, 11.5 GB;
  - modeling pilot P (`5f164ef1…`, R-239): 630 files, 6.7 GB;
  - learning-rate by batch-size sweep (`21aa3b96…`, R-243): 1,350 files, 14.1 GB.

  Plans, per-job states, block scores, and logs stay; the pilot P train-only copies stay. None of
  these checkpoints feeds a later step: E10 and the C sensitivity retrain or use the checkpoints
  of their own runs. The disk then had 60 GB free (86% used).
- **Decision (project owner, 2026-11-18, "Autorizar e rodar").** The screening v2 release
  `configs/capsprom_g3_screening_v2_release_v1.yaml` (R-238) is authorized: status `authorized`,
  `screening_enabled` true. It opens only that gate of screening v2 (`2f30c4cc…`). Its start
  condition (R-240) is met: pilot P and the sweep have finished.
- **Execution.** A new host folder with the committed code as an LF git archive verified file by
  file, and the 23 materialized training files and fold manifests of contract v2, each checked
  against the R-237 record (`40fc34b8…`). No test file, `records.csv`, or acquired file is sent.
  Transfer hashes and the start are logged in the next entry.

## R-245 · 2026-11-18 · Durable storage on bioserver03 moves to /mnt/nupeb/dprom

- **Decision (project owner, 2026-11-18).** From now on, durable project storage on bioserver03 is
  `/mnt/nupeb/dprom`. `~/workspace` may still be used to speed up running jobs, but data and
  outputs persist on the data partition.
- **Check.** `/mnt/nupeb/dprom` exists, is owned by the project user and writable, and sits on
  `/dev/mapper/vg0-Users` (ext4, 7.3 TB, 4.4 TB free). The root filesystem holding `~/workspace`
  had reached 94% before R-244.
- **Changes.** `docs/remote_job_operations.md` gains a storage section. Remote usage policy v3 is
  not edited; its successor carries the rule when the policy is next versioned.
- **Effect on screening v2 (R-244).** Its run folder is `/mnt/nupeb/dprom/capsprom_g3_screening_v2`,
  so its training copies, plan, checkpoints, and MLflow store persist there from the start. The
  release fixes outputs relative to the run folder, so it is unchanged.
- **Earlier folders.** `capsprom_final_fit_pilot_v1`, `capsprom_modeling_pilot_p_v1`,
  `capsprom_lr_batch_sweep_v1`, and the data-stream folders stay in `~/workspace` until the owner
  decides to move or remove them.
- **State.** No contract, config, gate, dataset, or partition changed.

## R-246 · 2026-11-18 · Screening v2 first start failed before training; runner fix

- **Transfer (R-244, R-245).** Run folder `/mnt/nupeb/dprom/capsprom_g3_screening_v2` on bioserver03.
  One bundle (`799bc9d3…`) held the LF `git archive` of commit `452c5b8` and the 23 training files
  and 23 fold manifests of contract v2. Each data file was checked locally against the R-237 record
  before bundling, and all 925 files were verified on the host by SHA-256. No test file is on the
  host.
- **Plan.** `prepare` wrote 1,472 jobs for 23 datasets (`plan_state.json` `a0b56bad…`).
- **Failed start.** Launched at 10:33:37 UTC; exited 1 at 10:34:20 UTC on the first job with
  `KeyError: 'fixed_axes'`. Screening v2 declares `sample.same_as: screening_v1` and lists no fixed
  axes, but `point_contract` read them from the config itself. No model was built or trained; the
  first job stays `running` in the plan and is retried by the queue. This is an infrastructure
  failure under R-121 rule 1 (same configuration, reason recorded). The config tests had not built
  a v2 point contract, so the gap was not caught before transfer.
- **Fix.** `g3_screening.resolved_config` resolves `same_as: screening_v1` by reading the fixed axes
  from the pinned v1 config after checking its hash (`84d9b6fa…`); the approved v2 config, its hash,
  and the release are unchanged. A new test builds the point contract of all 64 points from v2 and
  checks it equals the contract from v1.
- **Restart.** The host code is replaced by the commit that adds this entry, verified file by file;
  data, plan, and MLflow store stay. The restart is logged in the next entry.

## R-247 · 2026-11-18 · Screening v2 restarted

- **Code.** Commit `9f4ebe3` (R-246), sent as an LF `git archive` (`5ee32fbf…`) and extracted over the
  code of the run folder; all 879 code files verified by SHA-256, and the 46 data files re-verified
  against the transfer sums. The attempt-1 log and exit code are kept as `logs/run_attempt1.log` and
  `logs/exit_code_attempt1`.
- **Start.** 10:37:46 UTC in `/mnt/nupeb/dprom/capsprom_g3_screening_v2`, `run_screening.sh` under
  `nohup setsid` (python pid 1208472), exit code to `logs/exit_code`. The job left `running` by
  attempt 1 completed first. At 10:38:46 UTC: 1 of 1,472 jobs completed, GPU at 97%.
- **Registry.** `capsprom-g3-screening-v2` in `manifests/remote_jobs.json`, with the persistent run
  folder.
- **Next.** When the run ends: return `plan_state.json` and the MLflow store checksum-verified, then
  the joint analysis with screening v1, which still needs its own materialization and release.

## R-248 · 2026-11-23 · Screening v2 outcome

- **Check (project owner, 2026-11-23, "status atual", then "Sim, trazer").** At 12:28:41 UTC the run
  had ended: `exit=0` at 2026-11-19 09:43:19 UTC after 23 h 5 min 33 s, peak resident memory 2.3 GB;
  `logs/exit_code` holds 0. The run folder holds 31 GB on `/mnt/nupeb/dprom`.
- **Return.** `plan_state.json` (`ac6b3ab6…`) and `mlflow.db` (`731f7cd5…`) were copied to
  `outputs/remote_snapshots/capsprom_g3_screening_v2/` (ignored path) and matched the host hashes.
- **Jobs.** 1,468 completed and 4 failed with CUDA out of memory (s40 on iPro-MP 02, 13, 17; s49 on
  iPro-MP 02). They are kept and not rerun (screening failure rule; out of memory is not rerun
  under the same configuration, since it would fail again on the same GPU). s40 and s49 enter the
  joint analysis with 20 and 22 of 23 iPro-MP scores, and this is reported.
- **Result.** F-215, descriptive. The learning rate is the axis most associated with the
  per-configuration median (rank correlation +0.71), in line with the sweep (F-214); the other axes
  show weak associations.
- **Next.** The joint analysis that applies rule A of M-17 needs screening v1 on the 13 datasets,
  which still needs its materialization under contract v1 and its own authorized release.
- **Registry.** `capsprom-g3-screening-v2` in `manifests/remote_jobs.json` is now `completed`.
- **State.** No contract, config, gate, dataset, or partition changed.

## R-249 · 2026-11-23 · Screening v1 releases (drafts)

- **Request (project owner, 2026-11-23, "Sim, rascunhar").** Draft what screening v1 needs to run,
  so that the joint analysis under rule A of M-17 can cover all 36 datasets.
- **Materialization release.** `configs/prokaryotic_orig_common_training_v1_materialization_release_v1.yaml`,
  every gate false. Once authorized it opens only `materialization_enabled` of contract v1
  (`dd0fe1ec…`): the 13 datasets, locally, into `data/interim/prokaryotic_orig_common_training_v1`.
  The records, collection ids, and writer equal those of contract v2, so each file is expected to
  equal its R-237 counterpart; the run reports the comparison and keeps a hash record.
- **Screening release.** `configs/capsprom_g3_screening_v1_release_v1.yaml`, gate false. Once
  authorized it opens only `screening_enabled` of screening v1 (`84d9b6fa…`): 832 fold-0 fits on
  bioserver03 in `/mnt/nupeb/dprom/capsprom_g3_screening_v1` (R-245), about 3 to 5 GPU hours scaled
  from screening v2. Only the 13 training files and fold manifests go to the host, checked against
  the materialization record; the CNNProm *E. coli* file holds training rows only (R-152, R-172).
  Operations, registry, and retention follow screening v2.
- **Tests.** `tests/test_g3_screening_config.py` checks that both releases pin contract v1, that the
  screening release pins screening v1, and that each checker refuses its draft and accepts the same
  release with only its gate open.
- **State.** Nothing materialized, sent, or run. No contract, config, gate, dataset, or partition
  changed.

## R-250 · 2026-11-23 · Screening v2: the four out-of-memory jobs rerun

- **Decision (project owner, 2026-11-23, "Rodar de novo os 4").** This replaces the "kept and
  not rerun" point of R-248. The four jobs that failed with CUDA out of memory are rerun with the
  same code and configuration. Under R-121 rule 1, out of memory is an infrastructure failure, and
  the reason is recorded.
- **Diagnosis.**
  - **Points.** s40 and s49 have the largest primary-capsule sets of the sample. s40, for
    example, has stride 1, kernel 5, and 63 channels of dimension 13, about 4,100 primary
    capsules, with 5 routing iterations and full routing gradients.
  - **Where it failed.** Validation passes the whole fold in one forward pass. s40 on iPro-MP
    02 completed and saved epoch 1, then failed in epoch 2. The other three failed during
    epoch 1, before any state was written.
  - **Fragmentation.** Every message shows 2.8 to 3.7 GB reserved by PyTorch and unallocated,
    against requests of 2.9 to 3.5 GB. That is fragmentation of free memory, not a model that
    cannot fit.
  - **Bias if left failed.** The losses fall on the largest datasets and the highest-capacity
    configurations, so they are not missing at random.
- **Rerun.**
  - **Plan.** In the run folder on bioserver03, the four jobs were reset from `failed` to
    `pending`. Each keeps its error in `previous_failures`. The previous plan (`ac6b3ab6…`) is
    kept as `logs/plan_state_before_oom_rerun.json`, and the reset plan is `cd67fe9c…`.
  - **Code.** The host code still matches commit `9f4ebe3`.
  - **Change.** The only difference is the allocator setting
    `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, which changes memory layout and no
    arithmetic.
  - **Resume.** s40 on iPro-MP 02 resumes from its saved epoch-1 state through the engine's
    exact resume. The other three start from the beginning.
  - **Run.** Started at 12:34:13 UTC through `run_oom_rerun.sh`. The attempt-2 log and exit code
    are kept as `logs/run_attempt2.log` and `logs/exit_code_attempt2`.
- **Fallback.** If a job fails again, validation would be evaluated in chunks. That is a code
  change and would come only after a numerical-equivalence test and owner approval.

## R-251 · 2026-11-23 · Contract-v1 materialization authorized

- **Decision (project owner, 2026-11-23, "Autorizar e rodar").** The release
  `configs/prokaryotic_orig_common_training_v1_materialization_release_v1.yaml` (R-249) is authorized:
  status `authorized`, `materialization_enabled` true. It opens only that gate of contract v1
  (`dd0fe1ec…`), locally. The run, its hash record, and the comparison with R-237 are logged in the
  next entry.
- **Not affected.** The screening v1 release stays closed. The GPU on bioserver03 is held by the
  rerun of R-250, which this local step does not touch.

## R-252 · 2026-11-23 · Contract v1 materialized (13 datasets, local)

- **Run.** This workstation (WSL), commit `bd7adad`, 12:57:06 to 12:57:17 UTC, through
  `scripts/run_g3_screening.py materialize --contract configs/prokaryotic_orig_common_training_v1.yaml
  --release <release of R-251>`. Every `records.csv` passed its contract hash before any write.
  Nothing was sent to a host.
- **Result.** 13 folders under `data/interim/prokaryotic_orig_common_training_v1` (ignored by git):
  28,981 training and 7,247 test rows. All 39 files (training, test, fold manifest) are byte-equal to
  their contract-v2 counterparts of R-237, as R-249 expected. The hash record is
  `manifests/provenance/prokaryotic_orig_common_training_v1_materialization/materialization.json`
  (`ec543d6c…`).
- **Next.** The screening v1 release (R-249) waits for its authorization and for the GPU, which the
  rerun of R-250 holds.
- **State.** Training, final fits, and test evaluation stay closed. No other contract or gate changed.

## R-253 · 2026-11-23 · Screening v2 out-of-memory rerun outcome

- **Run (R-250).** It ended at 12:51:56 UTC with exit 0, 17 min 43 s after its start at
  12:34:13 UTC, and the GPU is idle. All four jobs completed and none failed again:
  - s40 on iPro-MP 02 resumed from its epoch-1 state;
  - the other three trained from the start.

  `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` was enough, so chunked validation was
  not needed.
- **Return.** `plan_state.json` (`a5bbe463…`) and `mlflow.db` (`75748e35…`) were copied to
  `outputs/remote_snapshots/capsprom_g3_screening_v2/` (ignored path) and matched the host
  hashes. The 1,468-fit copies of R-248 moved to `attempt2/` in the same folder. The plan
  holds 1,472 of 1,472 jobs `completed`, and each rerun job keeps its earlier error in
  `previous_failures`.
- **Summary (F-216).** `scripts/summarize_g3_screening.py` (new, committed) gives the
  descriptive summary of F-215, recomputed on all 1,472 fits.
  - **Reproducibility.** F-215 has no recorded procedure. On the 1,468-fit plan, the script
    reproduces F-215's counts, ranges, quartiles, and learning-rate correlation (+0.71). The
    other axis correlations differ by up to 0.03.
  - **What changes.** Only the medians of s40 and s49 (−0.004 each) and the axis
    correlations, by at most 0.02. The reading of F-215 holds: learning rate is the axis
    most associated with the configuration median, and the others are weak.
  - **F-215.** It stays as written for the 1,468-fit state.
- **Registry.** The `capsprom-g3-screening-v2` entry of `manifests/remote_jobs.json` records
  the rerun, its finish time, and the new result hashes.
- **Next.** The joint analysis with screening v1 (rule A of M-17) uses the 1,472-fit plan.
- **State.** No contract, config, gate, dataset, or partition changed.

## R-254 · 2026-11-23 · Screening v1 authorized

- **Decision (project owner, 2026-11-23).** "If the other job has finished and the GPU is free, I
  authorize." Checked on bioserver03 at 13:07:13 UTC: the out-of-memory rerun of R-250 ended with
  `exit=0` at 12:51:56 UTC, all 1,472 screening v2 jobs are completed (R-253), and the GPU had no
  process (0%, 1 MiB).
- **Release.** `configs/capsprom_g3_screening_v1_release_v1.yaml` (R-249) is now `authorized`, with
  `screening_enabled` true. It opens only that gate of screening v1 (`84d9b6fa…`).
- **Execution.** Run folder `/mnt/nupeb/dprom/capsprom_g3_screening_v1` (R-245); the committed code as
  an LF git archive and the 13 training files and fold manifests of contract v1, each checked against
  the R-252 record (`ec543d6c…`), verified on the host by SHA-256. Transfer hashes and the start are
  logged in the next entry.

## R-255 · 2026-11-23 · Screening v1 transferred and started

- **Transfer (R-254).** Run folder `/mnt/nupeb/dprom/capsprom_g3_screening_v1` on bioserver03. One
  bundle (`2ed973d8…`) held the LF `git archive` of commit `3b5247b` and the 13 training files and
  13 fold manifests of contract v1, each checked locally against the R-252 record before bundling.
  All 909 files were verified on the host by SHA-256. No test file is on the host; the CNNProm
  *E. coli* file holds training-partition rows only (R-152, R-172).
- **Plan.** `prepare` wrote 832 jobs for 13 datasets (`plan_state.json` `b573be25…`).
- **Start.** 13:08:17 UTC, `run_screening.sh` under `nohup setsid` (python pid 1252098), exit code to
  `logs/exit_code`. At 13:09:02 UTC the first job was running and the GPU was at 95%. Registered as
  `capsprom-g3-screening-v1` in `manifests/remote_jobs.json`.
- **Next.** When the run ends: return `plan_state.json` and the MLflow store checksum-verified, then
  the joint analysis of screenings v1 and v2 under rule A of M-17 over all 36 datasets.

## R-256 · 2026-11-23 · Faster A2: the stem as a 1D convolution

- **Request (project owner, 2026-11-23, "Gere uma nova implementação como sugerido").** Write a
  faster implementation of A2 than the one pilot P ran.
- **Cause (F-217).** The cause is the input gradient of the 2D stem convolution with a
  height-16 kernel under deterministic cuDNN. The `nn.Embedding` backward, suspected in
  R-227, is not the cause: a dense one-hot product was tried first and was just as slow.
- **Code.** `capsprom_embed_k2_fast` in `src/capsprom/models/capsprom_variants.py`.
  - It computes the stem as `conv1d` over the 16 embedding channels with the trunk's own
    weights. `Conv2d(1, F, (C, k))` on `[B, 1, C, L]` is the same function.
  - Its parameters and initialization are identical to A2. Outputs and gradients agree up to
    the summation order of the convolution algorithms (tests, about 1e-6).
- **Why a new name.** `capsprom_embed_k2` is unchanged, so pilot P (R-227, F-213) stays
  reproducible. The new name is not in the pilot P contract.
- **Use.** For any later arm with trainable layers before the stem: A2 in E9, R3c, and
  trinucleotide tokens.
- **Tests and checks.** The variant tests and `make check` pass.
- **State.** No contract, config, gate, run, or dataset changed. The benchmarks used synthetic
  tensors only.

## R-257 · 2026-11-23 · Screening v1 interrupted by a host reboot and resumed

- **What happened.** bioserver03 restarted at 13:32 UTC (`uptime -s`); the screening process was gone,
  with no exit code. The plan was last written at 13:31:04 UTC with 58 of 832 jobs completed and 1
  running. The previous boot's journal ends at 13:20:51 UTC with no shutdown sequence, and
  unattended-upgrades had nothing to install that day, so the cause looks like an abrupt stop (power
  or hardware), not an update; it is not confirmed. SSH from this workstation failed once with
  "No route to host" while the host was down.
- **Resume.** After the reboot the GPU driver (580.178.04) and CUDA in the run environment were
  available, and the code and data files re-verified against the transfer sums. The plan
  (`2920f524…` at resume) was left unchanged, and `run_screening.sh` was relaunched at 13:36:29 UTC
  (python pid 2299); the attempt-1 log is `logs/run_attempt1.log`.
- **One corrupted checkpoint.** The job that was running at the reboot (s04 on CDBProm
  *M. tuberculosis*) failed on resume with "PytorchStreamReader failed reading zip archive: failed
  finding central directory": its checkpoint file was cut off by the stop. This is an infrastructure
  failure under R-121 rule 1. Once the queue ends, that one job is reset to `pending` with its error
  kept, the corrupted checkpoint is moved to `logs/` as evidence, and the job is rerun from epoch 1
  with the same configuration and seed, as in R-250. Nothing is changed while the queue runs.
- **Registry.** `capsprom-g3-screening-v1` keeps status `running` with the new pid and a note.

## R-258 · 2026-11-23 · Recon training contract (DEP-8) and eligibility manifest v7 drafted

- **Owner decisions (project owner, 2026-11-23, interactive session).** They were taken before any
  model was trained on a `recon` build and before any test result exists.
  - **Eligibility.** Manifest v6 admits the 36 `recon-genomic-v3` identities for pretraining and the
    zero-shot panel only. A new manifest v7 adds the use `global_configuration_recon_secondary`
    and changes nothing else.
  - **Scope of the contract.** Data and training only: records, partitions, folds, seeds, the epoch
    and final-fit rules, and reports. M-18a to M-18f and M-19b to M-19e stay with the E15 and E16
    study contracts.
  - **Datasets.** All 36, with the primary (30) and sensitivity (6) scopes of protocol v6.
  - **E. coli host.** The two local-only *E. coli* `recon` panels may go to bioserver03 under the
    limits of R-172: training and test panels only, never an acquired RegulonDB file, and only
    after the run is authorized.
  - **Sensitivities.** Each final fit also scores the `orig-common-v1` test partition of its own
    dataset, compared only on shared positives (R-185); descriptive. The rule (ii) sensitivity is
    reported (R-182, F-209).
- **Files.** `configs/dataset_eligibility_manifest_v7.yaml` and
  `configs/prokaryotic_recon_training_v1.yaml`, both `draft_pending_owner_approval`. The contract
  pins each identity by the `build_manifest_sha256` of manifest v6; each build manifest pins its
  `records.csv`. It takes seeds, epoch rule, final-fit rule, and G1 settings from
  `configs/prokaryotic_orig_common_training_v2.yaml`. The contract records the manifest-v7 hash
  only after approval.
- **State.** No build, dataset, state, run, or gate changed. Every execution gate is false.

## R-259 · 2026-11-23 · Eukaryotic 251-nt protocol (DEP-5) drafted

- **Owner decisions (project owner, 2026-11-23, interactive session).** They were taken before any
  eukaryotic model was trained on builds v5 or reconstructed v3 and before any test result exists.
  - **Primary reading.** The reconstructed v3 identity is the primary reading. The orig v5
    identity is reported beside it on matched records, to measure the provenance asymmetry of
    F-162.
  - **Settings.** Local and cluster-out transfer, both descriptive: three organisms give three
    clusters, below the minimum of R-121.
  - **Search.** G3 is searched per dataset in a frozen 251-nt space. A 251-nt Sobol screening fixes
    the space first, and K is fixed after that screening from measured cost.
  - **Model groups.** G3, G1 `cnnprom_table2`, G1 S1 `cnnprom_usual`, and G0, beside the R-225
    references.
  - **Clusters.** Human, mouse, and *Arabidopsis*. A eukaryotic exclusion ledger is required for the
    pools, because orthologous human and mouse promoters can align.
  - **Pool negatives.** The primary pools use the reconstructed v3 records. A single source with a
    single construction rule removes the reason for the prokaryotic ban (R-163). Asked whether both
    kinds of negatives could be built and compared, the owner chose genomic GC-matched 251-nt
    controls from a new build as a predeclared sensitivity. Those controls also form a descriptive
    local test panel.
- **Files.** `specs/eukaryotic_protocol.md` and `configs/eukaryotic_evaluation_protocol_v1.yaml`,
  both `draft_pending_owner_approval`. Once approved, the protocol replaces protocol v4 for the five
  eukaryotic datasets. The protocol carries `specs/eukaryotic_annotation_covariates.md` (R-225).
- **Still needed, each authorized separately.**
  - the eukaryotic eligibility and dependency manifests;
  - the exclusion contract and its residual audit;
  - the 251-nt control build and its audit;
  - the 251-nt CapsProm reference (M-13);
  - the 251-nt screening;
  - the local and transfer training contracts.
- **State.** No build, dataset, state, run, or gate changed.

## R-260 · 2026-11-23 · DEP-8 and DEP-5 drafts approved

- **Decision (project owner, 2026-11-23, "Aprovar os dois").** The drafts of R-258 and R-259 are
  approved as written. No model output or test result informed them.
  - `configs/dataset_eligibility_manifest_v7.yaml`: status `reviewed`, SHA `4cbb6425…`.
  - `configs/prokaryotic_recon_training_v1.yaml`: `design_approved_execution_blocked`. It now pins
    manifest v7 by hash, and `owner_contract_approval` is true.
  - `configs/eukaryotic_evaluation_protocol_v1.yaml` and `specs/eukaryotic_protocol.md`:
    `design_approved_execution_blocked`, with `owner_protocol_approval` true. They replace
    evaluation protocol v4 for the five eukaryotic datasets.
- **State.** Every execution gate stays false. No build, dataset, state, or run changed.
- **Next, each authorized separately.**
  - the E15 and E16 study contracts;
  - for E13: the eukaryotic manifests, the exclusion contract, the 251-nt control build, the M-13
    reference, and the 251-nt screening.

## R-261 · 2026-11-23 · E15 study contract drafted (M-18a to M-18f, M-19d)

- **Owner decisions (project owner, 2026-11-23, interactive session).** No `recon` model has been
  trained and no test result exists.
  - **M-18a, weights.** Equal weight per dependency cluster, then per dataset inside the cluster.
    The 30 primary datasets fall in 24 clusters. Clusters with several datasets share one weight:
    `graphpro-v3-campylobacter` has 4 datasets, `enteric-cross-source` 3, and
    `bacillus-cross-source` 2.
  - **Objective scope.** Only the 30 primary datasets enter the objective. The 6 sensitivity
    datasets get the lock and are reported apart.
  - **M-18b, scale.** The sampler and the lock use the weighted mean of raw inner MCC. Per-dataset
    regret is reported beside it.
  - **M-18c, pruning.** The local rule (D5, R-149) applies: fold rungs 2, 4, and 5, median of
    earlier trials, and the first 10 trials never pruned. A rung closes only when its fold is
    done on all 30 datasets, and the rule reads the weighted score.
  - **M-18d, space.** The owner asked how the space is fixed. The G3 screenings run on `orig` data,
    whose source negatives differ from the `recon` controls, so the owner chose a screening of its
    own on `recon`. It reuses the 64 Sobol configurations of screening v1 on fold 0 of the 30
    primary datasets (1,920 fits, training rows only). Rule A of M-17 then reads the weighted
    score instead of the median across datasets. The local G3 space is not reused.
  - **M-18d, budget.** K = 50.
  - **M-18e, status.** Secondary, with its own Holm family.
  - **M-18f, scope.** The owner asked what the two readings change, and chose the narrow one:
    "recon only" applies to the global setting alone. The local, transfer, and zero-shot settings
    keep their approved data.
  - **M-19d, contrasts.** Three contrasts enter the E15 Holm family: against the optimized CNN
    (E16), against `cnnprom_usual`, and against the matched CNN G2a. The third needs D3 (M-7)
    before the execution release.
- **File.** `configs/capsprom_global_recon_study_v1.yaml`, `draft_pending_owner_approval`. It pins
  the `recon` training contract (`0d8d3e19…`) and manifest v7. Stage 1 is the screening, stage 2
  the TPE study, and stage 3 the final fits with a single test scoring per panel. The frozen
  global space goes into a successor of this contract, after the screening analysis.
- **Proposal carried forward.** E16 also screens on `recon`, so that both groups get equal budget
  (R-147).
- **State.** No run, materialization, state, or gate changed.

## R-262 · 2026-11-23 · E15 study contract approved

- **Decision (project owner, 2026-11-23, "Aprovar e commitar").** The draft of R-261 is approved
  as written. `configs/capsprom_global_recon_study_v1.yaml` (SHA `73ae6aa1…`) is now
  `design_approved_execution_blocked`, with `owner_study_approval` true.
- **State.** Every other gate stays false. No run, materialization, or state exists.
- **Next, each authorized separately.**
  - a multi-dataset search runner, and the materialization of the 36 `recon` datasets;
  - the stage-1 screening release, its analysis, and the frozen global space;
  - the E16 study contract (M-19b, M-19c), and D3 (M-7) for contrast E15-3.

## R-263 · 2026-11-23 · E16 study contract and decision D3 drafted (M-19b to M-19e, M-7)

- **Owner decisions (project owner, 2026-11-23, interactive session).** No G3 or CNN test result
  exists.
  - **D3 (M-7), G2a form.** The matched CNN of a CapsProm configuration keeps the stem and the
    primary-capsule convolution as a plain convolution. Only routing and the output capsules are
    replaced, by the CNNProm dense head, so the difference measures the capsule mechanism.
  - **D3, matching.** The owner's own wording sets three parts:
    - the primary reading matches parameters within 5% through the dense width;
    - a dense-128 variant is a predeclared sensitivity;
    - an overfitting diagnostic (train against inner-validation MCC gap and selected epoch) is
      reported for both.

    "Capsules help" holds only if it holds against both CNNs. For the reference configuration the
    matched CNN has 869,986 parameters against 869,888 (dense 32). The dense-128 variant has about
    1.68 million.
  - **M-19b, space.** 1 or 2 layers; per layer, filters 32 to 512, odd kernels 5 to 21, pool in
    {0, 2, 4, 8, 12}, and stride in {1, 2, 3}; dense 16 to 256; learning rate 1e-5 to 1e-3; batch
    in {16, 32, 64, 128}; no dropout. The space contains `cnnprom_usual`, both prokaryotic Table 2
    architectures, and the matched CNN of the reference.
  - **Screening.** As E15 stage 1: a new 64-point Sobol sample (seed 2026112301) on fold 0 of the 30
    primary `recon` datasets.
  - **Starting trials.** If a starting trial falls outside the rule-A ranges, the frozen space is
    extended to include it, as M-19 requires.
  - **M-19c.** Rules A and B of M-17 with δ = 0.01.
  - **M-19e.** Read as the global setting on `recon` only (M-18f).
  - **Comparison with `cnnprom_usual`.** E16's own comparison against `cnnprom_usual` is
    descriptive. Its lock enters the E15 Holm family as the comparator of E15-1.
- **File.** `configs/cnn_global_recon_study_v1.yaml`, `draft_pending_owner_approval`. It pins the
  E15 contract (`73ae6aa1…`) and the `recon` training contract.
- **Pending.**
  - a stride extension of `CnnPromLayered`, which is identical at stride 1;
  - the sample generator;
  - the shared multi-dataset search runner;
  - the screening release.
- **State.** No run, state, or gate changed.

## R-264 · 2026-11-23 · E16 study contract and decision D3 approved

- **Decision (project owner, 2026-11-23, "Aprovar e commitar").** The draft of R-263 is approved as
  written. `configs/cnn_global_recon_study_v1.yaml` (SHA `300f8562…`) is now
  `design_approved_execution_blocked`, with `owner_study_approval` true. D3 (M-7) is decided as
  its `matched_cnn_rule_d3` block, for E15-3 and E4.
- **Side-session relay.** Before the approval, a side session sent a D3 proposal that the owner had
  approved for relay. It matches the draft on form, matching, the dense-128 sensitivity, and the
  training-only diagnostic. The draft's diagnostic also covers the dense-128 CNN.
- **State.** Every other gate stays false. No run or state exists.
- **Next, each authorized separately.**
  - the stride extension of `CnnPromLayered`;
  - the CNN Sobol sample generator;
  - the shared multi-dataset search runner;
  - the materialization of the 36 `recon` datasets and the two screening releases.

## R-265 · 2026-11-23 · Stride in the layered CNN and the conditional E16 sample mapping

- **Code.** `CnnPromLayeredConfig` accepts a fourth layer value, the stride, with default 1. A
  stride-1 layer is stored in the three-value form, so earlier state hashes and checkpoint keys are
  unchanged. The output length is ⌊(L − k)/s⌋ + 1 before pooling. The matched CNN of the reference
  (R-263) builds with 869,986 parameters.
- **Finding.** `scripts/generate_cnn_global_screening_sample.py` first mapped each Sobol dimension
  independently. With that mapping, 22 of the 64 points, all two-layer, had no output at 81 nt,
  because large pools and strides consume the window. That would leave 10 usable two-layer points.
- **Decision (project owner, 2026-11-23).** Conditional mapping. The axes and ranges of the
  approved space are unchanged; only combinations without output are excluded.
  - When a second layer follows, layer 1 must leave at least 5 positions, the smallest kernel.
  - Kernel, stride, and pool are then drawn, in that order, from the values valid for the length
    left.
  - The same rule constrains the TPE sampler of stage 2.
- **Sample.** All 64 points are valid, 32 with one layer and 32 with two (seed 2026112301). The
  configurations enter the successor contract with the stage-1 release.
- **State.** No contract, state, run, or gate changed.

## R-266 · 2026-11-23 · Search runner core and recon materialization

- **Design choices (project owner, 2026-11-23, interactive session).**
  - **Sampler.** Optuna, added as a dependency: `optuna==5.1.0` and `colorlog==6.12.0` in the
    py313 lock and `optuna>=5.1` in `requirements/base.txt`. bioserver03 needs the same install
    before the first search release.
  - **State.** A JSON ledger, rewritten atomically after each fit, is the source of truth. On
    resume the study is rebuilt and the ledger is replayed, and a divergent `ask` stops the run.
  - **Parametrization.** TPE samples the unit cube, decoded by the same mapping as the screening
    samples. Starting trials enter at the centre of their bins.
  - **Scope.** The search core and the recon materialization. The command-line layer and the
    releases come later.
- **Code.**
  - `src/capsprom/search_spaces.py`: CapsProm and CNN spaces on the cube. The CapsProm decoder
    equals the screening v1 mapping. The CNN generator now uses `CnnSearchSpace` and its output
    is unchanged, byte for byte.
  - `src/capsprom/search.py`: one sequential study over one or several datasets, with these rules:
    - cluster weights (M-18a);
    - rungs 2, 4, and 5 that close only when the fold is done on every dataset;
    - median pruning after the S start-up trials;
    - failed fits recorded and not retried;
    - lock rule B and per-dataset regret.

    With one dataset of weight 1 it is also the local search of E3.
  - `src/capsprom/recon_global.py`:
    - recon materialization pinned by the build-manifest hash and then the records hash, behind
      the materialization gate or an exact release;
    - `ReconFit` for real inner fits, CapsProm or CNN;
    - the fold-0 screening plan and its weighted scores.
- **Verification.**
  - A study interrupted every 7 fits ends with the same ledger as an uninterrupted one.
  - The reference CapsProm has 869,888 parameters and the matched CNN 869,986; both are
    reachable in their spaces.
  - Real CPU fits drive the screening and the search on a synthetic recon build.
  - `make check` passes (644 tests).
- **State.** No contract, materialization, run, or gate changed. No `recon` data was materialized.

## R-267 · 2026-11-23 · Command-line layer of the global recon studies

- **Scope.** `scripts/run_global_recon_study.py` drives E15 and E16 from their study contracts
  with four subcommands: `materialize`, `screen`, `search`, and `report`. The project owner
  asked for it in this session ("Commit e CLI"). No release was written and no gate changed.
- **Gates.** Each training step opens only through its gate or an exact release. The release
  must name the contract hash and open that one gate alone:
  - `materialize` uses `materialization_enabled` of the training contract;
  - `screen` uses `screening_enabled` of the study contract (`scope.study_contract_sha256`);
  - `search` uses `search_enabled` of the study contract.

  This follows the G3 screening, where the study gate alone opens its fits. `report` reads the
  state files and trains nothing.
- **What the study loader checks and derives** (`recon_global.load_study`).
  - It checks the hashes of the training contract, the dependency manifest v5, and, for E16, the
    E15 contract.
  - It refuses a study and an E15 contract that pin different training contracts.
  - Datasets are the 30 primary identities, weighted by cluster (24 clusters).
  - The model comes from `study.experiment`: E15 is CapsProm and E16 is the layered CNN.
  - Seed 42, `selection_seed`, the rungs, K, and S come from E15. E16 reads its own `trials_k`,
    its own `startup_trials_s`, and its four starting trials. Training settings are maximum
    epochs 50, patience 15, runner version 7 as in the G3 screening, and device `cuda` by
    default.
  - E15 screens the 64 configurations of `capsprom_g3_screening_v1`.
  - E16 needs `stage_1_screening.configurations`, and both studies need
    `stage_2_search.frozen_space` (the field values of the space). These blocks belong to the
    successor contracts, so the CLI refuses the current v1 contracts for those steps.
  - E15 reads optional trial-0 points from `stage_2_search.starting_configurations` of its
    successor.
- **Outputs and tracking.**
  - Outputs go to `outputs/<study file stem>/{screening,search}`; the loader refuses an
    `execution.output_root` that differs.
  - Each fit has one MLflow run in `outputs/<study file stem>/mlflow.db`, which matches
    E15's `tracking_uri`. The run is keyed by configuration, identity, and fold, so a resumed
    fit reuses it.
  - Each run is tagged with the study, training contract, and release hashes. Its run id is
    written beside the fit result.
- **Verification.**
  - Both approved contracts load: 30 datasets, weights 1/24, 1/48, 1/72, and 1/96, E15's 64
    screening points, and E16's four starting trials.
  - On a synthetic study, a closed gate and a release that opens two gates are both refused.
  - A released screening resumes after one fit.
  - A gated search reaches a lock with regret on both primary datasets.
  - A changed inherited contract is refused.
  - `make check` passes.
- **Pending.**
  - The releases, the materialization of the 36 recon datasets, and the Optuna install on
    bioserver03.
  - The E16 successor holding the 64-point sample.
  - The frozen spaces after the screening reports, which need owner approval.
  - Final fits and test evaluation, which have no CLI yet.

## R-268 · 2026-11-23 · Recon materialization release drafted

- **Trigger.** After R-267 the project owner asked for the recon materialization release
  ("Yes, the release").
- **Draft.** `configs/prokaryotic_recon_training_v1_materialization_release_v1.yaml`, status
  `draft_pending_owner_authorization`, with every gate false. It targets the training contract
  `0d8d3e19…`. It would open only `materialization_enabled`, for all 36 identities, on the local
  workstation, through `scripts/run_global_recon_study.py materialize --release <file>`.
- **Input check (read-only, 2026-11-23).**
  - Locally only the two *E. coli* builds exist. Both build manifests match the contract.
  - On bioserver03 the 36 build folders are under
    `~/workspace/capsprom_recon_v3/data/processed/assembled_datasets/recon_genomic_v3_build_v3/`
    (105 MB). The 34 non-*E. coli* build manifests match the contract hashes one by one.
  - The two *E. coli* folders on the host hold only `records.csv`, byte-identical to the local
    files. These are the transfers of R-198 and R-216, not an anomaly.
- **Host choice.** The 34 folders are fetched whole to the local tree and hashed again. All 36
  are then materialized locally, as in the contract-v2 release (R-236). The *E. coli* build
  manifests never leave the workstation. bioserver03 later receives only training files and
  fold manifests, under a screening release.
- **State.** Nothing was fetched, materialized, or opened.

## R-269 · 2026-11-23 · Recon materialization moved to bioserver03 and authorized

- **Owner decision.** "Quero que rode tudo em bioserver03", in answer to the R-268 draft.
  The release becomes `authorized` and opens `materialization_enabled` alone. The run folder
  is `/mnt/nupeb/dprom/capsprom_global_recon_v1` (R-245), the shared root of the E15 and E16
  runs.
- **E. coli under R-198.** The two *E. coli* build manifests hold RegulonDB exclusion counts
  and stay on the workstation. Their `records.csv` are already on the host (R-198, R-216).
  - The release pins those two records hashes, read from the local build manifests that the
    contract pins.
  - `recon_global.read_recon_records` accepts such a hash only from a release and only for a
    `local_only_regulondb` identity. A manifest that is present must still agree.
  - The other 34 identities keep the two-step check.
- **Test files.** The test files are written on the host, where the recon builds and their
  test rows already are. They are read only by stage 3.

## R-270 · 2026-11-23 · Recon training contract v1 materialized (36 datasets, bioserver03)

- **Run.**
  - **Host and code.** bioserver03, in `/mnt/nupeb/dprom/capsprom_global_recon_v1`. The code is
    an LF `git archive` of commit `4883384` (`57864317…`); its 902 files were verified on the host
    by SHA-256.
  - **Inputs.** The 36 build folders were copied on the host from `~/workspace/capsprom_recon_v3`,
    and their 172 files were verified after the copy. The two *E. coli* folders hold only
    `records.csv` (R-198). No file went from the workstation to the host except the code.
  - **Precheck.** A read-only pass over all 36 identities ran before any write: 34 build-manifest
    and records hashes, and the two release-pinned *E. coli* records hashes. Every check passed.
  - **Materialization.** `scripts/run_global_recon_study.py materialize --release <release>`
    (release `a51ee0b2…`, contract `0d8d3e19…`) ran at 23:40 UTC and exited with 0.
- **Result.** 36 folders under `data/interim/prokaryotic_recon_training_v1` of the run folder,
  each with a training file, a test file, and a fold manifest (108 files).
  - **Counts.** Each training file and fold manifest has the rows of `train:0` to `train:4` of
    its records, and each test file the rows of `test`. In total that is 194,090 training and
    49,026 test rows, with zero mismatches.
  - **Hashes.** The file names, hashes, and row counts per dataset are in
    `manifests/provenance/prokaryotic_recon_training_v1_materialization/materialization.json`
    (`10056b10…`).
  - **Registry.** The run is `prokaryotic-recon-training-v1-materialization` in
    `manifests/remote_jobs.json`.
- **Boundaries.**
  - Test rows were written to their own files and read only to count lines.
  - No label or partition changed.
  - No RegulonDB file and no *E. coli* build manifest or ledger is on the host.
  - The G3 screening v1 run on the same host was not touched.
- **Next.** The E15 stage-1 screening release, the Optuna install in `capsprom-py313` on the
  host (needed for stage 2 only), and the E16 successor with its sample.
- **State.** Training, final fits, and test evaluation stay closed. No other contract or gate
  changed.

## R-271 · 2026-11-23 · Optuna installed on bioserver03

- **Owner instruction.** "Pode instalar".
- **Change.** `optuna==5.1.0` and `colorlog==6.12.0`, the versions of the py313 lock (R-266),
  were installed with pip into `~/.conda/envs/capsprom-py313` on bioserver03. No other package
  was installed or upgraded. The import works, and `pip check` reports no broken requirements.
- **State.** This environment change is all; no run, contract, or gate changed. The G3
  screening v1 run on the host was not touched.

## R-272 · 2026-11-24 · E15 stage-1 screening release (draft)

- **Trigger.** After the materialization (R-270) and the Optuna install (R-271), the project
  owner asked for the E15 screening release ("Yes, E15 screening").
- **Draft.** The release is `configs/capsprom_global_recon_study_v1_screening_release_v1.yaml`,
  status `draft_pending_owner_authorization`, with every gate false. It targets the study
  contract `73ae6aa1…` and would open only `screening_enabled`.
  - **Fits.** 64 configurations (s00 to s63 of `capsprom_g3_screening_v1`, `84d9b6fa…`) on the
    30 primary recon identities, which makes 1,920 fits. Each fit trains on inner folds 1 to 4
    and scores fold 0, with seed 42, at most 50 epochs, and patience 15.
  - **Host.** bioserver03, in the run folder of R-270, with no new data transfer. Code is
    sent as an LF git archive of the authorizing commit.
  - **Precheck.** Before the start, every training file and fold manifest is hashed against
    the materialization record.
- **Host state (2026-11-24 00:13 UTC).**
  - G3 screening v1 has ended: 831 jobs completed and 1 failed, s04 on CDBProm
    *M. tuberculosis*. That job had the corrupted checkpoint of R-257, and its rerun belongs
    to that screening.
  - The RTX 3060 was idle.
  - The release requires that the two runs never share the GPU.
- **Cost.** About 13 GPU hours, scaled by training rows from screening v2 (140,668 primary rows
  against 256,559 rows in 23 h). This is likely an underestimate; the study contract's 30 to
  40 h stays the upper bound.
- **After return.** Rule A of M-17 on the weighted fold-0 score proposes the frozen global
  space, which the owner approves in a successor of the study contract.
- **State.** Nothing was sent, run, or opened.

## R-273 · 2026-11-24 · Screening v1 outcome and the s04 rerun

- **Run.** Attempt 2 (resumed after the reboot of R-257) ended at 2026-11-23 19:27:15 UTC with
  exit 0, 5 h 51 min after 13:36:29 UTC. The plan held 831 completed jobs and 1 failed: s04 on
  CDBProm *M. tuberculosis*, the corrupted checkpoint of R-257.
- **Rerun (decision: project owner, 2026-11-24, "Yes, rerun and fetch").** Under R-121 rule 1 and
  as R-257 planned, with the GPU idle and no other runner on the host:
  - the code and data files re-verified against `SHA256SUMS`;
  - the job folder (`best.pt`, `best.latest.pt`, `state.json`, a leftover `state.json` temp
    file) moved to `logs/s04_mtb_corrupted_checkpoint/` with its own `SHA256SUMS`;
  - the plan before the reset (`0a3c7807…`) is kept as `logs/plan_state_before_s04_rerun.json`;
    the job went from `failed` to `pending`, its error kept in `previous_failures`;
  - the attempt-2 log and exit code are kept as `logs/run_attempt2.log` and
    `logs/exit_code_attempt2`;
  - `run_screening.sh` was relaunched unchanged at 11:29:00 UTC (commit `3b5247b`) and ended at
    11:29:55 UTC with exit 0. The job trained from epoch 1 for 50 epochs.
- **Determinism check.** The 34 epochs saved by the interrupted fit and the first 34 epochs of
  the rerun are identical in every logged field (losses, MCC, confusion counts, capsule norms).
  The rerun is therefore the fit the first attempt would have produced.
- **Return.** `plan_state.json` (`9625c49a…`), `mlflow.db` (`90446123…`) and the pre-reset plan
  were copied to `outputs/remote_snapshots/capsprom_g3_screening_v1/` (ignored path) and matched
  the host hashes. The plan holds 832 of 832 jobs `completed`.
- **Summary (F-218).** `scripts/summarize_g3_screening.py` on the 832-fit plan with the v1
  config. Range finding only; nothing is selected here.
- **Registry.** `capsprom-g3-screening-v1` in `manifests/remote_jobs.json` is `completed`.
- **Next.** Joint analysis of screenings v1 (13 datasets) and v2 (23 datasets) under rule A of
  M-17, proposing the frozen G3 space for owner approval. The E15 screening release of R-272
  needs the GPU free; it now is.
- **State.** No contract, config, gate, dataset, or partition changed.

## R-274 · 2026-11-24 · Rule A of M-17 on screenings v1 and v2: frozen G3 space proposed

- **Trigger.** The project owner asked for the joint analysis ("Yes, start analysis") after
  screening v1 completed (R-273).
- **Procedure.** `scripts/analyze_g3_screening_rule_a.py` (new, committed, tested in
  `tests/test_g3_screening_rule_a.py`) reads the returned plans of screening v1
  (`9625c49a…`, 13 datasets, 832 fits) and v2 (`a5bbe463…`, 23 datasets, 1,472 fits). It checks
  that both configs hold the same 64 configurations, counts trainable parameters with
  `CapsPromSearchSpace.parameter_count`, and applies rule A exactly as written in
  `specs/modeling_methodology.md` (Part 3), δ = 0.01. No configuration failed, so all 64 have a
  score (median over the 36 datasets of the fold-0 best inner MCC). No test partition was read.
- **Result (F-219).**
  - Best: s47, 0.846. The equivalent set `E` has 3 members: s20 (0.843, 713,664 parameters),
    s47 (0.846, 1,116,052), s35 (0.844, 2,312,856). With fewer than 8 members, `E_lean` is all
    of `E` (step 3).
  - **Proposed frozen space** (step 4): convolution filters 224 to 480; primary channels 12 to
    43; primary dimension 8 to 11; primary kernel 7 to 15; primary stride fixed at 1;
    convolution kernel 9 to 13; routing iterations 2 to 4; routing gradient mode both values;
    learning rate 5.345e-4 to 7.654e-4; batch size 32 or 64.
  - The reference configuration (stride 2, learning rate 1e-4) is outside this space, so under
    M-17 it is not enqueued as trial 0 and stays the descriptive reference arm (E5, M-12).
- **Points for the owner's review** (descriptive; none changes the rule):
  - **Few points.** The space is spanned by 3 of 64 Sobol points. Stride is fixed only because
    all three have stride 1; across the 64, the stride medians are 0.811 / 0.798 / 0.804, so
    the screen shows no clear stride effect.
  - **Margin.** s07 (0.834, the best of screening v2 alone) misses `E` by 0.0018. The v1-only
    best is s20 and the v2-only best is s07, so the order at the top differs by screening.
  - **Sensitivity to δ** (not a proposal: δ was fixed before any score existed, and choosing
    it now would use the scores). δ = 0.015 gives 5 members and no fixed axis (learning rate
    1.983e-4 to 9.055e-4, stride 1 to 3); δ = 0.02 gives 6; δ = 0.03 gives 14.
  - **Weighting.** The median runs over 36 datasets, 23 of them iPro-MP, so v2 carries more
    weight; this is what M-11 decided (R-232).
- **Decision needed.** Under R-151 the owner approves the space. Approval would be recorded in a
  new versioned config of the frozen space before any G3 study is written. A different space
  would be a change of rule A after the scores are known, and the log must state that.
- **State.** Nothing was run, sent, or opened; no contract, config, gate, dataset, or partition
  changed.

## R-275 · 2026-11-24 · Stride effect: descriptive reading and screening v3 drafted

- **Decision (project owner, 2026-11-24).** After the rule A proposal of R-274, the owner
  asked to evaluate the stride effect too ("Desejo avaliar o efeito do stride também"). From
  three options (an ablation after the lock, a stride screening now, or stride left free in
  the space), the owner chose the stride screening now. The decision was taken with the v1
  and v2 scores known; that is stated in the config.
- **Correction to R-274.** R-274 said the screen shows no clear stride effect, from the
  pooled stride medians alone. A closer reading (F-220) does not support that wording: stride 1
  has the highest per-dataset median in 33 of 36 datasets, and an adjusted linear fit puts
  stride 3 about 0.018 MCC below stride 1. The rest of R-274 stands.
- **Descriptive reading (F-220).** The reading used the 64 configuration scores of R-274 and
  the per-dataset fold-0 scores. It is an ad hoc analysis, not a committed script, and nothing
  in it chooses a value.
  - The stride sets are not independent across datasets: the same 21 or 22 configurations
    enter every dataset.
  - Stride is confounded with size: stride 1 gives more primary capsules (median 1,311
    against 814 and 452) and more parameters.
- **Screening v3 (draft).** `configs/capsprom_g3_screening_v3.yaml`, status
  `draft_pending_owner_approval`, every gate false; `tests/test_g3_screening_v3_config.py`.
  - **Configurations.** s20, s35, and s47 with primary stride 1, 2, and 3, every other axis
    unchanged: 9 configurations on fold 0 of all 36 datasets of contract v2, 324 fits, about
    4 to 6 GPU hours, rough. The stride-1 entries are reruns that serve as controls.
  - **Data.** For the 13 datasets of screening v1, the training files and fold manifests of
    the contract-v1 and contract-v2 materializations are byte-identical (13 of 13 hash pairs
    equal), so the v1 scores are comparable.
  - **Readout, fixed before any v3 score.** For stride s in {2, 3}, the paired difference
    MCC(stride s) - MCC(stride 1) over 3 base configurations x 36 datasets. Stride s joins
    the frozen space if the median of its 108 differences is at least -0.01 (δ of M-17). The
    frozen stride values are {1} plus the strides that join, searched as a categorical
    axis. The other axes keep the rule A ranges of R-274.
  - **Controls.** Each stride-1 rerun is compared with its v1 or v2 score. If any of the 108
    pairs differs, the difference is reported, and the contrasts use the v3 controls only.
  - **GPU.** The run never shares the GPU, including with the E15 screening of R-272.
- **Next.** Owner approval of the config, then a bounded release for bioserver03. The host
  needs the 13 contract-v1 datasets under the contract-v2 path, copied from the screening-v1
  folder and checked against the materialization record.
- **State.** Nothing was run, sent, or opened; no contract, dataset, or partition changed.

## R-276 · 2026-11-24 · Screening v3 approved; its release drafted

- **Approval (project owner, 2026-11-24, "Approve and draft").** `configs/capsprom_g3_screening_v3.yaml`
  becomes `design_approved_execution_blocked` with `owner_config_approval: true`. The
  approved file hashes to `e8b4deb2…`. The readout rule of R-275 is part of the approved
  file and is fixed from here on.
- **Release (draft).** `configs/capsprom_g3_screening_v3_release_v1.yaml`, status
  `draft_pending_owner_authorization`, gate false. It would open only `screening_enabled` of
  that config: 324 fits on bioserver03 in `/mnt/nupeb/dprom/capsprom_g3_screening_v3`.
  - **No data transfer.** The 72 training files and fold manifests are copied on the host:
    the 23 iPro-MP pairs come from the screening-v2 run folder, and the 13 contract-v1 pairs
    from the screening-v1 run folder. They go to their contract-v2 paths. Each copy must
    match the contract-v2 materialization record before `prepare` runs.
  - **Code.** It is sent as an LF git archive of the authorizing commit.
  - **Start condition.** The GPU is free, and neither this run nor the E15 screening of
    R-272 starts while the other runs.
- **Tests.** `tests/test_g3_screening_v3_config.py` now checks the approval state and the
  release pins.
- **State.** Nothing was sent, run, or opened.

## R-277 · 2026-11-24 · Screening v3 authorized, staged, and started

- **Authorization (project owner, 2026-11-24, "Authorize and run").** In
  `configs/capsprom_g3_screening_v3_release_v1.yaml`, `screening_enabled` is now true. The
  authorizing commit is `8c3bd30`.
- **Pre-checks.** At 13:17 UTC the RTX 3060 was idle, with no compute process. No screening
  or recon process was running, so the E15 screening of R-272 was not running.
- **Staging in `/mnt/nupeb/dprom/capsprom_g3_screening_v3`.**
  - **Code.** The LF git archive of `8c3bd30` was sent; 908 files were verified by SHA-256.
    No CR was found in `configs/`, `src/`, or `scripts/`.
  - **Data.** No data file was sent from the workstation. On the host, the 72 training files
    and fold manifests were copied to their contract-v2 paths: the 23 iPro-MP pairs from the
    screening-v2 run folder and the 13 contract-v1 pairs from the screening-v1 run folder.
    All 72 match the contract-v2 materialization record (`DATA_SHA256SUMS`). The run folder
    holds no test file.
- **Start.**
  - The environment reported mlflow 3.17.1, torch 2.11.0+cu128, and CUDA available.
  - `prepare` wrote the plan `76d97629…`: 324 jobs on 36 datasets.
  - `run_screening.sh` started at 13:20:13 UTC (python pid 7087), disconnect-safe, with its
    exit code to `logs/exit_code`.
  - At 13:21:05 UTC, 1 job was running and the GPU was at 75%.
- **Registry.** `capsprom-g3-screening-v3` was added to `manifests/remote_jobs.json` as
  `running`.
- **After return.** The readout fixed in the v3 config sets the stride values of the frozen
  G3 space for owner approval.

## R-278 · 2026-11-24 · Screening v3 outcome: stride readout

- **Run.** `run_screening.sh` ended at 16:09:55 UTC with exit 0 after 2 h 49 min 42 s of
  wall clock. All 324 jobs completed; none failed. The GPU was idle at 16:18 UTC.
- **Return.** The project owner asked to fetch and read ("Yes, fetch and read").
  `plan_state.json` (`33d8a770…`) and `mlflow.db` (`2b62357f…`) were copied to
  `outputs/remote_snapshots/capsprom_g3_screening_v3/`, and their hashes match the host. The
  plan's config hash is the approved v3 hash (`e8b4deb2…`). Checkpoints stay on the host
  (8.7 GB).
- **Readout.** Applied as fixed in `configs/capsprom_g3_screening_v3.yaml`, by the new
  script `scripts/analyze_g3_screening_v3_stride.py`.
  - **Controls.** The 108 stride-1 controls equal their screening v1 or v2 scores exactly,
    so the v3 controls and the earlier scores are the same numbers.
  - **Stride 2.** The median paired difference over 108 pairs is −0.0064, at least −0.01,
    so stride 2 joins.
  - **Stride 3.** The median is −0.0121, so stride 3 does not join.
  - **Result.** The frozen stride values are {1, 2}, searched as a categorical axis.
- **Reported, not used to choose (F-221).** Stride 2 is below stride 1 in 75 of 108 pairs
  (sign test p 2.3e-5), and stride 3 in 80 of 108 (p 5.6e-7). The deficit is larger in the
  CDBProm and CNNProm datasets (stride 2: −0.0104) than in iPro-MP (−0.0046). The readout
  rule admits stride 2 because its median deficit is within δ, not because it equals
  stride 1.
- **Proposed frozen G3 space, for owner approval.** The rule A ranges of R-274 with stride
  {1, 2}: convolution filters 224 to 480, primary channels 12 to 43, primary dimension 8 to
  11, primary kernel 7 to 15, primary stride 1 or 2, convolution kernel 9 to 13, routing
  iterations 2 to 4, both routing gradient modes, learning rate 5.345e-4 to 7.654e-4, batch
  size 32 or 64. No config is written until the owner approves.
- **Registry.** `capsprom-g3-screening-v3` is marked `completed`. The GPU is free for the
  E15 screening of R-272.

## R-279 · 2026-11-24 · Frozen G3 space approved and written

- **Approval (project owner, 2026-11-24, "Approve, write config").** The owner approved the
  frozen G3 space proposed in R-278: the rule A ranges of R-274 with primary stride 1 or 2.
- **Config.** `configs/capsprom_g3_frozen_space_v1.yaml`, status `approved`. It pins
  screenings v1, v2, and v3 and the reference configuration by hash. `frozen_space` uses the
  field names of `CapsPromSearchSpace`, so a G3 study contract can pin the file and build
  its space directly:
  - convolution filters 224 to 480;
  - convolution kernel 9, 11, 13;
  - primary channels 12 to 43;
  - primary dimension 8 to 11;
  - primary kernel 7 to 15 (odd);
  - primary stride 1 or 2;
  - routing iterations 2 to 4;
  - both routing gradient modes;
  - learning rate 5.345e-4 to 7.654e-4;
  - batch size 32 or 64.
- **Fixed axes.** These are unchanged from the screenings.
- **Reference configuration.** It lies outside the space only through its learning rate
  (1e-4). Under M-17 it is not enqueued as trial 0 and stays the descriptive reference arm.
- **Scope.** The space is for the local G3 study (E3). E15 screens its own global space on
  `recon` (M-18d), so this file does not apply to it.
- **Tests.** `tests/test_g3_frozen_space_v1.py` checks the following:
  - the pins;
  - that the space builds and decodes inside itself;
  - that each axis equals the span of s20, s35, and s47, with stride {1, 2};
  - that the six stride-1 and stride-2 screened points are inside and the three stride-3
    points are outside;
  - that the fixed axes match the screening;
  - that the reference is outside only by learning rate.
- **Still open.** No G3 study contract exists yet. It needs the search runner and the
  remaining E3 dependencies (DEP-1 is met; G1 execution contracts and DEP-6 are not).

## R-280 · 2026-11-24 · No starting trial in the local G3 studies; G3 study contract drafted

- **Context.** A side session of this conversation discussed the local G3 study contract
  of E3 with the owner and brought the topic back here. The reference configuration lies
  outside the frozen space (R-279) by its learning rate alone (1e-4). The owner was offered
  the alternative of enqueuing a screened configuration (s47) as the starting trial.
- **Decision (project owner, 2026-11-24).** In the side session: "Desejo rodar sem trial
  inicial." The owner confirmed it here: "Sim, confirmo: registrar e escrever o rascunho".
  - The local G3 studies start with no enqueued trial.
  - Each study's first S = 10 trials are the random TPE start-up trials, and K = 50 counts
    from them.
  - The reference stays the descriptive arm (M-12).
  - This is decision D9 of `specs/model_group_selection_protocol.md`. For the local G3
    studies it supersedes the "Starting trials" rule of that spec and the
    starting-trial role that training contract v2 gives the reference. The training
    contract itself is not edited.
  - E15 and E16 keep their own contracts.
- **Contract draft.** `configs/capsprom_g3_local_study_v1.yaml`, status
  `draft_pending_owner_approval`, every gate false.
  - **Pins.** The frozen space v1 (`b53dea8c…`), training contract v2, its materialization
    record, evaluation protocol v6, and the reference.
  - **Search.** Optuna TPE, multivariate, sequential, with sampler seed 20261110. K = 50
    and S = 10, with `starting_trials: []`. There is one study for each of the 36 datasets
    (M-11).
  - **Pruning and lock.** Fold pruning uses rungs at 2, 4, and 5, with the median rule at
    2 and 4. The lock follows rule B of M-17.
  - **Training.** Seed 42 for every trial, a ceiling of 50 epochs, patience 15, and
    `lower_median_fold_best_epoch`.
  - **Final fits.** The ten run seeds, with strategy A primary and C as a sensitivity.
  - **Inference.** The E3 contrast against local G1 under protocol v6.
  - **Tests.** `tests/test_g3_local_study_v1.py`.
- **Cost, recomputed.** Before pruning, the search has 9,000 inner fits (36 × 50 × 5),
  about 80 h. The final fits are 2,160, about 20 h. Both are rough figures, from the
  31 s mean fit time of screening v3. They replace the E3 estimate of 13.5 h plus 120 h,
  which assumed the reference as trial 0 and the slower configurations of the full
  screening range.
- **Specs brought up to date.** In `specs/modeling_methodology.md`:
  - the rows for the reference and the locked G3 model;
  - the G3 search row, which said the screening had not run and the search runner was not
    written;
  - the M-17 consequence for the reference;
  - the E3 row and the order of execution.
  The spec now states that the search core `src/capsprom/search.py` exists (R-261 to
  R-266) and that the local driver does not.
- **Still pending.**
  - owner approval of the contract;
  - a local G3 driver that wires `search.py` to canonical per-fold training;
  - Optuna as a declared dependency, since `search.py` imports it but `pyproject.toml` does
    not list it;
  - the G1 local execution contracts;
  - DEP-6 before any test evaluation;
  - a bounded release for each gate.

## R-281 · 2026-11-24 · Local G3 study contract approved in design

- **Approval (project owner, 2026-11-24, "Approve contract").** The owner approved
  `configs/capsprom_g3_local_study_v1.yaml`, drafted in R-280. Its status is now
  `design_approved_execution_blocked` and `owner_study_approval` is true. The approval
  entry was removed from `pending`. No other field changed.
- **Gates.** `search_enabled`, `final_fits_enabled`, and `test_evaluation_enabled` stay
  false. Each needs its own bounded release.
- **Spec.** In `specs/modeling_methodology.md`, the locked-G3 row and the order of
  execution now say "approved in design".
- **Still pending before any search.** The pending list of R-280, without the approval:
  - the local G3 driver;
  - Optuna as a declared dependency;
  - the G1 local execution contracts;
  - DEP-6;
  - the releases.

## R-282 · 2026-11-24 · Local G3 search driver written

- **Request (project owner, 2026-11-24, "Yes, write the driver").** Code only. Nothing was
  trained, and no gate or release changed.
- **Module `src/capsprom/g3_local.py`.**
  - `load_local_study` checks the five pins of `configs/capsprom_g3_local_study_v1.yaml`
    (`e174c721…`). It also checks that the materialization record belongs to training
    contract v2 and covers its 36 datasets. The output root is
    `outputs/capsprom_g3_local_study_v1`.
  - `LocalStudy.settings(dataset)` builds the `search.py` settings: one dataset of weight 1,
    K = 50, S = 10, sampler seed 20261110, and rungs 2, 4, and 5. It refuses any starting
    trial (D9).
  - `space()` builds `CapsPromSearchSpace` from the frozen space v1.
  - `fit()` is `ReconFit`, which is generic over materialized files. It uses seed 42, the
    50-epoch ceiling, patience 15, runner contract 7, and one MLflow run per fit tagged with
    the study and training contract hashes.
  - `check_materialized` compares each training file and fold manifest with the
    materialization record before the first fit.
  - `study_report` gives the rule-B lock of a finished study, with its boundary axes and
    the ledger hash. The Optuna study has no separate storage: `search.py` rebuilds it from
    the ledger, so the ledger hash is the state hash the contract's lock record asks for.
- **Script `scripts/run_g3_local_study.py`.**
  - `search` needs `search_enabled` of the contract or a release that opens that gate
    alone. It runs the studies one after another in contract order, or a single
    `--dataset`. Each study resumes from its ledger at
    `outputs/capsprom_g3_local_study_v1/search/<dataset>/ledger.json`. `--max-fits` bounds
    one call.
  - `report` trains nothing.
- **Tests (`tests/test_g3_local.py`).**
  - The approved contract loads with 36 studies and no starting trial.
  - `search` is refused while the gate is closed, and refused for a release that opens
    another gate too.
  - With an injected scoring function and no training, one released study stops after 7
    fits, resumes, and runs to 50 sampler trials with pruning and a rule-B lock.
  - The boundary axes are reported.
  - The 72 contract-v2 files on this workstation match the materialization record.
- **Correction to R-280.** Optuna is already a declared dependency: `optuna>=5.1` in
  `requirements/base.txt`, and 5.1.0 in `requirements/lock-py313.txt`. The pending item of
  R-280 and of the contract was wrong. The approved contract is not edited.
  `specs/modeling_methodology.md` now says this and names the driver.
- **Still pending.**
  - A final-fit step for the locks (ten seeds, strategy A, with C as a sensitivity).
  - The G1 local execution contracts.
  - DEP-6.
  - A bounded search release for bioserver03, with its host staging.

## R-283 · 2026-11-24 · Search release of the local G3 study drafted

- **Request (project owner, 2026-11-24, "Draft the release").** The release is a draft
  only. Nothing was sent or started.
- **Release.** `configs/capsprom_g3_local_study_v1_search_release_v1.yaml`, status
  `draft_pending_owner_authorization`, with `search_enabled: false`. Once authorized it
  opens only `search_enabled` of the study contract (`e174c721…`), through
  `scripts/run_g3_local_study.py search --release`.
- **Scope.**
  - Stage 2 only: no final fit and no test evaluation.
  - 36 studies, one per dataset, in contract order, with at most 9,000 fits before
    pruning, about 80 h (rough).
  - Host: bioserver03, in `/mnt/nupeb/dprom/capsprom_g3_local_study_v1`.
- **Data.** No file is sent from the workstation. The 72 contract-v2 training files and
  fold manifests already verified on the host in the screening-v3 run folder (R-277) are
  copied into the run folder and checked against the materialization record. The driver
  checks them again before the first fit.
- **Code.** The code is sent as an LF git archive of the authorizing commit, verified file
  by file.
- **Start condition.** The GPU is free. The E15 screening of R-272 and this search never
  run at the same time, and the owner sets their order.
- **Return.** The 36 ledgers, the report, and the MLflow store are returned with checksums.
  Checkpoints stay on the host. The rule-B locks are logged per dataset and feed the final
  fits, which need their own step and release.
- **Tests.** `tests/test_g3_local_study_v1.py` checks that the release targets the contract
  hash and its pins. It also checks that the release opens only `search_enabled` and that
  it is refused while in draft.

## R-284 · 2026-11-24 · G1 local execution contracts drafted

- **Request (project owner, 2026-11-24, "Sim, G1 primeiro").** Draft the G1 local
  execution contracts, one of the open E3 dependencies (R-280 to R-282). Nothing was
  trained, sent, or opened.
- **Contracts.** There are three, as `training.proposed.g1_execution_contracts` of training
  contract v2 asks, because the canonical runner takes one architecture per contract and
  its job keys name no model. Each has status `draft_pending_owner_approval`, and every
  execution gate is false, `owner_contract_approval` included.
  - `configs/g1_local_cnnprom_table2_ecoli_v1.yaml` (`e4796881…`): `cnnprom_table2`,
    100,7,0 / 150,21,12, on `cnnprom-ecoli-sigma70.orig-common-v1`; 395,236 parameters;
    60 fits.
  - `configs/g1_local_cnnprom_table2_bacillus_v1.yaml` (`1279fab9…`): `cnnprom_table2`,
    100,15,2 / 250,17,2, on `cnnprom-bacillus-subtilis.orig-common-v1`; 687,736 parameters;
    60 fits.
  - `configs/g1_local_cnnprom_usual_v1.yaml` (`e203147c…`): `cnnprom_usual`, 200,21,2, on
    all 36 identities, which is C1 on the 11 CDBProm and 23 iPro-MP datasets and S1 on the
    two CNNProm datasets; 785,386 parameters; 2,160 fits.
  - The total is 2,280 fits, as contract v2 plans.
- **Content.** Nothing new is decided. The contracts carry models.g1_cnnprom and
  training.g1_cnnprom of training contract v2 (`a40f7634…`): runner contract 7, CUDA,
  batch 16, Adam at 1e-3 with a fixed rate, no reconstruction loss, ceiling 50, patience
  15, `lower_median_fold_best_epoch` per dataset, configuration, and seed, final fit by
  strategy A with C as a sensitivity, the ten run seeds, and `raw_score_argmax` with
  exact ties to class 0. They pin training contract v2, evaluation protocol v6,
  eligibility manifest v5, and the materialization record of R-237 (`40fc34b8…`). They
  read the contract-v2 training files and inherited fold manifests. MLflow goes to the
  contract-v2 tracking URI with one experiment per configuration label.
- **Runner change.** The contract-v2 materialization writes one folder per dataset, while
  `prepare_canonical_neural_plan` read a flat folder. The contract key
  `protocol.dataset_layout: folder_per_dataset` now resolves the training file and the
  inherited fold manifest inside `<root>/<dataset_id>/`. Absent, it means `flat`, so every
  earlier contract and plan state is unchanged. Any other value is refused.
- **Tests.**
  - `tests/test_g1_local_contracts.py` checks the pins by hash, the training choices
    against contract v2, the layers and parameter counts by building each model, the
    dataset coverage, the 2,280 fits, and the closed gates.
  - `tests/test_canonical_neural.py` adds the folder layout with inherited folds and the
    refusal of an unknown layout.
- **Plan check on this workstation.** The three plans were prepared into a scratch folder
  from the materialized training files only, with no test file opened: 60, 60, and 2,160
  jobs, and 285,540 training rows over the 36 datasets, equal to the count of
  `specs/modeling_methodology.md`. The scratch plans are not a run record.
- **Still pending.** Owner approval of the three contracts; bounded inner-fold and
  final-fit releases, host, and staging; the local G3 final-fit step; DEP-6 before any
  test evaluation.

## R-285 · 2026-11-24 · G1 local execution contracts approved in design

- **Approval (project owner, 2026-11-24, "Aprovar contratos").** The owner approved the three
  G1 local execution contracts drafted in R-284. Each now has status
  `design_approved_execution_blocked`, `approved_on`, `approved_by`, and `approval_log`
  R-285, and `owner_contract_approval` true. No other field changed.
- **Hashes after approval.** `configs/g1_local_cnnprom_table2_ecoli_v1.yaml` (`13c7efb3…`),
  `configs/g1_local_cnnprom_table2_bacillus_v1.yaml` (`a3a73578…`), and
  `configs/g1_local_cnnprom_usual_v1.yaml` (`c78f03dc…`).
- **Numbering.** The draft entry was first written as a second R-283 while another session
  logged the G3 search release as R-283; it is renumbered R-284 before any commit.
- **Gates.** `canonical_jobs_enabled`, `final_fits_enabled`, `external_test_enabled`, and
  `embedding_jobs_enabled` stay false. Inner folds and final fits each need a bounded
  release (`authorized_inner_folds_enabled` per dataset, then final fits) with host and
  staging; test evaluation also needs DEP-6.
- **Spec.** `specs/cnnprom_published_architecture_baseline.md` and `docs/roadmap.md` now say
  "approved in design".
- **Still pending for E3.** The G1 releases; the local G3 final-fit step; DEP-6.

## R-286 · 2026-11-24 · G1 inner-fold releases drafted

- **Request (project owner, 2026-11-24, "Rascunhar releases G1").** The releases are
  drafts only. Nothing was sent, prepared on a host, or started.
- **Releases.** There is one release per G1 local contract (R-285). Each has status
  `draft_pending_owner_authorization`, with every gate false. Once authorized, each opens
  only `authorized_inner_folds_enabled` of its contract. Final fits need their own
  release once the epoch rule has its folds.
  - `configs/g1_local_cnnprom_table2_ecoli_v1_inner_release_v1.yaml` (`8c3c48a2…`):
    50 inner fits, order 1.
  - `configs/g1_local_cnnprom_table2_bacillus_v1_inner_release_v1.yaml` (`2d46deef…`):
    50 inner fits, order 2.
  - `configs/g1_local_cnnprom_usual_v1_inner_release_v1.yaml` (`45c5db21…`): 1,800 inner
    fits over the 36 datasets, order 3, after releases 1 and 2 have returned.
  - Together they hold 1,900 inner fits. The 380 final fits come later.
- **Scope.**
  - Host: bioserver03, run folder `/mnt/nupeb/dprom/g1_local_v1` (R-245), one GPU worker.
  - Never at the same time as the local G3 search (R-283) or the E15 screening (R-272);
    the owner sets the order.
  - Cost is not estimated. Releases 1 and 2 time G1 before release 3 is authorized.
- **Data.** No data file leaves the workstation. The contract-v2 training files and fold
  manifests verified on the host in R-277 are copied into the run folder and checked
  against the materialization record. `prepare-neural-canonical` reads training files
  only, and every job checks their hashes again. The E. coli training rows may go to the
  host (R-172).
- **Code change.** An inner-fold release could name only one dataset, which would have
  needed 38 files.
  - `canonical_neural.released_inner_fold_datasets` now accepts a `dataset_ids` list.
    Both keys may appear only when they agree, which keeps the earlier releases valid.
  - The bounded maximum is datasets × seeds × folds.
  - `scripts/run_bounded_canonical_tranche.py` walks datasets, then seeds, then folds,
    and stops at the first failure. A rerun skips completed jobs.
- **Tests.** `tests/test_g1_local_contracts.py` checks:
  - that each release targets its contract hash and pins;
  - the dataset, seed, and fold scope and the bounded maximum;
  - the closed gates;
  - that the check accepts a listed dataset only once the gate is open, and refuses an
    unlisted dataset or inconsistent keys;
  - the order of the runner's jobs.
- **Still pending.** Owner authorization of each release and the host staging; the G1
  final-fit releases; the local G3 final-fit step; DEP-6.

## R-287 · 2026-11-24 · G1 inner-fold releases 1 and 2 authorized

- **Authorization (project owner, 2026-11-24, "Autorizar 1 e 2").** The owner authorized
  the two Table 2 inner-fold releases drafted in R-286. Each now has status `authorized`
  and `authorized_inner_folds_enabled` true; no other gate opened and no other field
  changed.
  - `configs/g1_local_cnnprom_table2_ecoli_v1_inner_release_v1.yaml` (`b9ceb674…`):
    50 inner fits on CNNProm *E. coli*.
  - `configs/g1_local_cnnprom_table2_bacillus_v1_inner_release_v1.yaml` (`7bc5a6df…`):
    50 inner fits on CNNProm *B. subtilis*.
- **Not authorized.** Release 3 (`cnnprom_usual`, 1,800 fits) stays a draft until
  releases 1 and 2 have returned and timed G1. No final fit and no test evaluation.
- **Before the start.** The authorizing commit, the LF code archive verified on the host,
  the staging of the training files and fold manifests checked against the
  materialization record, a free GPU (no local G3 search or E15 screening running), and
  the `manifests/remote_jobs.json` entry, as the releases state.
- **State.** Nothing was sent or started.

## R-288 · 2026-11-24 · G1 inner-fold releases 1 and 2 staged and started

- **Instruction (project owner, 2026-11-24, "Sim, preparar e iniciar").** The authorizing
  commit is `a9f3c47` (R-284 to R-287).
- **Pre-checks.** At 18:28 UTC the RTX 3060 was idle (0%, 1 MiB, no compute process). No
  screening, recon, or G3 search process was running.
- **Staging in `/mnt/nupeb/dprom/g1_local_v1`.**
  - **Code.** The LF git archive of `a9f3c47` was sent and kept in `logs/`; 925 files
    were verified by SHA-256 (`SHA256SUMS`), and no CR was found in `configs/`, `src/`,
    or `scripts/`. `CODE_COMMIT` holds the full hash.
  - **Data.** No data file was sent from the workstation. On the host, the training files
    and fold manifests of `cnnprom-ecoli-sigma70.orig-common-v1` and
    `cnnprom-bacillus-subtilis.orig-common-v1` were copied from the screening-v3 run folder
    to their contract-v2 paths. All four match the contract-v2 materialization record
    (`DATA_SHA256SUMS`). The run folder holds no test file.
- **Start.**
  - The environment reported torch 2.11.0+cu128, mlflow 3.17.1, and CUDA available.
  - `run_g1.sh` started at 18:29:31 UTC (pid 9089), disconnect-safe through `setsid
    nohup`. For release 1 and then release 2, it prepares the plan with
    `prepare-neural-canonical` and runs `run_bounded_canonical_tranche.py --in-process`.
    It stops at the first failure and writes its exit code to `logs/exit_code`.
  - The release-1 plan has 60 jobs (50 inner folds and 10 final fits blocked), with
    `external_test_accessed` false.
  - At 18:31:41 UTC, 4 inner fits had completed and the GPU was at 55%, about 30 s per fit.
- **Registry.** `g1-local-table2-inner-v1` was added to `manifests/remote_jobs.json` as
  `running`.
- **After return.** The plan states and the MLflow store are copied back hash-checked.
  The fit times decide the authorization of release 3 (`cnnprom_usual`, 1,800 fits).
  The selected epochs per seed feed the G1 final-fit releases.

## R-289 · 2026-11-24 · G1 inner-fold releases 1 and 2: outcome and timing

- **Run.** `run_g1.sh` ended at 18:56:48 UTC with exit 0. Release 1 (*E. coli*) took
  16 min 21 s of wall clock and release 2 (*B. subtilis*) 10 min 52 s. All 100 inner fits
  completed, none was retried, and `external_test_accessed` stayed false in both plans.
  The GPU was idle afterwards.
- **Return (owner instruction "Sim, buscar ao terminar").** Copied to
  `outputs/remote_snapshots/g1_local_v1/` and hash-matched with the host:
  `table2_ecoli/plan_state.json` (`c72e1127…`), `table2_bacillus/plan_state.json`
  (`7ebab28c…`), and `mlflow.db` (`0f78309d…`), with `run.log`. The registry entry is
  `completed`.
- **Readout (inner validation only; nothing here is a test result or a performance
  claim).**

  | Dataset | Training rows | Fit time, mean (median; range) | Epochs run, median (max) | Best epoch, median (range) | Selected epoch per seed (13, 29, 42, 71, 101, 137, 173, 211, 251, 293) | Inner MCC per seed, median (range) |
  | --- | --- | --- | --- | --- | --- | --- |
  | CNNProm *E. coli*, `cnnprom_table2` | 3,071 | 18.7 s (15.8; 9.3 to 43.8) | 24 (50; one fit reached the ceiling) | 9 (2 to 42) | 3, 14, 6, 22, 12, 10, 16, 11, 7, 7 | 0.791 (0.767 to 0.805) |
  | CNNProm *B. subtilis*, `cnnprom_table2` | 1,098 | 12.7 s (12.5; 9.2 to 21.7) | 23 (39) | 8 (2 to 24) | 8, 8, 8, 8, 6, 10, 7, 9, 7, 6 | 0.820 (0.810 to 0.838) |

  The selected epoch is the lower median of the five fold best epochs per seed
  (`lower_median_fold_best_epoch`), read from the plan states; the runner fixes it when
  final-fit readiness is refreshed under a final-fit release.
- **Cost of release 3, rough.** Release 1 ran about 6.4 ms of wall clock per training row
  and inner fit, overhead included. Release 3 has 285,540 training rows × 50 inner fits,
  so about 25 h at that rate. The `cnnprom_usual` model is larger (785,386 parameters
  against 395,236), and the fixed overhead weighs less on large datasets, so the range is
  about 15 to 35 h. This is below the local G3 search (about 80 h, R-283), and the two
  never share the GPU.
- **State.** Release 3 stays a draft. No final fit and no test evaluation.

## R-290 · 2026-11-24 · G1 inner-fold release 3 authorized

- **Authorization (project owner, 2026-11-24, "Autorizar release 3").** After the timing
  of R-289, the owner authorized `configs/g1_local_cnnprom_usual_v1_inner_release_v1.yaml`
  (now `3cd368ea…`): status `authorized` and `authorized_inner_folds_enabled` true. No
  other gate opened. `estimated_gpu_hours` now holds the R-289 estimate (about 25 h,
  rough range 15 to 35 h) instead of "not estimated"; no scope field changed.
- **Scope.** 1,800 inner fits of `cnnprom_usual` on the 36 datasets (C1 on 34, S1 on the
  two CNNProm datasets), bioserver03, run folder `/mnt/nupeb/dprom/g1_local_v1`.
- **Before the start.** The authorizing commit, the LF code archive verified on the host,
  the staging of the remaining 34 training files and fold manifests checked against the
  materialization record, a free GPU (no local G3 search or E15 screening), and the
  registry entry.
- **State.** Nothing was sent or started. No final fit and no test evaluation.

## R-291 · 2026-11-24 · G1 inner-fold release 3 staged and started

- **Instruction (project owner, 2026-11-24, "Commitar e iniciar").** The authorizing commit
  is `8d4fc7f` (R-288 to R-290); it holds only G1 files, and the uncommitted work of
  other sessions stayed out.
- **Pre-checks.** At 19:14 UTC the RTX 3060 was idle (0%, 1 MiB, no compute process), no
  capsprom process was running, and releases 1 and 2 had ended with exit 0.
- **Staging in `/mnt/nupeb/dprom/g1_local_v1`.**
  - **Code.** The LF git archive of `8d4fc7f` was extracted over the `a9f3c47` tree, which
    differs only in four tracked files; 925 files were verified by SHA-256 and
    `CODE_COMMIT` holds the full hash (the earlier one is kept in `logs/`). Only `.pyc`
    files built on the host contain CR.
  - **Data.** No data file was sent from the workstation. The 68 remaining training files
    and fold manifests were copied from the screening-v3 run folder. All 72 match the
    contract-v2 materialization record (`logs/EXPECTED_DATA_SHA256SUMS`). The run folder
    holds no test file.
- **Start.** `run_g1_usual.sh` started at 19:14:54 UTC (pid 10339), disconnect-safe
  through `setsid nohup`, with its exit code to `logs/exit_code_usual`. The plan
  (contract `c78f03dc…`) has 2,160 jobs on 36 datasets: 1,800 inner folds released and 360
  final fits blocked, with `external_test_accessed` false.
- **Registry.** `g1-local-usual-inner-v1` was added to `manifests/remote_jobs.json` as
  `running`.
- **After return.** The plan state and the MLflow store are copied back hash-checked. The
  selected epochs per dataset and seed feed the G1 final-fit releases.

## R-292 · 2026-11-24 · Execution successor of evaluation protocol v6 drafted (DEP-6)

- **Request (project owner, 2026-11-24, "Sim, rascunhar").** Close the gap in the
  statistical fixture and draft the execution successor of protocol v6. Nothing was run
  on real data, and no test partition was read.
- **Gap.** Protocol v6 added one aggregation rule to v3: below ten dependency clusters
  the cross-dataset reading is descriptive, a median paired difference "with interval"
  and win/tie/loss, with no p-value. `summarize_cluster_effects` gave the median and
  win/tie/loss but no interval.
- **Code.** `capsprom.statistical_comparison.cluster_median_bootstrap_interval` is a
  percentile bootstrap over dependency clusters of the median cluster effect. It uses the
  confidence, resample count, and seed of v6 `uncertainty` (0.95, 10,000, 20260715).
  Clusters are resampled, never datasets or seeds. Nothing else in the module changed.
- **Fixtures (`tests/test_statistical_comparison.py`).**
  - The minimum of 10 and `dataset_as_unit_forbidden` are read from v6.
  - Six clusters give no Wilcoxon, win/tie/loss 4/1/1, and a reproducible interval that
    contains the median within the observed range; ten clusters run Wilcoxon.
  - Eight datasets in one cluster and one in another count as two clusters.
  - Empty input and an invalid confidence are refused.
- **Successor.** `configs/evaluation_protocol_v6_execution_v1.yaml` (`47ec75ff…`), status
  `draft_pending_owner_approval`, pins v6 (`20452007…`) and changes no inference rule. It
  records the evidence for each v6 gate and proposes eight of them as true:
  - eligibility manifest v5 approved (R-162);
  - dependency manifest v5 complete (R-158), with a cluster for each of the 36 datasets;
  - grouped builds v3 (R-105, R-106) and v6 (R-142, R-144) complete;
  - record-level cross-dataset exclusion complete under exclusion contract v3 (R-214 to
    R-221);
  - source label semantics reviewed: the audit for the 13 datasets of manifest v4, and
    E6 pass for the 23 iPro-MP datasets (R-118);
  - group bootstrap fixture validated (R-056);
  - statistical aggregation fixture validated: the v3 report plus the v6 additions above.
  `confirmatory_ranking_enabled` is proposed false, and the successor adds
  `test_evaluation_enabled: false`. Every gate in the file stays false while it is a
  draft.
- **Tests.** `tests/test_evaluation_protocol_v6_execution.py` checks the v6 pin, that
  every v6 gate has evidence, the evidence hashes, the cluster and E6 coverage of the 36
  datasets, and the closed draft.
- **Spec.** The DEP-6 row of `specs/modeling_methodology.md` names the draft.
- **Still pending.** Owner approval of the successor. After it, test evaluation still
  needs the E3 locks, the final fits, and the test gate of each contract with its
  release.

## R-293 · 2026-11-24 · Execution successor of evaluation protocol v6 approved

- **Approval (project owner, 2026-11-24, "Aprovar sucessor").** The owner approved
  `configs/evaluation_protocol_v6_execution_v1.yaml`, drafted in R-292 (now `85f13174…`).
  Its status is `approved_execution_gates_set`, with `approved_on`, `approved_by`, and
  `approval_log` R-293, and `owner_approval` true.
- **Gates set true.** The eight evidenced gates of protocol v6:
  `eligibility_manifest_v5_approved`, `dependency_manifest_complete`,
  `grouped_domain_window_build_v3_complete`, `grouped_domain_window_build_v6_complete`,
  `record_level_cross_dataset_exclusion_complete`,
  `source_label_semantics_review_complete`, `group_bootstrap_fixture_validated`, and
  `statistical_aggregation_fixture_validated`. Protocol v6 itself is unchanged.
- **Still false.** `confirmatory_ranking_enabled` and `test_evaluation_enabled`. They
  open only after the E3 locks and final fits, by a separate owner decision. Each test
  evaluation also needs the test gate of its contract and its own release.
- **Effect on E3.** DEP-6 is met except for the test gate itself. The remaining E3
  dependencies are the G1 final-fit releases (after release 3 returns), the local G3
  search and its final-fit step, and the test decision.
- **Spec.** The DEP-6 row of `specs/modeling_methodology.md` says "approved".

## R-294 · 2026-11-24 · G1 final-fit releases drafted

- **Request (project owner, 2026-11-24, "Rascunhar as releases de fits finais do G1").**
  The releases are drafts only. Nothing was sent, run, or opened on a host.
- **Releases.** There is one release per G1 local contract. Each has status
  `draft_pending_owner_authorization`, and its three gates (`final_fits_enabled`,
  `external_test_enabled`, `embedding_jobs_enabled`) are false. Once authorized, each
  opens only `final_fits_enabled`, through `scripts/run_bounded_final_fit_tranche.py`.
  - `configs/g1_local_cnnprom_table2_ecoli_v1_final_release_v1.yaml` (`ffd6c41b…`):
    10 final fits. Its inner folds completed in R-289.
  - `configs/g1_local_cnnprom_table2_bacillus_v1_final_release_v1.yaml` (`f8e5d309…`):
    10 final fits. Its inner folds completed in R-289.
  - `configs/g1_local_cnnprom_usual_v1_final_release_v1.yaml` (`69d4ff33…`): 360 final
    fits. It starts only after the inner folds of release 3 (R-291) have returned
    complete.
  - Together they hold the 380 final fits of the 2,280 that contract v2 plans.
- **Procedure.**
  - Strategy A is primary: each fit trains on all training rows for the selected epoch.
  - `refresh-neural-canonical-readiness` sets the epoch per dataset and seed as the lower
    median of its five fold best epochs. The runner refuses a fit that is not
    `ready_for_final_fit`.
  - Strategy C is a sensitivity (R-189). It trains nothing: it is computed at test
    evaluation from the inner-fold checkpoints, so those stay on the host.
  - Host: bioserver03, in the inner-fold run folder. The code is the LF archive of the
    authorizing commit. The staged files are rechecked against the materialization
    record before the start.
  - Never at the same time as release 3, the local G3 search, or the E15 screening.
  - Plan state and MLflow store come back hash-checked; models and checkpoints stay on
    the host.
- **Dry check.** On scratch copies of the two returned plan states (R-289),
  `refresh_canonical_final_fit_readiness` marked all 10 fits of each dataset ready. The
  selected epochs equal the readout of R-289:
  - *E. coli*: 3, 14, 6, 22, 12, 10, 16, 11, 7, 7;
  - *B. subtilis*: 8, 8, 8, 8, 6, 10, 7, 9, 7, 6.
  The copies are not a run record.
- **Tests.** `tests/test_g1_local_contracts.py` checks:
  - the contract hash and the inner-fold release each release names;
  - the dataset and seed scope and the bounded maximum;
  - the 380 fits in total;
  - the closed gates;
  - that the check opens a listed fit only once the gate is true, and refuses an
    unlisted seed or a release that also opens external test.
- **Still pending.** Owner authorization of each release. Test evaluation stays closed
  (`test_evaluation_enabled` false, R-293).

## R-295 · 2026-11-24 · G1 final-fit releases 1 and 2 authorized

- **Authorization (project owner, 2026-11-24, "Autorizar 1 e 2").** The owner authorized
  the two Table 2 final-fit releases drafted in R-294. Each now has status `authorized`
  and `final_fits_enabled` true; `external_test_enabled` and `embedding_jobs_enabled`
  stay false, and no other field changed.
  - `configs/g1_local_cnnprom_table2_ecoli_v1_final_release_v1.yaml` (`a426976e…`):
    10 final fits on CNNProm *E. coli*.
  - `configs/g1_local_cnnprom_table2_bacillus_v1_final_release_v1.yaml` (`cde082fd…`):
    10 final fits on CNNProm *B. subtilis*.
- **Not authorized.** Final release 3 (`cnnprom_usual`, 360 fits) stays a draft until the
  inner folds of release 3 have returned complete.
- **Start condition.** The GPU is held by inner-fold release 3 (R-291), and the releases
  forbid sharing it, so these 20 fits start only after release 3 has ended. Before the
  start: the authorizing commit, the LF code archive verified on the host, the recheck
  of the staged files against the materialization record, readiness refreshed on the
  host plans, and the registry entry.
- **State.** Nothing was sent or started. No test evaluation.

## R-296 · 2026-11-24 · Search release of the local G3 study authorized

- **Authorization (project owner, 2026-11-24, "Authorize the release").** The owner
  authorized the search release drafted in R-283.
  `configs/capsprom_g3_local_study_v1_search_release_v1.yaml` (`5bd28ed1…`) now has
  status `authorized` and `search_enabled` true; it opens no other gate, and no other
  field changed. Its pins still match: study contract `e174c721…`, frozen space
  `b53dea8c…`, training contract v2 `a40f7634…`, materialization record `40fc34b8…`.
- **Start condition.** The RTX 3060 is held by G1 inner-fold release 3 (R-291), and the
  20 G1 final fits (R-295) are chained after it. The search starts only when no other job
  holds the GPU, and never at the same time as the E15 screening (R-272); the owner sets
  the order. Before the start: the authorizing commit, the LF code archive verified on the
  host, the copy and recheck of the staged files against the materialization record, and
  the registry entry.
- **State.** Nothing was sent or started. No test evaluation.

## R-297 · 2026-11-25 · G1 inner-fold release 3: outcome and timing

- **Run.** `run_g1_usual.sh` (code `8d4fc7fc`) ran from 2026-11-24T19:14:54Z to
  2026-11-25T05:43:29Z, 10 h 29 min of wall clock, and ended with exit 0. All 1,800 inner
  fits of the 36 datasets completed and none was retried. `external_test_accessed` stayed
  false. The 360 final fits stay `blocked_pending_epoch_selection`. The GPU was idle
  afterwards. The sum of fit times is 10.3 h, below the 15 to 35 h estimated in R-289.
- **Return.** Copied to `outputs/remote_snapshots/g1_local_v1/` and hash-matched with the
  host: `usual/plan_state.json` (`ca6f2417…`), `mlflow.db` (`a3eb5a1b…`, the shared store,
  which now also holds releases 1 and 2), and `run_usual.log` (`e7c8fa07…`). The registry
  entry `g1-local-usual-inner-v1` is `completed`. The watcher on the workstation stopped
  with a local error before the end; the outcome was read on the host instead.
- **Readout (inner validation only; nothing here is a test result or a performance
  claim).** Per dataset, over 10 seeds × 5 folds:
  - Mean fit time ranges from 10.2 s (646 rows) to 51.8 s (30,120 rows).
  - The median fold best epoch ranges from 2 to 10. Fits that reached the 50-epoch
    ceiling: 0 to 3 per dataset, 39 in all.
  - The selected epoch per seed (`lower_median_fold_best_epoch`) is 1 to 3 on all seeds of
    the eight iPro-MP datasets with more than 14,000 training rows (02, 03, 10, 13, 15, 16,
    17, and on 22, 7,110 rows). Their median inner MCC per seed is 0.37 to 0.86; on 15
    (*P. putida*), 17 (*S. meliloti*), 10 (*E. coli* K-12), and 02 (*B. japonicum*) it is
    below 0.55. On the other 28 datasets the selected epochs range from 1 to 23.
  - Median inner MCC per seed (mean over folds) ranges from 0.367 (iPro-MP 15) to 0.901
    (iPro-MP 11).
  - The per-dataset table is produced by the scratch readout over the plan state and the
    MLflow store; the plan state holds every fold's best epoch and validation MCC.
- **What this decides.** Nothing yet. The early best epoch on the large iPro-MP sets is
  the published architecture under the fixed contract; no hyperparameter or rule changes.
  Final release 3 (360 fits) stays a draft until the owner authorizes it.
- **Next.** The 20 final fits of final releases 1 and 2 (R-295) are chained now that the
  GPU is free (owner instruction "Sim, commitar e encadear").

## R-298 · 2026-11-25 · G1 final-fit releases 1 and 2 staged and started

- **Instruction (project owner, 2026-11-24, "Sim, commitar e encadear").** Start the 20
  final fits once inner-fold release 3 has ended. The authorizing commit is `0dc64ee`
  (R-294, R-295).
- **Pre-checks.** Release 3 had ended with exit 0 (R-297). At 10:10 UTC the RTX 3060 was
  idle (0%, 1 MiB) and no capsprom process was running.
- **Staging in `/mnt/nupeb/dprom/g1_local_v1`.**
  - **Code.** The LF git archive of `0dc64ee` was extracted over the `8d4fc7f` tree; 930
    files were verified by SHA-256, and `CODE_COMMIT` holds the full hash (the earlier one
    is kept in `logs/`). No CR in `configs`, `src`, or `scripts`.
  - **Data.** No data file was sent. The 72 staged training files and fold manifests match
    the contract-v2 materialization record again (`logs/EXPECTED_DATA_SHA256SUMS`).
  - **Readiness.** `refresh-neural-canonical-readiness` was run on the host plans of both
    Table 2 contracts; their plan states before the refresh are kept in `logs/`. All 10
    final fits of each are `ready_for_final_fit`, with the selected epochs of R-289:
    *E. coli* 3, 14, 6, 22, 12, 10, 16, 11, 7, 7 and *B. subtilis* 8, 8, 8, 8, 6, 10, 7,
    9, 7, 6 (seeds 13 to 293). `external_test_accessed` is false in both.
- **Start.** `run_g1_final.sh` started at 10:12:34 UTC (pid 18158), disconnect-safe through
  `setsid nohup`. It runs the *E. coli* tranche, then the *B. subtilis* tranche, stops at
  the first failure, and writes its exit code to `logs/exit_code_final`.
- **Registry.** `g1-local-table2-final-v1` was added to `manifests/remote_jobs.json` as
  `running`.
- **After return.** The plan states and the MLflow store are copied back hash-checked. The
  final models stay on the host; no test evaluation is enabled.

## R-299 · 2026-11-25 · G1 final-fit releases 1 and 2: outcome

- **Run.** `run_g1_final.sh` (code `0dc64ee2`) ended at 10:15:37 UTC with exit 0, 3 min
  3 s after its start. The *E. coli* tranche took 1 min 45 s and the *B. subtilis* tranche
  1 min 18 s; peak memory was about 1.8 GB.
- **Plans.** All 10 final fits of each dataset are `completed_final_fit_training`, each on
  the first attempt, at the selected epochs of R-298, on all training rows (3,071 and
  1,098). Each holds its checkpoint hash, the release hash (`a426976e…` and `cde082fd…`),
  and its MLflow run. `external_test_accessed` stayed false.
- **Return.** Copied to `outputs/remote_snapshots/g1_local_v1/final/` and hash-matched with
  the host: `table2_ecoli/plan_state.json` (`74144121…`),
  `table2_bacillus/plan_state.json` (`309f2bb9…`), `mlflow.db` (`e3ab0b1c…`), and
  `run_final.log`. The final models and the inner-fold checkpoints (for strategy C) stay
  on the host. The registry entry `g1-local-table2-final-v1` is `completed`.
- **State.** The GPU is idle. Final release 3 (`cnnprom_usual`, 360 fits) stays a draft
  until the owner authorizes it. No test evaluation: it needs its own contract gate and
  release.

## R-300 · 2026-11-25 · G1 final-fit release 3 authorized

- **Authorization (project owner, 2026-11-25, "Authorize final release 3").** The owner
  authorized the `cnnprom_usual` final-fit release drafted in R-294, now that its inner
  folds have returned complete (R-297).
  `configs/g1_local_cnnprom_usual_v1_final_release_v1.yaml` (`2f66df4e…`) now has status
  `authorized` and `final_fits_enabled` true; `external_test_enabled` and
  `embedding_jobs_enabled` stay false. Its start condition now names R-297, and no other
  field changed. The contract pin (`c78f03dc…`) still matches.
- **Scope.** 360 final fits (36 datasets × 10 seeds), strategy A, each at the epoch that
  `refresh-neural-canonical-readiness` selects from its five inner folds. Rough cost from
  the inner-fold epoch times: about 35 min of fitting, plus overhead.
- **Start condition.** The RTX 3060 is idle. The release and the local G3 search (R-296)
  never share it, and neither runs with the E15 screening (R-272); the owner sets the order.
  Before the start: the authorizing commit, the LF code archive verified on the host, the
  data recheck, readiness refreshed on the host plan, and the registry entry.
- **Tests.** `tests/test_g1_local_contracts.py` now expects all three final-fit releases
  authorized, each opening only `final_fits_enabled`.
- **State.** Nothing was sent or started. No test evaluation.

## R-301 · 2026-11-25 · G1 final-fit release 3 staged and started

- **Instruction (project owner, 2026-11-25, "Commit and start").** The authorizing commit
  is `3a3102a` (R-300); it holds only G1 files.
- **Pre-checks.** The RTX 3060 was idle (0%, 1 MiB) and no capsprom process was running.
- **Staging in `/mnt/nupeb/dprom/g1_local_v1`.**
  - **Code.** The LF git archive of `3a3102a` was extracted over the `0dc64ee` tree; 930
    files were verified by SHA-256, and `CODE_COMMIT` holds the full hash (the earlier one
    is kept in `logs/`).
  - **Data.** No data file was sent. The 72 staged training files and fold manifests match
    the contract-v2 materialization record again.
  - **Readiness.** `refresh-neural-canonical-readiness` on the host plan (contract
    `c78f03dc…`) set all 360 final fits to `ready_for_final_fit`; every selected epoch
    equals the lower median of its five fold best epochs in the plan. The plan state
    before the refresh is kept in `logs/`. `external_test_accessed` is false.
- **Start.** `run_g1_final_usual.sh` started at 10:25:25 UTC (pid 19147), disconnect-safe
  through `setsid nohup`, with its exit code to `logs/exit_code_final_usual`.
- **Registry.** `g1-local-usual-final-v1` was added to `manifests/remote_jobs.json` as
  `running`.
- **After return.** The plan state and the MLflow store are copied back hash-checked; the
  final models stay on the host. No test evaluation is enabled.

## R-302 · 2026-11-25 · G1 final-fit release 3: outcome; G1 local training complete

- **Run.** `run_g1_final_usual.sh` (code `3a3102a8`) ended at 11:10:25 UTC with exit 0,
  45 min of wall clock; peak memory was about 1.8 GB. The GPU was idle afterwards and no
  capsprom process was left.
- **Plan.** All 360 final fits are `completed_final_fit_training`, each on the first
  attempt, at the selected epochs of R-301, with 360 distinct checkpoint hashes, the
  release hash (`2f66df4e…`), and their MLflow runs. `external_test_accessed` stayed false.
- **Return.** Copied to `outputs/remote_snapshots/g1_local_v1/final/` and hash-matched with
  the host: `usual/plan_state.json` (`7547d91d…`), `mlflow.db` (`216e0774…`, the shared
  store, now with every G1 run), and `run_final_usual.log`. The final models and the
  inner-fold checkpoints (for strategy C) stay on the host. The registry entry
  `g1-local-usual-final-v1` is `completed`.
- **G1 state.** The three local execution contracts have completed both stages: 1,900
  inner fits and 380 final fits. What remains for G1 is test evaluation, which needs its
  own contract gate and release, and `confirmatory_ranking_enabled` and
  `test_evaluation_enabled` of the v6 execution successor stay false.

## R-303 · 2026-11-25 · Local G3 search staged and started

- **Instruction (project owner, 2026-11-25, "Start the G3 search").** The authorizing commit
  is `a863ad1` (R-296).
- **Pre-checks.** G1 final-fit release 3 had ended (R-302). The RTX 3060 was idle (0%,
  1 MiB) and no capsprom, recon, or screening process was running, so the E15 screening of
  R-272 was not running.
- **Staging in `/mnt/nupeb/dprom/capsprom_g3_local_study_v1`** (new run folder, durable
  storage, R-245).
  - **Code.** The LF git archive of `a863ad1` was sent; 930 files were verified by SHA-256,
    and `CODE_COMMIT` holds the full hash. No CR in `configs`, `src`, or `scripts`.
  - **Data.** No data file was sent from the workstation. The 72 training files and fold
    manifests of contract v2 were copied on the host from the screening-v3 run folder to
    their contract-v2 paths. All 72 match the materialization record, and on the host
    `check_materialized` accepted them and `gate("search_enabled")` accepted the release
    (study `e174c721…`, 36 datasets). The run folder holds no test file.
  - **Environment.** torch 2.11.0+cu128 with CUDA available, mlflow 3.17.1.
- **Start.** `run_g3_search.sh` started at 12:42:29 UTC (pid 23689), disconnect-safe through
  `setsid nohup`. It runs
  `scripts/run_g3_local_study.py search --release configs/capsprom_g3_local_study_v1_search_release_v1.yaml --device cuda`,
  writes the final report to `logs/search_report.json`, and writes its exit code to
  `logs/exit_code`. One minute later the GPU was at 92% and the first ledger
  (`cdbprom-anabaena-sp.orig-common-v1`) existed.
- **Registry.** `capsprom-g3-local-study-v1-search` was added to
  `manifests/remote_jobs.json` as `running`.
- **Duration.** About 80 h before pruning (R-283). The GPU stays reserved for the search;
  the E15 screening and any G1 job wait until it ends. Progress is read with
  `scripts/run_g3_local_study.py report` on the host, on owner request.

## R-304 · 2026-11-28 · Local G3 search: outcome and rule-B locks

- **Run.** `run_g3_search.sh` (code `a863ad11`) ran from 2026-11-25T12:42:29Z to
  2026-11-27T23:43:47Z, 59 h 01 min of wall clock, and ended with exit 0. Peak memory was
  2.2 GB. All 36 studies finished with 50 trials each, none running. Across the studies,
  7,146 fits ran out of a maximum of 9,000, and pruning stopped the rest. The estimate was
  about 80 h (R-283). The GPU was idle afterwards and no capsprom process was left.
- **Return (release R-283, owner instruction "Log and commit").** The 36 ledgers, the
  MLflow store (`440cf2b9…`), `logs/search_report.json` (`6ae53ca8…`), and `run.log` were
  copied to `outputs/remote_snapshots/capsprom_g3_local_study_v1/`. All 39 files match the
  host checksum list `logs/RETURN_SHA256SUMS`. The per-fit results and checkpoints, 214 GB,
  stay in the host run folder. The registry entry `capsprom-g3-local-study-v1-search` is
  `completed`.
- **Rule-B locks (inner validation only; nothing here is a test result or a performance
  claim).** The value of a selected trial is optimistic, since it is a maximum over the
  trials of its own study on the same five folds (specs/modeling_methodology.md, the
  stage table). Each lock is the rule-B choice from the report: the smallest eligible
  trial within delta of the best.

  | Dataset | Completed / pruned | Fits | Lock trial | Lock inner MCC | Best inner MCC | Parameters, lock (best) | Lock configuration (filters, kernel, primary channels, dim, kernel, stride, routing, gradient, learning rate, batch) | Ledger |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | `cdbprom-anabaena-sp` | 24 / 26 | 188 | 23 | 0.856 | 0.860 | 382,671 (485,039) | 224, 13, 13, 11, 7, 2, 3, full, 0.0007451, 32 | `14569b5d…` |
  | `cdbprom-bacillus-amyloliquefaciens` | 31 / 19 | 203 | 35 | 0.724 | 0.731 | 669,744 (778,000) | 288, 13, 18, 8, 9, 1, 2, final, 0.0006747, 64 | `bf1abaa8…` |
  | `cdbprom-chlamydophila-pneumoniae` | 30 / 20 | 204 | 34 | 0.808 | 0.818 | 818,479 (942,405) | 288, 11, 13, 11, 13, 1, 3, final, 0.0007023, 32 | `0f26552a…` |
  | `cdbprom-corynebacterium-glutamicum` | 31 / 19 | 203 | 27 | 0.900 | 0.908 | 666,757 (738,138) | 224, 13, 15, 11, 9, 1, 4, full, 0.0007561, 32 | `392811e8…` |
  | `cdbprom-helicobacter-pylori` | 22 / 28 | 174 | 7 | 0.949 | 0.956 | 691,158 (1,608,822) | 384, 9, 15, 10, 9, 2, 4, final, 0.0006685, 64 | `5c4d0b6f…` |
  | `cdbprom-klebisiella-pneumoniae` | 36 / 14 | 220 | 12 | 0.867 | 0.875 | 635,704 (1,209,024) | 288, 11, 19, 8, 7, 1, 4, final, 0.0005371, 32 | `0e218f27…` |
  | `cdbprom-mycrobacterium-tuberculosis` | 19 / 31 | 171 | 4 | 0.900 | 0.905 | 735,596 (1,706,955) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `e6486e88…` |
  | `cdbprom-pseudonomas-aeruginosa` | 27 / 23 | 197 | 4 | 0.822 | 0.828 | 735,596 (883,930) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `39e7da72…` |
  | `cdbprom-salmonella-typhimurium` | 23 / 27 | 179 | 39 | 0.885 | 0.893 | 484,680 (542,933) | 352, 13, 13, 8, 7, 1, 3, final, 0.000742, 64 | `15841759…` |
  | `cdbprom-streptomyces-coelicolor` | 24 / 26 | 180 | 4 | 0.881 | 0.890 | 735,596 (1,134,400) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `08b7e672…` |
  | `cdbprom-synechocistis` | 33 / 17 | 205 | 17 | 0.900 | 0.904 | 693,580 (1,612,332) | 320, 13, 14, 10, 9, 1, 2, final, 0.0006627, 32 | `c00c75bf…` |
  | `cnnprom-bacillus-subtilis` | 30 / 20 | 202 | 31 | 0.848 | 0.857 | 865,179 (1,418,378) | 288, 13, 17, 11, 9, 1, 4, final, 0.0007227, 32 | `a912e7db…` |
  | `cnnprom-ecoli-sigma70` | 34 / 16 | 216 | 33 | 0.818 | 0.827 | 1,172,096 (1,296,536) | 288, 9, 28, 8, 11, 1, 3, full, 0.0006512, 64 | `99061e40…` |
  | `ipro-mp-01-acinetobacter-baumannii-atcc-17978` | 23 / 27 | 181 | 4 | 0.839 | 0.846 | 735,596 (1,838,188) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `294622e6…` |
  | `ipro-mp-02-bradyrhizobium-japonicum-usda-110` | 31 / 19 | 205 | 4 | 0.549 | 0.559 | 735,596 (1,834,410) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `b4ed2091…` |
  | `ipro-mp-03-burkholderia-cenocepacia-j2315` | 33 / 17 | 209 | 7 | 0.771 | 0.778 | 691,158 (1,041,624) | 384, 9, 15, 10, 9, 2, 4, final, 0.0006685, 64 | `a3b6ab9b…` |
  | `ipro-mp-04-campylobacter-jejuni-rm1221` | 28 / 22 | 202 | 3 | 0.835 | 0.841 | 1,209,024 (1,902,714) | 288, 9, 36, 8, 7, 1, 4, final, 0.0005821, 32 | `ee5589f0…` |
  | `ipro-mp-05-campylobacter-jejuni-subsp-jejuni-81116` | 32 / 18 | 204 | 47 | 0.819 | 0.828 | 558,255 (873,766) | 256, 13, 13, 11, 7, 1, 3, final, 0.0007496, 32 | `2880cd15…` |
  | `ipro-mp-06-campylobacter-jejuni-subsp-jejuni-81-176` | 33 / 17 | 213 | 15 | 0.826 | 0.835 | 864,532 (1,199,795) | 224, 13, 18, 10, 13, 1, 4, full, 0.0007628, 32 | `6e5076d3…` |
  | `ipro-mp-07-campylobacter-jejuni-subsp-jejuni-nctc-11168` | 28 / 22 | 194 | 4 | 0.832 | 0.842 | 735,596 (1,597,266) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `5c97bbdf…` |
  | `ipro-mp-08-corynebacterium-diphtheriae-nctc-13129` | 23 / 27 | 185 | 49 | 0.895 | 0.903 | 1,130,392 (1,268,032) | 224, 13, 39, 8, 7, 1, 3, final, 0.0007075, 32 | `2a2459b3…` |
  | `ipro-mp-09-corynebacterium-glutamicum-atcc-13032` | 32 / 18 | 206 | 7 | 0.910 | 0.918 | 691,158 (1,728,216) | 384, 9, 15, 10, 9, 2, 4, final, 0.0006685, 64 | `9998b5c7…` |
  | `ipro-mp-10-escherichia-coli-k-12-mg1655` | 34 / 16 | 210 | 21 | 0.549 | 0.556 | 1,141,522 (1,601,227) | 288, 9, 22, 11, 9, 1, 2, full, 0.0005517, 64 | `1f1d0358…` |
  | `ipro-mp-11-haloferax-volcanii-ds2` | 37 / 13 | 219 | 32 | 0.914 | 0.915 | 571,712 (666,040) | 352, 13, 12, 8, 11, 1, 2, final, 0.0005474, 64 | `2445c18b…` |
  | `ipro-mp-12-helicobacter-pylori-26695` | 27 / 23 | 197 | 4 | 0.882 | 0.889 | 735,596 (943,964) | 352, 13, 14, 10, 9, 1, 3, final, 0.0006628, 64 | `48eed30a…` |
  | `ipro-mp-13-nostoc-sp-pcc-7120` | 26 / 24 | 192 | 7 | 0.868 | 0.874 | 691,158 (735,596) | 384, 9, 15, 10, 9, 2, 4, final, 0.0006685, 64 | `4c7a383e…` |
  | `ipro-mp-14-paenibacillus-riograndensis-sbr5` | 29 / 21 | 197 | 42 | 0.620 | 0.628 | 853,760 (959,000) | 320, 9, 24, 8, 7, 1, 2, final, 0.0005946, 32 | `172d9e85…` |
  | `ipro-mp-15-pseudomonas-putida-kt2440` | 32 / 18 | 206 | 28 | 0.411 | 0.411 | 1,294,456 (1,294,456) | 448, 9, 23, 8, 11, 1, 2, final, 0.0006009, 64 | `a380d43b…` |
  | `ipro-mp-16-shigella-flexneri-5a-m90t` | 24 / 26 | 182 | 7 | 0.721 | 0.727 | 691,158 (1,839,050) | 384, 9, 15, 10, 9, 2, 4, final, 0.0006685, 64 | `e9311704…` |
  | `ipro-mp-17-sinorhizobium-meliloti-1021` | 36 / 11 | 216 | 41 | 0.494 | 0.497 | 1,077,395 (1,165,274) | 320, 9, 27, 9, 7, 1, 4, full, 0.0005611, 64 | `6211b55e…` |
  | `ipro-mp-18-staphylococcus-aureus-subsp-aureus-mw2` | 30 / 20 | 200 | 24 | 0.895 | 0.903 | 930,730 (1,423,378) | 256, 9, 26, 9, 7, 1, 2, final, 0.0005446, 32 | `a506333e…` |
  | `ipro-mp-19-staphylococcus-epidermidis-atcc-12228` | 25 / 25 | 181 | 30 | 0.893 | 0.898 | 585,472 (735,596) | 224, 13, 16, 10, 7, 1, 3, final, 0.0005861, 64 | `8782968c…` |
  | `ipro-mp-20-synechococcus-elongatus-pcc-7942` | 24 / 26 | 182 | 9 | 0.640 | 0.647 | 873,766 (3,194,147) | 224, 13, 18, 11, 11, 1, 4, final, 0.000764, 32 | `7f14ae2b…` |
  | `ipro-mp-21-thermococcus-kodakarensis-kod1` | 32 / 18 | 206 | 46 | 0.886 | 0.891 | 612,940 (709,450) | 320, 13, 14, 10, 7, 1, 3, final, 0.0006595, 32 | `e5f7faaf…` |
  | `ipro-mp-22-xanthomonas-campestris-pv-campestris-b100` | 31 / 19 | 203 | 26 | 0.856 | 0.858 | 876,144 (1,104,138) | 288, 9, 26, 8, 7, 1, 4, final, 0.0005533, 32 | `2ff336d3…` |
  | `ipro-mp-23-bacillus-subtilis-subsp-subtilis-168` | 34 / 16 | 214 | 35 | 0.831 | 0.835 | 745,946 (1,113,159) | 256, 11, 14, 11, 11, 1, 3, final, 0.0007538, 32 | `93092de9…` |

- **Reading.**
  - In every study the lock lies within 0.01 MCC of the best trial (median gap 0.007,
    largest 0.0099). It is often much smaller than the best trial, for example 735,596
    against 1,838,188 parameters on iPro-MP 01.
  - Lock inner MCC ranges from 0.411 (iPro-MP 15, *P. putida*) to 0.949 (CDBProm
    *H. pylori*). It is below 0.56 on iPro-MP 02, 10, 15, and 17, the datasets where the G1
    inner MCC was also low (R-297).
  - The 10 unpruned start-up trials have the same configuration in all 36 studies: their
    ledgers hold one configuration per trial number from 0 to 9, and 8 or more from trial
    10 on. Fourteen locks are start-up trials: trial 4 on 7 studies, trial 7 on 5, and
    trials 3 and 9 on one each. The other 22 locks are distinct TPE trials.
  - Boundary axes. `primary_stride` and `batch_size` have two values each in the frozen
    space, so every lock lies on their boundary by construction. Of the axes with more than
    two values, the lock is on the boundary of `convolution_kernel` (9 or 13 of 9, 11, 13)
    in 33 studies, `routing_iterations` in 20, `primary_dim` in 18, `primary_kernel` in 12,
    `convolution_filters` in 6, and `primary_channels` in 1. The space is fixed by its
    contract (R-279); nothing here changes it.
- **What this decides.** The 36 locks are fixed by the rule-B record, each with its
  ledger hash. They feed the G3 epoch selection and final fits, which need their own
  contract step and release. No test partition was read.

## R-305 · 2026-11-28 · G3 search: correction, R-121 reruns on iPro-MP 17, lock record, and the stage-3 contract drafted

- **Correction to R-304.** R-304 left out three failed trials. On iPro-MP 17
  (*S. meliloti*), trials 11, 12, and 25 failed on fold 4 with `CUDA out of memory`. The
  search process then held about 8.6 GB of the 11.6 GB GPU. The study had 36 completed,
  11 pruned, and 3 failed trials, not 36 and 11 alone. The other 35 studies had no failed
  trial. On folds 0 to 3 the three trials scored 0.508 to 0.513, above the best completed
  trial (0.497), so they could have changed the lock.
- **Reruns (owner instruction, 2026-11-28, "Rode novamente os trials").** An out-of-memory
  failure is an infrastructure failure under R-121 rule 1 (protocol v6
  `failure_types.infrastructure`): the same configuration and seed may be rerun, with the
  reason recorded.
  - **Code.** `search.rerun_infrastructure_failure` and `run_g3_local_study.py rerun-failed`
    (commit `7d2bffb`) fit only the missing folds of one failed trial. They record the
    earlier error and the reason in `infrastructure_reruns`. The trial keeps
    `sampler_state: failed`, so a resumed study replays as the sampler ran. Tests cover
    the rerun, the replay, a second failure, and the refusals.
  - **Run.** In the search run folder, with the code verified (930 files) and the data
    rechecked, `run_g3_rerun.sh` ran from 18:34:44 to 18:39:30 UTC with exit 0. Each trial
    ran in a fresh process on an idle GPU, with
    `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, which allocates memory differently
    but computes the same thing. The ledger before the reruns is kept on the host
    (`6211b55e…`).
  - **Outcome.** All three completed. Fold 4 scored 0.428 to 0.437, so their five-fold means
    are 0.4954, 0.4960, and 0.4930. These are within delta of the best (trial 43, 0.4975)
    but larger than the lock (1.85 to 2.07 million parameters against 1,077,395). The
    rule-B lock of iPro-MP 17 stays trial 41 (0.4942). It now has 39 completed and 11
    pruned trials, 219 fits, ledger `3bff99d4…`. The other 35 studies are unchanged.
  - **Return.** The ledger, the MLflow store (`74aba84f…`), the three rerun reports, and the
    run log are in `outputs/remote_snapshots/capsprom_g3_local_study_v1/`, hash-matched
    with the host. The copies from before the reruns are kept under `rerun_r305/`. The
    registry entry is `capsprom-g3-local-study-v1-rerun-r121`, `completed`.
- **Lock record.** `manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json`
  (`50df756e…`) is the hashed record of the 36 locks, which specs/modeling_methodology.md
  ("One opening") asks for before any test opening. It is built from the report written
  after the last rerun. Each lock entry carries its ledger hash, checked against the
  returned ledger. The record also holds the hashes of the search report, of the report
  before the reruns, and of the MLflow store, and the rerun record.
- **Stage-3 contract drafted (owner instruction, 2026-11-28, "Rascunhar o contrato dos fits
  finais do G3").** `configs/capsprom_g3_local_final_v1.yaml`, status
  `draft_pending_owner_approval`, with every gate closed. The study contract is
  hash-locked, so this contract executes its `final_fits` block, as the v6 execution
  successor does for protocol v6 (R-292). It pins the study contract, the lock record,
  the frozen space, training contract v2, and the materialization record.
  - **Epoch selection.** For each dataset and each of the ten run seeds: five inner folds
    with the training path of the search (`ReconFit`), at most 50 epochs, patience 15, then
    `lower_median_fold_best_epoch`. Fold checkpoints are kept for sensitivity C. Seed 42
    is rerun, not reused, and its comparison with the search fits is logged.
  - **Final fits.** Strategy A: all training rows for the selected epoch count, keeping
    the last-epoch weights (`run_fixed_epoch_training`).
  - **Plan.** 1,800 inner fits and 360 final fits, 2,160 in all, as the study contract
    plans. Rough cost 13 to 15 h, from the lock fits in the search store.
  - **Gates.** `epoch_selection_enabled` and `final_fits_enabled` are separate, as for G1.
    `test_evaluation_enabled` stays closed and needs its own step.
  - **Pending.** Owner approval in design, the final-stage driver with tests, and a
    release per gate.
  - **Tests.** `tests/test_g3_local_final_v1.py` checks the pins against the study
    contract. It also checks one rule-B lock per dataset, in training-contract order,
    inside the frozen space, with consistent boundary axes, and that the plan matches the
    study contract and the draft gates are closed.
- **State.** No test partition was read. The GPU is idle.

## R-306 · 2026-11-28 · G3 stage-3 contract approved in design

- **Approval (project owner, 2026-11-28, "Aprove").** The owner approved the contract drafted
  in R-305 as written. `configs/capsprom_g3_local_final_v1.yaml` (`4b5a88f9…`) now has
  status `design_approved_execution_blocked` and `owner_contract_approval` true. The
  owner-approval item is removed from `pending`. No other field changed, and its pins
  still match (study contract `e174c721…`, lock record `50df756e…`).
- **Gates.** `epoch_selection_enabled`, `final_fits_enabled`, and `test_evaluation_enabled`
  stay false.
- **Next.** The final-stage driver (`run_g3_local_study.py final`, with its plan state and
  tests), then a bounded release for epoch selection, and one for the final fits after
  the selected epochs have returned.
- **Tests.** `tests/test_g3_local_final_v1.py` now expects the approved status and the
  closed execution gates.
- **State.** Nothing was sent or started. No test partition was read.

## R-307 · 2026-11-28 · G3 stage-3 driver

- **Request (project owner, 2026-11-28, "Siga com o driver").** The driver for the stage-3
  contract (`configs/capsprom_g3_local_final_v1.yaml`, approved in design in R-306).
- **Code.**
  - **Module `src/capsprom/g3_final.py`.**
    - `load_final_stage` checks the five pins and the lock record: the study hash, the 36
      datasets in contract order, and each search ledger hash. The ledger check is on by
      default.
    - The plan state (`outputs/capsprom_g3_local_final_v1/plan_state.json`) holds 2,160
      jobs: per dataset and seed, five inner folds and one final fit. It is rewritten
      atomically after every fit. A rerun skips completed fits, and the run stops at the
      first failure with the error recorded.
    - `run_epoch_selection` trains the inner folds through `ReconFit`, the training path
      of the search, with the run seed, and a job folder and MLflow experiment per seed.
      When the five folds of a dataset and seed are done, the final job becomes
      `ready_for_final_fit` with `lower_median_fold_best_epoch`.
    - `run_final_fits` trains only ready jobs, with `run_fixed_epoch_training` on all
      training rows and no validation data (strategy A). It records the checkpoint and
      state hashes.
    - `seed_42_comparison` sets the seed-42 folds against the locked trial's search fits,
      for the log.
  - **Subcommand `run_g3_local_study.py final --stage epochs|final|report`.** `epochs`
    needs `epoch_selection_enabled` and `final` needs `final_fits_enabled`, each from the
    contract or from a release that opens it alone. `report` trains nothing. No test file
    is read.
- **Checks.**
  - **Tests.** Six new tests in `tests/test_g3_local_final_v1.py`, with stand-in fits,
    cover:
    - loading the locks, and refusing a changed pin;
    - the gates;
    - the order, and chunked resumes that equal an uninterrupted run;
    - the epoch rule;
    - final fits waiting for their folds, and failure and resume;
    - refusing a plan from another contract.
  - **CPU smoke run.** A run of the real wrappers in a scratch folder (one fold and one
    final fit, 2 epochs, *C. pneumoniae*) went through `ReconFit`,
    `run_fixed_epoch_training`, and MLflow without error. It is not a result.
  - **`make check`.** 737 passed.
- **State.** Not run on the host. Both gates stay closed; each stage needs a bounded
  release.

## R-308 · 2026-11-28 · G3 epoch-selection release drafted

- **Request (project owner, 2026-11-28, "Draft the release").** The release is a draft
  only. Nothing was sent or started.
- **Release.** `configs/capsprom_g3_local_final_v1_epochs_release_v1.yaml` (`7b9f8680…`),
  status `draft_pending_owner_authorization`, with every gate false. Once authorized it
  opens only `epoch_selection_enabled` of the stage-3 contract (`4b5a88f9…`), through
  `scripts/run_g3_local_study.py final --stage epochs --release`. It also pins the lock
  record (`50df756e…`).
- **Scope.**
  - The 1,800 inner folds of the 36 locks over the ten run seeds. Each final-fit job
    becomes `ready_for_final_fit`; no final fit and no test evaluation.
  - About 12 h, rough, on bioserver03, in the search run folder, with output under
    `outputs/capsprom_g3_local_final_v1`.
- **Data and code.** No file is sent from the workstation. The training files already in
  the run folder (R-303) are rechecked against the materialization record, and the
  driver refuses to start if a search ledger differs from the lock record. The code is
  an LF git archive of the authorizing commit, verified file by file.
- **Start condition.** The GPU is free, and the E15 screening of R-272 does not run at
  the same time. The owner sets the order.
- **Return.** The plan state, the stage report with the seed-42 comparison, and the MLflow
  store, with checksums. The fold checkpoints stay on the host. The selected epochs are
  logged and feed the final-fit release.
- **Tests.** `tests/test_g3_local_final_v1.py` checks that the release targets the
  contract hash, the lock record, and the seeds, and that it is refused while in draft. A
  copy with only `epoch_selection_enabled` open is accepted for that gate and refused for
  the final fits.

## R-309 · 2026-11-28 · G3 epoch-selection release authorized

- **Authorization (project owner, 2026-11-28, "Authorize it").** The owner authorized the
  release drafted in R-308.
  `configs/capsprom_g3_local_final_v1_epochs_release_v1.yaml` (`71881cc0…`) now has status
  `authorized` and `epoch_selection_enabled` true. `final_fits_enabled` and
  `test_evaluation_enabled` stay false, and no other field changed. Its pins still match:
  stage-3 contract `4b5a88f9…` and lock record `50df756e…`.
- **Start condition.** The RTX 3060 is idle. The run never shares it with the E15
  screening (R-272). Before the start come the authorizing commit, the LF code archive
  verified on the host, the data recheck, the ledger check against the lock record, and
  the registry entry.
- **State.** Nothing was sent or started. No test evaluation.

## R-310 · 2026-11-28 · G3 epoch selection staged and started

- **Instruction (project owner, 2026-11-28, "Commit and start").** The authorizing commit
  is `ac23fe8` (R-308, R-309).
- **Pre-checks.** The RTX 3060 was idle (0%, 1 MiB) and no capsprom process was running,
  so the E15 screening of R-272 was not running.
- **Staging in `/mnt/nupeb/dprom/capsprom_g3_local_study_v1`.**
  - **Code.** The LF git archive of `ac23fe8` was extracted over the `7d2bffb` tree; 935
    files were verified by SHA-256, and `CODE_COMMIT` holds the full hash (the earlier one
    is kept in `logs/`).
  - **Data and locks.** No data file was sent. The 72 staged training files and fold
    manifests match the materialization record again. On the host, `load_final_stage`
    accepted the stage-3 contract (`4b5a88f9…`) with all 36 search ledgers matching the
    lock record. The release (`71881cc0…`) was accepted for `epoch_selection_enabled`,
    and `prepare` found the materialized files unchanged. There was no earlier stage-3
    output.
- **Start.** `run_g3_epochs.sh` started at 20:05:04 UTC (pid 178042), disconnect-safe
  through `setsid nohup`, with its exit code to `logs/exit_code_epochs`. After 90 s the
  plan held 2,160 jobs: 1 inner fold completed, 1,799 pending, and 360 final fits blocked
  pending epoch selection.
- **Registry.** `capsprom-g3-local-final-v1-epochs` was added to
  `manifests/remote_jobs.json` as `running`.
- **Duration.** About 12 h. The GPU stays reserved for this run.

## R-311 · 2026-11-29 · G3 epoch selection: outcome

- **Run.** `run_g3_epochs.sh` (code `ac23fe8`) ran from 2026-11-28T20:05:04Z to
  2026-11-29T08:14:16Z, 12 h 09 min of wall clock, and ended with exit 0. The estimate was
  about 12 h (R-305). Peak memory was 2.0 GB. All 1,800 inner folds completed on the first
  attempt with no error, and 15 of them reached the 50-epoch ceiling. All 360 final-fit
  jobs are `ready_for_final_fit`. `test_partitions_read` stayed false. The GPU was idle
  afterwards.
- **Return (owner instruction "Log and commit").** The stage report
  (`logs/epochs_stage_report.json`, written on the host with `final --stage report`,
  which trains nothing) and the other results were copied to
  `outputs/remote_snapshots/capsprom_g3_local_final_v1/`: `plan_state.json`
  (`3e768cd6…`), `mlflow.db` (`14130c6a…`), `logs/epochs_report.json`, and `run_epochs.log`.
  All match the host list `logs/EPOCHS_RETURN_SHA256SUMS`. The fold checkpoints, 32 GB,
  stay on the host. The registry entry `capsprom-g3-local-final-v1-epochs` is `completed`.
- **Seed 42 against the search.** All 180 seed-42 folds reproduce the locked trial's
  search fits exactly: same best epoch and identical MCC in every fold. This training
  path is deterministic on this host.
- **Selected epochs (inner validation only; nothing here is a test result or a
  performance claim).**

  | Dataset | Selected epoch per seed (13, 29, 42, 71, 101, 137, 173, 211, 251, 293) | Median | Inner MCC per seed, median (range) | Folds with MCC below 0.2 |
  | --- | --- | --- | --- | --- |
  | `cdbprom-anabaena-sp` | 6, 6, 6, 8, 9, 9, 5, 7, 6, 12 | 6.5 | 0.853 (0.848 to 0.856) | 0 |
  | `cdbprom-bacillus-amyloliquefaciens` | 14, 13, 13, 13, 15, 12, 12, 12, 12, 14 | 13 | 0.715 (0.580 to 0.726) | 2 |
  | `cdbprom-chlamydophila-pneumoniae` | 10, 22, 17, 20, 12, 19, 17, 18, 17, 17 | 17 | 0.791 (0.720 to 0.808) | 0 |
  | `cdbprom-corynebacterium-glutamicum` | 12, 16, 15, 20, 15, 14, 14, 18, 13, 14 | 14.5 | 0.874 (0.717 to 0.908) | 1 |
  | `cdbprom-helicobacter-pylori` | 22, 16, 21, 17, 25, 26, 22, 21, 18, 22 | 21.5 | 0.946 (0.939 to 0.949) | 0 |
  | `cdbprom-klebisiella-pneumoniae` | 9, 10, 9, 9, 11, 9, 13, 12, 9, 10 | 9.5 | 0.863 (0.858 to 0.871) | 0 |
  | `cdbprom-mycrobacterium-tuberculosis` | 8, 6, 9, 8, 8, 9, 10, 8, 10, 9 | 8.5 | 0.896 (0.724 to 0.900) | 1 |
  | `cdbprom-pseudonomas-aeruginosa` | 10, 12, 15, 10, 13, 11, 11, 13, 9, 10 | 11 | 0.822 (0.817 to 0.829) | 0 |
  | `cdbprom-salmonella-typhimurium` | 15, 18, 17, 19, 26, 16, 15, 18, 14, 20 | 17.5 | 0.880 (0.870 to 0.888) | 0 |
  | `cdbprom-streptomyces-coelicolor` | 6, 6, 7, 8, 8, 5, 8, 7, 8, 8 | 7.5 | 0.880 (0.876 to 0.882) | 0 |
  | `cdbprom-synechocistis` | 7, 9, 7, 12, 7, 6, 9, 8, 6, 7 | 7 | 0.897 (0.727 to 0.903) | 1 |
  | `cnnprom-bacillus-subtilis` | 15, 10, 10, 18, 13, 15, 13, 15, 13, 12 | 13 | 0.850 (0.832 to 0.872) | 0 |
  | `cnnprom-ecoli-sigma70` | 14, 9, 10, 9, 12, 21, 16, 19, 12, 9 | 12 | 0.802 (0.789 to 0.818) | 0 |
  | `ipro-mp-01-acinetobacter-baumannii-atcc-17978` | 10, 9, 8, 11, 8, 8, 10, 8, 10, 9 | 9 | 0.829 (0.822 to 0.839) | 0 |
  | `ipro-mp-02-bradyrhizobium-japonicum-usda-110` | 2, 3, 3, 3, 3, 3, 3, 3, 3, 4 | 3 | 0.548 (0.539 to 0.553) | 0 |
  | `ipro-mp-03-burkholderia-cenocepacia-j2315` | 5, 4, 5, 4, 6, 4, 5, 4, 4, 4 | 4 | 0.769 (0.767 to 0.772) | 0 |
  | `ipro-mp-04-campylobacter-jejuni-rm1221` | 7, 6, 5, 7, 5, 6, 8, 5, 7, 5 | 6 | 0.834 (0.827 to 0.840) | 0 |
  | `ipro-mp-05-campylobacter-jejuni-subsp-jejuni-81116` | 5, 3, 5, 4, 5, 7, 5, 5, 4, 4 | 5 | 0.820 (0.804 to 0.825) | 0 |
  | `ipro-mp-06-campylobacter-jejuni-subsp-jejuni-81-176` | 4, 6, 5, 9, 5, 6, 7, 9, 10, 4 | 6 | 0.823 (0.665 to 0.831) | 1 |
  | `ipro-mp-07-campylobacter-jejuni-subsp-jejuni-nctc-11168` | 8, 10, 10, 8, 7, 12, 8, 8, 8, 8 | 8 | 0.829 (0.824 to 0.832) | 0 |
  | `ipro-mp-08-corynebacterium-diphtheriae-nctc-13129` | 5, 7, 11, 6, 7, 5, 5, 12, 4, 6 | 6 | 0.887 (0.881 to 0.895) | 0 |
  | `ipro-mp-09-corynebacterium-glutamicum-atcc-13032` | 6, 9, 6, 7, 7, 13, 10, 9, 8, 8 | 8 | 0.910 (0.909 to 0.913) | 0 |
  | `ipro-mp-10-escherichia-coli-k-12-mg1655` | 4, 3, 4, 4, 4, 5, 5, 5, 5, 4 | 4 | 0.547 (0.537 to 0.551) | 0 |
  | `ipro-mp-11-haloferax-volcanii-ds2` | 8, 7, 9, 10, 6, 6, 7, 7, 7, 7 | 7 | 0.912 (0.909 to 0.915) | 0 |
  | `ipro-mp-12-helicobacter-pylori-26695` | 7, 6, 8, 10, 8, 13, 9, 8, 9, 8 | 8 | 0.880 (0.876 to 0.883) | 0 |
  | `ipro-mp-13-nostoc-sp-pcc-7120` | 5, 5, 4, 3, 6, 5, 4, 6, 4, 5 | 5 | 0.867 (0.865 to 0.869) | 0 |
  | `ipro-mp-14-paenibacillus-riograndensis-sbr5` | 4, 4, 5, 5, 5, 5, 5, 4, 4, 3 | 4.5 | 0.620 (0.611 to 0.628) | 0 |
  | `ipro-mp-15-pseudomonas-putida-kt2440` | 4, 3, 8, 4, 5, 4, 4, 4, 4, 3 | 4 | 0.399 (0.312 to 0.411) | 3 |
  | `ipro-mp-16-shigella-flexneri-5a-m90t` | 4, 4, 4, 6, 4, 4, 4, 3, 5, 3 | 4 | 0.725 (0.719 to 0.727) | 0 |
  | `ipro-mp-17-sinorhizobium-meliloti-1021` | 4, 2, 3, 3, 3, 2, 2, 3, 2, 3 | 3 | 0.495 (0.489 to 0.497) | 0 |
  | `ipro-mp-18-staphylococcus-aureus-subsp-aureus-mw2` | 6, 8, 8, 7, 7, 6, 7, 11, 5, 6 | 7 | 0.894 (0.890 to 0.900) | 0 |
  | `ipro-mp-19-staphylococcus-epidermidis-atcc-12228` | 11, 15, 17, 12, 9, 10, 12, 12, 12, 13 | 12 | 0.889 (0.884 to 0.893) | 0 |
  | `ipro-mp-20-synechococcus-elongatus-pcc-7942` | 5, 4, 5, 4, 5, 5, 4, 6, 6, 4 | 5 | 0.636 (0.535 to 0.641) | 1 |
  | `ipro-mp-21-thermococcus-kodakarensis-kod1` | 5, 6, 5, 5, 5, 4, 4, 4, 5, 6 | 5 | 0.885 (0.882 to 0.888) | 0 |
  | `ipro-mp-22-xanthomonas-campestris-pv-campestris-b100` | 8, 6, 6, 6, 4, 13, 6, 7, 6, 6 | 6 | 0.849 (0.846 to 0.856) | 0 |
  | `ipro-mp-23-bacillus-subtilis-subsp-subtilis-168` | 11, 8, 8, 8, 6, 7, 11, 7, 8, 6 | 8 | 0.811 (0.648 to 0.831) | 2 |

- **Reading.**
  - Selected epochs range from 2 to 26, median 7. They are 3 to 5 on the large iPro-MP
    datasets (02, 03, 10, 13, 15, 16, 17), as in G1 (R-297).
  - Twelve of the 1,800 folds ended with an inner MCC below 0.2, 0 or close to it: the
    model predicted one class, though training completed with no error or NaN. Under
    protocol v6 this is neither an infrastructure nor a numerical failure, so the folds
    stand as recorded, and their best epochs enter the lower median of their seed. They
    are on CDBProm *B. amyloliquefaciens* (2), *C. glutamicum*, *M. tuberculosis*, and
    *Synechocistis* (1 each), and on iPro-MP 06 (1), 15 (3), 20 (1), and 23 (2). They
    explain the low minima of the inner MCC per seed in the table.
- **What this decides.** Nothing yet. The selected epochs feed the final-fit release.
  Nothing here reads a test partition.

## R-312 · 2026-11-29 · G3 final-fit release drafted

- **Request (project owner, 2026-11-29, "Draft the release").** The release is a draft
  only. Nothing was sent or started.
- **Release.** `configs/capsprom_g3_local_final_v1_final_release_v1.yaml` (`367e3877…`),
  status `draft_pending_owner_authorization`, with every gate false. Once authorized it
  opens only `final_fits_enabled` of the stage-3 contract (`4b5a88f9…`), through
  `scripts/run_g3_local_study.py final --stage final --release`. It pins three things:
  the lock record (`50df756e…`), the epoch-selection release (`71881cc0…`), and the
  returned plan state (`3e768cd6…`), which must still match on the host before the start.
- **Scope.**
  - 360 final fits, strategy A: each lock on all training rows for its selected epoch
    count (R-311), keeping the last-epoch weights. Strategy C trains nothing; its fold
    checkpoints stay on the host.
  - About 1 h, rough. This is the inner-fold time per epoch, times 1.25 for all rows,
    times the selected epochs, summed over the 360 fits.
  - Bioserver03, in the search run folder. No test evaluation.
- **Data and code.** As for the epoch selection (R-308): no file sent, data and ledgers
  rechecked, and the LF code archive of the authorizing commit verified file by file.
- **Start condition.** The GPU is free, and the E15 screening of R-272 does not run at
  the same time.
- **Return.** The plan state and the MLflow store, with checksums. The final models and
  the checkpoints stay on the host.
- **Tests.** `tests/test_g3_local_final_v1.py` checks that the release targets the
  contract hash, the lock record, the epoch-selection release, and the seeds. It also
  checks that it is refused while in draft, and that a copy with only
  `final_fits_enabled` open is accepted for that gate and refused for epoch selection.

## R-313 · 2026-11-29 · G3 final-fit release authorized

- **Authorization (project owner, 2026-11-29, "Autorizo rodar a estratégia A").** The owner
  authorized the release drafted in R-312 and asked to run it.
  `configs/capsprom_g3_local_final_v1_final_release_v1.yaml` (`3ea8d3bc…`) now has status
  `authorized` and `final_fits_enabled` true. `epoch_selection_enabled` and
  `test_evaluation_enabled` stay false, and no other field changed.
- **Epoch-floor sensitivity (owner decisions relayed from a side session, 2026-11-29).**
  Strategy A stays the primary. The owner decided to add a sensitivity whose final fits
  train for max(selected epoch, K) epochs. K is set per group and dataset by the tolerated
  loss on the inner validation curves. It has no confirmatory p-value, as for C (R-189).
  It needs its own versioned contract, code, and release before any run. It does not
  change these strategy-A fits.
- **Tests.** `tests/test_g3_local_final_v1.py` now checks the authorized release opening
  only `final_fits_enabled`.

## R-314 · 2026-11-29 · G3 final fits staged and started

- **Instruction (project owner, 2026-11-29, "Autorizo rodar a estratégia A").** The
  authorizing commit is `4b4515b` (R-312, R-313).
- **Pre-checks.** The RTX 3060 was idle (0%, 1 MiB) and no capsprom process was running.
- **Staging in `/mnt/nupeb/dprom/capsprom_g3_local_study_v1`.**
  - **Code.** The LF git archive of `4b4515b` was extracted over the `ac23fe8` tree; 936
    files were verified by SHA-256, and `CODE_COMMIT` holds the full hash.
  - **Checks.** No data file was sent.
    - The training files match the materialization record.
    - The 36 search ledgers match the lock record.
    - The plan state matches the copy returned in R-311 (`3e768cd6…`); a copy of it from
      before the run is kept in `logs/`.
    - The release (`3ea8d3bc…`) was accepted for `final_fits_enabled`.
- **Start.** `run_g3_final.sh` started at 22:56:01 UTC (pid 182807), disconnect-safe
  through `setsid nohup`, with its exit code to `logs/exit_code_final`. After 60 s,
  5 of the 360 final fits had completed.
- **Registry.** `capsprom-g3-local-final-v1-final` was added to
  `manifests/remote_jobs.json` as `running`.

## R-315 · 2026-11-29 · Epoch-floor sensitivity: contract, driver, provisional K, and measurement release drafted

- **Owner decisions (2026-11-29, made in a side session and relayed here; see R-313).**
  Strategy A stays the primary. The owner's words, in a side session (PT-BR), were "É para
  usar o máximo (piso)" and "Vamos utilizar a nova estratégia como sensibilidade". A
  sensitivity trains each final fit for max(selected epoch, K), with no confirmatory
  p-value. K is the largest value whose median, over a dataset's 50 inner folds, of
  MCC(best epoch) - MCC(epoch max(best, K)) stays at most 0.01 for that K and every
  smaller one. It is set per group and dataset, to match how protocol v6 computes
  effects. Where the stored curves end too early, the owner asked to measure the true K
  by rerunning the inner folds without early stopping up to 50 epochs ("Quero medir").
  The instruction here was "Avance na sensibilidade até deixar tudo pronto para ser
  executado".
- **Contract.** `configs/epoch_floor_sensitivity_v1.yaml` (`cdc88b11…`), status
  `draft_pending_owner_approval`, every gate closed.
  - **Units.** Each unit is an execution contract and dataset: G3 stage 3, and the three
    G1 contracts (Table 2 *E. coli*, Table 2 *B. subtilis*, `cnnprom_usual`).
  - **Pins.** It pins those contracts, the G3 lock record, and the v6 execution successor.
  - **Records.** They are keyed by a hash of the rule, measurement, and units blocks
    (`5949b9b7…`), so a status edit does not invalidate them.
  - **Reruns.** Each reruns on its unit's own training path. G3 uses `ReconFit`, with
    rows shuffled by the run seed. G1 uses the canonical data and training configuration,
    with rows shuffled by seed 42. Each rerun must reproduce the stored curve on every
    shared epoch.
  - **Floor fits.** A floor fit equal to the selected epoch reuses the strategy-A fit by
    its hash.
- **Code (commit `4cc9720` and this commit).**
  - **`src/capsprom/epoch_floor.py`.** It holds the rule (`floor_k`, which marks
    `needs_extension` when a curve ends before the rule does), the collection of stored
    curves, the K records, the measurement plan, the floor-fit plan with reuse, and the G1
    and G3 training paths. Its gates also require `owner_contract_approval`.
  - **`scripts/run_epoch_floor_sensitivity.py`.** Subcommands `collect`, `k`,
    `measure`, `floor`, and `report`.
  - **Tests.** `tests/test_epoch_floor_sensitivity_v1.py`, 6 tests. A CPU smoke run of
    the real G1 and G3 rerun and floor-fit paths in a scratch root completed (shortened
    patience); it is not a result.
- **Curves collected (read only, on bioserver03).** The code (`4cc9720`) was extracted into
  the G1 run folder (the `3a3102a` commit is kept in `logs/`) and into a separate code
  folder for G3, so as not to touch the running G3 final fits. The curves records:
  - G3 `6605bc00…` (1,800 folds);
  - G1 Table 2 *E. coli* `d9e71b28…`;
  - G1 Table 2 *B. subtilis* `d862dbc4…`;
  - G1 usual `9900962d…` (1,800 folds).

  They are in `outputs/remote_snapshots/epoch_floor_sensitivity_v1/`, hash-matched.
- **Provisional K (inner validation only; no test partition read).** Committed under
  `manifests/provenance/epoch_floor_sensitivity_v1/`.
  - **G3.** K is determined for 34 datasets (3 to 21), and 252 of their final fits change.
    Two datasets need extension: CDBProm *C. pneumoniae* (K at least 19) and
    *H. pylori* (K at least 27).
  - **G1 Table 2 *B. subtilis*.** K is 10, and 9 of its 10 fits change. This record is
    final.
  - **G1 Table 2 *E. coli*.** It needs extension (K at least 17).
  - **G1 `cnnprom_usual`.** K is determined for 20 datasets (2 to 16), and 98 fits change.
    16 datasets need extension, at K at least 16 to 18.
  - **Difference from the side session.** That session capped every curve at epoch 16.
    Here each fold's own horizon is used, so the list of datasets that need extension
    differs from the side session's (2 G3 and 16 G1 usual, against 5 and 17).
- **Measurement release drafted.** `configs/epoch_floor_sensitivity_v1_measurement_release_v1.yaml`
  (`b7eebce9…`), status `draft_pending_owner_authorization`, with every gate false. It pins
  the three provisional records that need reruns and lists their datasets. That is 950
  inner folds, about 9 h: G3 0.6 h, G1 Table 2 0.5 h, G1 usual 7.9 h. It starts only after
  the strategy-A G3 final fits (R-314), which were still running at 23:16 UTC (156 of 360
  done).
- **To run.** The steps are:
  1. The owner approves the contract in design. The release then gets the new contract
     hash.
  2. The owner authorizes the measurement release.
  3. The reruns run.
  4. The final K records are committed.
  5. A floor-fit release follows.

## R-316 · 2026-11-29 · G3 final fits: outcome; local G3 training complete

- **Run.** `run_g3_final.sh` (code `4b4515b`) ran from 22:56:01 to 23:49:05 UTC, 53 min of
  wall clock, and ended with exit 0. The estimate was about 1 h (R-312). Peak memory was
  2.0 GB. The GPU was idle afterwards.
- **Plan.** All 360 final fits are `completed_final_fit_training`, each on the first
  attempt, with 360 distinct checkpoint hashes. Each was trained at its selected epoch on
  all training rows, with the release hash (`3ea8d3bc…`) and its MLflow run.
  `test_partitions_read` stayed false.
- **Return (owner instruction "Log, approve, authorize").** Copied to
  `outputs/remote_snapshots/capsprom_g3_local_final_v1/final_fits/` and hash-matched
  against the host list `logs/FINAL_RETURN_SHA256SUMS`: `plan_state.json` (`2a2c588c…`),
  `mlflow.db` (`7719aff8…`), `final_report.json`, and `run_final.log`. The final models,
  6.4 GB, and the fold checkpoints for sensitivity C stay on the host. The registry entry
  `capsprom-g3-local-final-v1-final` is `completed`.
- **State.** Strategy A of the local G3 study is complete: 36 locks, 1,800 inner folds,
  and 360 final fits. G1 has been complete since R-302. What remains for E3 is the
  epoch-floor sensitivity (R-315) and the test evaluation, which needs its own contract
  step, gate, and release.

## R-317 · 2026-11-29 · Epoch-floor sensitivity approved in design; measurement release authorized

- **Decision (project owner, 2026-11-29, "Log, approve, authorize").**
  - **Contract.** `configs/epoch_floor_sensitivity_v1.yaml` (`39a9a1b7…`) now has status
    `design_approved_execution_blocked` and `owner_contract_approval` true. The pending
    list is updated, and no rule, measurement, or unit field changed. The rule hash stays
    `5949b9b7…`, so the four provisional K records of R-315 remain valid.
  - **Release.** `configs/epoch_floor_sensitivity_v1_measurement_release_v1.yaml`
    (`5741196f…`) now pins the approved contract hash. It has status `authorized` and
    `measurement_enabled` true; `floor_fits_enabled` and `test_evaluation_enabled` stay
    false. Its start condition now records that the G3 final fits ended (R-316).
- **Scope.** 950 inner folds without early stopping, up to 50 epochs, about 9 h, in this
  order:
  1. G3, 2 datasets;
  2. G1 Table 2 *E. coli*, 1 dataset;
  3. G1 `cnnprom_usual`, 16 datasets.
- **Start condition.** The RTX 3060 is idle. The run never shares it with the E15
  screening (R-272). Before the start come the authorizing commit, the LF code archive
  verified in both run folders, the curves-record check against the provisional records,
  and the registry entry.
- **Tests.** `tests/test_epoch_floor_sensitivity_v1.py` now checks the approved contract
  and the authorized release, which opens only `measurement_enabled`. An unapproved
  contract is refused.
- **State.** Nothing was sent or started. No test partition was read.

## R-318 · 2026-11-30 · Epoch-floor measurement staged and started

- **Instruction (project owner, 2026-11-29, "Start the reruns").** The authorizing commit
  is `5f4dabb` (R-316, R-317).
- **Pre-checks.** The RTX 3060 was idle (0%, 1 MiB) and no capsprom process was running.
- **Staging.**
  - **Code.** The LF git archive of `5f4dabb` was extracted into both run folders,
    `/mnt/nupeb/dprom/capsprom_g3_local_study_v1` and `/mnt/nupeb/dprom/g1_local_v1`. In
    each, 945 files were verified by SHA-256 and `CODE_COMMIT` holds the full hash (the
    earlier one is kept in `logs/`).
  - **Data.** No data file was sent. The training files and fold manifests in both folders
    match the materialization record.
  - **Per unit.** The release (`5741196f…`) was accepted for g3, g1_table2_ecoli, and
    g1_usual. Each unit's curves record on the host hashes to the `curves_sha256` of its
    provisional K record, and no earlier sensitivity plan existed.
- **Start.** `run_floor_measure.sh`, in the G1 run folder, started at 01:02:33 UTC
  (pid 187118), disconnect-safe through `setsid nohup`. It runs g3 (100 reruns), then
  g1_table2_ecoli (50), then g1_usual (800). It stops at the first failed unit and writes
  its exit code to `logs/exit_code_floor_measure`. After 120 s, 4 G3 reruns had
  completed with 50 epochs each, all equal to their stored curves on every shared epoch.
- **Registry.** `epoch-floor-sensitivity-v1-measurement` was added to
  `manifests/remote_jobs.json` as `running`.
- **Duration.** About 9 h. The GPU stays reserved for this run.

## R-319 · 2026-11-30 · Epoch-floor measurement: outcome and final K

- **Run.** `run_floor_measure.sh` (code `5f4dabb`) ran from 2026-11-30T01:02:33Z to
  08:04:13Z, 7 h 02 min of wall clock, and ended with exit 0. The estimate was about 9 h
  (R-315). By unit:
  - G3: 100 reruns in 31 min;
  - G1 Table 2 *E. coli*: 50 in 22 min;
  - G1 `cnnprom_usual`: 800 in 6 h 09 min.

  All 950 reruns ran to 50 epochs with no error. Each one equals its stored curve on
  every shared epoch, as the contract's equivalence check requires. The GPU was idle
  afterwards.
- **Return (owner instruction "Log and commit").** The three measurement plans and MLflow
  stores were copied to `outputs/remote_snapshots/epoch_floor_sensitivity_v1/<unit>/`,
  each hash-matched with the host: plans g3 `c12dd6fc…`, g1_table2_ecoli `40fed38d…`, and
  g1_usual `4fc7eb4c…`. The run log came with them. The rerun checkpoints stay on the
  host. The registry entry `epoch-floor-sensitivity-v1-measurement` is `completed`.
- **Final K records (inner validation only; no test partition read).** Computed with
  `run_epoch_floor_sensitivity.py k --measurement` and committed under
  `manifests/provenance/epoch_floor_sensitivity_v1/`. The stored best epoch is kept, and
  the rerun curves are used only for the extended datasets. Every dataset of every unit is
  now `determined`.
  - **G3** (`c90cb569…`). K is 3 to 49, median 10; 269 of 360 final fits change.
    CDBProm *C. pneumoniae* has K 19 and CDBProm *H. pylori* has K 49.
  - **G1 Table 2 *E. coli*** (`21f41af8…`). K is 30; all 10 fits change.
  - **G1 Table 2 *B. subtilis*.** The provisional record (`e896fb9d…`) is final: K is 10,
    and 9 of 10 fits change.
  - **G1 `cnnprom_usual`** (`1cbaa92a…`). K is 2 to 50, median 11; 256 of 360 fits change.
    Of the 16 extended datasets, 12 reach K 47 to 50: CDBProm *Anabaena*, *H. pylori*,
    *P. aeruginosa*, and *Synechocistis*, and iPro-MP 01, 04, 06, 07, 08, 09, 11, 18,
    and 19. The others are *S. typhimurium* 19, iPro-MP 05 17, and iPro-MP 12 18.
- **Reading.** On many `cnnprom_usual` datasets the inner validation MCC stays within 0.01
  of its best value up to epoch 50. The rule then sets the floor at or near the ceiling,
  so the floor fits there train for up to 50 epochs on all rows. This is an observation
  on the validation curves. It changes nothing in strategy A and is not a performance
  claim.
- **Tests.** `tests/test_epoch_floor_sensitivity_v1.py` checks that each final record has
  the rule hash and lists every dataset as determined. It also checks that it keeps the
  provisional K for datasets that were not extended, and that its floor epochs equal
  max(selected, K).
- **Next.** A floor-fit release that pins the four final records, with its cost from these
  floor epochs.

## R-320 · 2026-11-30 · Epoch-floor floor-fit release drafted

- **Request (project owner, 2026-11-30, "Draft the release").** The release is a draft
  only. Nothing was sent or started.
- **Release.** `configs/epoch_floor_sensitivity_v1_floor_release_v1.yaml` (`e13f7b21…`),
  status `draft_pending_owner_authorization`, with every gate false. Once authorized it
  opens only `floor_fits_enabled` of the approved sensitivity contract (`39a9a1b7…`),
  through `scripts/run_epoch_floor_sensitivity.py floor --unit <unit> --release`. It pins
  the measurement release and the four final K records: g3 `c90cb569…`, g1_table2_ecoli
  `21f41af8…`, g1_table2_bacillus `e896fb9d…` (the provisional record, which is final),
  and g1_usual `1cbaa92a…`.
- **Scope.** 544 new floor fits on all training rows, with the weights of the last epoch.
  The other 196 floor fits equal their strategy-A fit and are reused by checkpoint hash.

  | Unit | New floor fits | Reused | Epochs trained |
  | --- | --- | --- | --- |
  | g3 | 269 | 91 | 3,045 |
  | g1_table2_ecoli | 10 | 0 | 300 |
  | g1_table2_bacillus | 9 | 1 | 90 |
  | g1_usual | 256 | 104 | 7,603 |

  The units run one at a time, in this order. Rough cost: about 3 h (G3 0.9 h, G1 Table
  2 0.1 h, G1 usual 1.9 h). It is the per-epoch time of the strategy-A inner folds, times
  1.25 for all rows, times the floor epochs. No test evaluation.
- **Data and code.** No file is sent. The training files, fold manifests, and (for G3)
  search ledgers are rechecked. The code is an LF archive of the authorizing commit,
  verified in both run folders.
- **Start condition.** The GPU is free. The measurement ended in R-319, and the E15
  screening of R-272 does not run at the same time.
- **Tests.** `tests/test_epoch_floor_sensitivity_v1.py` checks that the release pins the
  contract, the measurement release, and every final record. It checks the new and
  reused fit counts against each record, and that the release is refused while in draft.
  A copy with only `floor_fits_enabled` open is accepted for that gate and refused for
  the measurement.

## R-321 · 2026-11-30 · Epoch-floor floor-fit release authorized

- **Authorization (project owner, 2026-11-30, "Authorize it").** The owner authorized the
  release drafted in R-320. `configs/epoch_floor_sensitivity_v1_floor_release_v1.yaml` (`e0600060…`) now
  has status `authorized` and `floor_fits_enabled` true. `measurement_enabled` and
  `test_evaluation_enabled` stay false in it, and no other field changed. Its pins still
  match: contract `39a9a1b7…`, measurement release `5741196f…`, and the four final K
  records.
- **Start condition.** The RTX 3060 is idle. The run never shares it with the E15
  screening (R-272). Before the start come the authorizing commit, the LF code archive
  verified in both run folders, and the registry entry.
- **State.** Nothing was sent or started. No test evaluation.

## R-322 · 2026-11-30 · Epoch-floor floor fits staged and started

- **Instruction (project owner, 2026-11-30, "Commit and start").** The authorizing commit
  is `4c5d34d` (R-320, R-321).
- **Pre-checks.** The RTX 3060 was idle (0%, 1 MiB) and no capsprom process was running.
- **Staging.**
  - **Code.** The LF archive of `4c5d34d` was extracted into both run folders. In each,
    949 files were verified, and `CODE_COMMIT` holds the full hash (the earlier one is
    kept in `logs/`).
  - **Data.** No data file was sent. The data match the materialization record in both
    folders.
  - **Per unit.** The release (`e0600060…`) was accepted for g3, g1_table2_ecoli,
    g1_table2_bacillus, and g1_usual. Each unit's final K record matches its pin, and
    every strategy-A final fit of each unit is complete. No floor job existed yet.
- **Start.** `run_floor_fits.sh`, in the G1 run folder, started at 10:34:21 UTC
  (pid 189706), disconnect-safe through `setsid nohup`. It runs g3, then g1_table2_ecoli,
  g1_table2_bacillus, and g1_usual, and stops at the first failed unit. Its exit code goes
  to `logs/exit_code_floor_fits`. After 90 s the G3 plan held 91 floor jobs reused from
  strategy A, 4 completed floor fits, and 265 pending.
- **Registry.** `epoch-floor-sensitivity-v1-floor-fits` was added to
  `manifests/remote_jobs.json` as `running`.
- **Duration.** About 3 h. The GPU stays reserved for this run.

## R-323 · 2026-11-30 · Epoch-floor floor fits: outcome

- **Run.** `run_floor_fits.sh` (code `4c5d34d`) ran from 2026-11-30T10:34:21Z to
  12:57:10Z, 2 h 23 min of wall clock, and ended with exit 0. The estimate was about 3 h
  (R-320). By unit:
  - G3: 269 floor fits in 54 min;
  - G1 Table 2 *E. coli*: 10 in 4 min;
  - G1 Table 2 *B. subtilis*: 9 in 1.5 min;
  - G1 `cnnprom_usual`: 256 in 1 h 23 min.

  All 544 new fits ended on their first attempt with no error. Each of the 196 floor jobs
  whose floor equals the selected epoch reuses the strategy-A checkpoint by hash. The GPU
  was idle afterwards.
- **Return (owner instruction "Commit and start", R-322).** The four plans and MLflow
  stores were copied to `outputs/remote_snapshots/epoch_floor_sensitivity_v1/floor_fits/`,
  each hash-matched with the host. The G3 floor fits log to `g3/floor/mlflow.db`, which
  came too.

  | Unit | Plan | MLflow store | Floor-fit runs in MLflow |
  |---|---|---|---|
  | g3 | `97eb17c8…` | `9b7e398a…` (measurement) and `floor/` `e9d5b043…` | 269 |
  | g1_table2_ecoli | `5864d6de…` | `16ea5b0b…` | 10 (plus 50 measurement) |
  | g1_table2_bacillus | `bf642ee6…` | `214459d3…` | 9 |
  | g1_usual | `7717c9f2…` | `286d82e4…` | 256 (plus 800 measurement) |

  The run log and the per-unit counts came with them; the checkpoints stay on the host.
  The registry entry `epoch-floor-sensitivity-v1-floor-fits` is `completed`.
- **Checks (local, on the returned plans).** Every plan pins its unit's final K record
  by hash, and reads no test partition. For each of the 740 floor jobs:
  - K equals the record's K for its dataset;
  - the epochs equal max(selected, K);
  - the job reuses strategy A exactly when its floor equals the selected epoch;
  - the job has a checkpoint hash and no error.
- **Training added (epochs summed over the ten seeds and all datasets of the unit).**
  - G3: 3,973 against 3,047 for strategy A (+30%). The median floor fit adds 2 epochs
    (range 1 to 33).
  - G1 Table 2 *E. coli*: 300 against 108. The median adds 19.5 (range 8 to 27).
  - G1 Table 2 *B. subtilis*: 100 against 77. The median adds 2 (range 1 to 4).
  - G1 `cnnprom_usual`: 8,119 against 2,153. The median adds 29 (range 1 to 47), as the
    near-ceiling K values of R-319 lead to expect.

  These are training budgets, not performance results. No floor fit has been evaluated
  on any partition.
- **Status.** Strategy A remains the primary final fit. The floor fits are a sensitivity
  with no confirmatory p-value (R-315, R-317). Their test evaluation stays closed
  (`test_evaluation_enabled: false`) and needs its own release, which goes with the
  owner's still-open decision on when G1 test evaluation opens.

## R-324 · 2026-11-30 · G3 test-evaluation release drafted

- **Request (project owner, 2026-11-30, "Rascunhe").** Draft the test-evaluation release
  of the local G3 stage-3 contract. Nothing was sent or started, and no test file was read.
- **Draft.** `configs/capsprom_g3_local_final_v1_test_release_v1.yaml` (`8406984f…`), status
  `draft_pending_owner_authorization`, every gate false. Once authorized it opens only
  `test_evaluation_enabled` of `capsprom_g3_local_final_v1.yaml` (`4b5a88f9…`).
  - **Pins.** The stage-3 contract, the lock record (`50df756e…`), the final-fit release
    (`3ea8d3bc…`) and its returned plan (`2a2c588c…`, R-316), the contract-v2
    materialization record (`40fc34b8…`), and the v6 execution successor (`85f13174…`).
  - **Scope.** G3 scores only, nothing trained: the 360 strategy-A final models
    (primary) and sensitivity C from the 1,800 kept fold checkpoints, on the 36 test
    panels of the materialization record. It returns row predictions, MCC per dataset and
    seed with the homology-group bootstrap interval of protocol v6, and the descriptive
    reports of training contract v2.
  - **Not in scope.** The E3 contrast against local G1, which needs the G1 test scores
    under their own releases and `confirmatory_ranking_enabled` of the v6 successor; the
    floor fits, which have their own test gate (R-315); any selection from test scores.
  - **Transfer.** The 36 test files go to the run folder only after authorization,
    verified by SHA-256; the CNNProm *E. coli* test panel may go to bioserver03, never an
    acquired RegulonDB file (R-152, R-172).
- **Blockers named in the draft.** Authorization alone starts nothing while these are open:
  - the driver has no test stage yet (`run_g3_local_study.py final --stage test`, with a
    resumable plan state, row predictions, and tests);
  - `test_evaluation_enabled` of the v6 execution successor is false (R-293);
  - the owner decision on the timing of test evaluation, shared with G1.
- **Tests.** `tests/test_g3_local_final_v1.py` checks the pins, the 36 test entries of the
  materialization record, the closed gates, and that an opened copy opens only
  `test_evaluation_enabled`.

## R-325 · 2026-11-30 · E15 stage-1 screening authorized

- **Decision (project owner, 2026-11-30, "Authorize and run").** The release of R-272 is
  authorized: status `authorized`, with `screening_enabled` true and every other gate false.
  It opens only the stage-1 screening of the E15 study contract (`73ae6aa1…`).
- **Start condition checked (14:30 UTC).**
  - The RTX 3060 was idle, with no compute process.
  - No capsprom or recon process was running on the host.
  - The G3 screening v1 plan had 832 jobs completed after the s04 rerun (R-273).
  - The release still requires that no other GPU run starts while this one holds the GPU,
    including the G3 test evaluation drafted in R-324.
- **Run folder.** The run uses the R-270 folder. Files there dated 2026-11-23 23:38 under
  `outputs/eda`, `outputs/remote_jobs_b3`, and `tmp` are tracked files of the commit-`4883384`
  archive, not the output of another run.

## R-326 · 2026-11-30 · E15 stage-1 screening staged and started

- **Review before the start (owner request, "Verifique se houver mais alterações que
  podem influenciar ou que possam acrescentar algo aos jobs desta sessão").** The entries
  R-273 to R-324 and the code changed since `4883384` were read.
  - **Code.** `search.py` gained `rerun_infrastructure_failure` and a replay rule for
    rerun trials. `canonical_neural.py` gained a folder-per-dataset layout and
    multi-dataset inner-fold releases. `recon_global.py` (`ReconFit`, the screening plan)
    is unchanged. G3 stage 3 and the epoch-floor reruns used `ReconFit` on real data.
  - **Out of memory.** The same 64 points include s40 and s49, which failed with
    fragmentation on large datasets in screening v2 (R-250). The same failure hit the local
    G3 search on iPro-MP 17 (R-305). In both cases a rerun with
    `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` completed, and that setting changes
    no arithmetic. This run sets it from the start. iPro-MP 02, 03, 13, 15, and 17 have
    11,000 to 23,400 recon training rows.
  - **Applied here.** Only the allocator setting. Everything else is noted for later steps
    (see below).
- **Staging.**
  - **Code.** An LF git archive of `570e904` (`91066b12…`) was extracted over the run folder
    of R-270. No file was deleted between the two commits, and all 950 files were verified.
  - **Precheck.** The training files and fold manifests of the 30 primary identities match
    the materialization record. `ReconStudy.gate` accepts the release (`23453a66…`) and
    loads 64 configurations.
- **Start.** `run_e15_screening.sh` was started at 14:33:09 UTC under `nohup setsid` (python
  pid 193749), with its exit code to `logs/screening_exit_code`.
  - At 14:34:25 UTC the first fit (s00 on CDBProm *Anabaena*) had completed in about
    70 s, and the plan held 1,920 jobs.
  - The run is registered as `capsprom-global-recon-study-v1-screening` in
    `manifests/remote_jobs.json`.
- **Cost, revised.** Screening v1 took 5 h 51 min for 64 × 28,981 rows, and screening v2
  took 23 h for 64 × 256,559 rows. Scaled by rows, this run (64 × 140,668) takes 13 to
  28 h.
- **Noted for later steps, not applied.**
  - **Screening failures.** `run_recon_screening` keeps a failed job and has no
    infrastructure-rerun path like `search.rerun_infrastructure_failure`. A fit that fails
    again would need a reset recorded as in R-250, or a small tested rerun function.
  - **Analysis.** `scripts/analyze_g3_screening_rule_a.py` scores a configuration by the
    median over datasets. E15 uses the cluster-weighted fold-0 score
    (`recon_global.screening_scores`), so the rule A analysis needs that score.
  - **Stride.** In G3 screening v3, stride 2 and stride 3 were below stride 1 (F-221). If
    rule A on E15 fixes or drops a stride value, the owner decides whether a stride
    readout like screening v3 is needed before the frozen space.
  - **Starting trials.** The local G3 studies start with no enqueued trial (D9, R-280).
    E15 keeps the reference as a conditional trial 0, and E16 keeps its four starting
    trials. Both rules are in their contracts, so the successors keep them unless the owner
    decides otherwise.
  - **Epoch floor.** The floor sensitivity of R-315 to R-323 covers G3 and G1 final fits.
    The E15 and E16 stage-3 contracts do not exist yet, so whether they carry it is an
    open owner decision.
  - **GPU.** The G3 test-evaluation release drafted in R-324 must not run while this
    screening holds the GPU.
- **State.** No gate other than `screening_enabled` of E15 is open. No test partition was
  read.

## R-327 · 2026-11-30 · Epoch-floor sensitivity carried into the E15 and E16 stage-3 contracts

- **Decision (project owner, 2026-11-30, side session of this conversation).** The
  question came from the open items listed after R-326: whether the E15 and E16 stage-3
  contracts carry the epoch-floor sensitivity of R-315 to R-323. The owner answered (PT-BR):
  "Pode registrar esta decisão de usar a mesma regra da E3 agora."
- **Rule carried over unchanged.**
  - **Primary fit.** Strategy A stays the primary final fit.
  - **Sensitivity fit.** The sensitivity trains each final fit for max(selected epoch, K),
    with no confirmatory p-value.
  - **K.** K is set per dataset within each study. It is the largest value whose median,
    over the dataset's 50 inner folds (10 seeds × 5 folds), of
    MCC(best epoch) − MCC(epoch max(best, K)) stays at most 0.01, for that K and every
    smaller one.
  - **Extension.** Where the stored curves end before the rule is settled, the inner folds
    are rerun without early stopping up to the 50-epoch ceiling. Each rerun must reproduce
    the stored curve on every shared epoch.
  - **Reuse.** A floor fit whose floor equals the selected epoch reuses the strategy-A fit
    by its hash.
- **Scope.**
  - **Both sides of each contrast.** In E15 the sensitivity applies to the global CapsProm
    lock and to every comparator in the E15 family: the E16 lock, `cnnprom_usual`, and the
    matched CNN (G2a). In E16 it applies to the CNN lock.
  - **Records.** K comes from each study's own `recon` inner-fold curves. Records are kept
    per study and dataset, as in `configs/epoch_floor_sensitivity_v1.yaml`.
  - **Test.** The test evaluation of the floor fits has its own gate, as in E3.
- **Effect now.** Nothing changes in an existing contract, and nothing runs.
  - **Who carries it.** The rule goes into the stage-3 contracts of E15 and E16 when they
    are drafted. They extend `configs/epoch_floor_sensitivity_v1.yaml` or its successor
    with `recon` units.
  - **Cost.** Each stage-3 cost estimate must include the measurement and the floor fits.
    In E3 they took about 7 h and 2.4 h. A CNN comparator may need K near the ceiling,
    as `cnnprom_usual` did in R-319.
- **Spec.** The M-18 row of `specs/modeling_methodology.md` now names this decision.

## R-328 · 2026-11-30 · G3 test stage written (code only)

- **Request (project owner, 2026-11-30).** "Sim, escreva a etapa de teste". The owner first
  asked whether this opens the test set for final evaluation. The answer was no: the code
  is written and tested on synthetic data only. Opening needs three things: the R-324
  release authorized, `test_evaluation_enabled` of the v6 execution successor, and the
  owner's decision on timing.
- **Module `src/capsprom/g3_test.py`.**
  - **Loading.** `load_test_stage` always needs the release. The stage-3 contract alone
    never opens it. The release must open only `test_evaluation_enabled` of the
    stage-3 contract.
  - **Release pins.** The lock record and materialization record pins must equal the
    contract's. The execution successor must match its pin and have
    `test_evaluation_enabled` true. Protocol v6 must match the hash the successor pins,
    and its uncertainty block supplies the confidence level, resamples, seed, and
    homology-group unit. The final-fit plan state must hash to `final_fit_plan_sha256`.
  - **Plan.** One job per dataset, seed, and strategy: A, the final model, and C, the mean
    positive score of the five fold checkpoints (R-189). That makes 720 jobs, with the plan
    state rewritten atomically after each job.
  - **Checks before reading.** Every checkpoint is checked against its hash in the
    final-fit plan. Every test panel is checked against the materialization record before
    it is read.
  - **Scoring.** The decision is relative score > 0.5, which is the capsule argmax with
    exact ties to class 0. Row predictions are written per job. `test_partitions_read`
    becomes true only in this plan state. The run stops at the first failure.
  - **Report.** When every job is done, `test_report.json` gives the MCC of each model and
    the seed median per strategy. Each value has its homology-group bootstrap interval,
    and all models of a dataset share the same resamples.
  - **Predictor.** `checkpoint_predictor` loads a checkpoint once and scores in batches.
- **Statistics.** `statistical_comparison.group_bootstrap_mcc_intervals`, a vectorized
  single-model form of `paired_stratified_bootstrap_mcc`, with the same draw order and
  redraw rule, so the same seed gives the same resamples. A test checks it against that
  function and against scikit-learn.
- **Script.** `scripts/run_g3_local_study.py final --stage test --release …`.
- **Tests (`tests/test_g3_test.py`, synthetic panels and checkpoints only).**
  - A run resumes after a bounded call and writes its predictions and report.
  - A changed checkpoint or panel stops the run before any score.
  - Exact ties go to class 0.
  - The batched predictor equals `predict_capsprom_checkpoint` on a CapsProm model with
    random weights.
  - The real stage is refused without a release, with the draft release, and with an
    opened copy while the protocol gate is closed.
- **Disclosure.** To learn the panel columns, the header and the first data row of one
  local test file (`cdbprom-anabaena-sp.orig-common-v1`, contract v2) were printed once
  with `head -2`. No model scored it, nothing was computed from it, and no choice depends
  on it. The column order was then checked on the training file, which has the same
  header.
- **Not done, for the authorization step.**
  - The R-324 draft lists outputs this stage does not write yet: an MLflow store, and the
    descriptive reports of training contract v2 (GC-only and CDS-only references,
    coding strata, rule (ii), the sensitivity-scope reading).
  - The draft's first blocker, the missing test stage, is now met, but the draft is not
    edited here. Its blockers and outputs are to be updated when it is authorized.
  - The protocol gate and the owner decision on timing remain open.

## R-329 · 2026-11-30 · M-3 decided: "multi-branch" in text

- **Decision (project owner, 2026-11-30, "Aplique").** Point M-3 of
  `specs/modeling_methodology.md` is adopted as proposed.
  - Prose in specs and docs says "multi-branch" (multi-input) for a model with several
    named representations, each with its own branch before a named fusion point.
  - `multi_head` stays only as the existing configuration key (`input_mode: multi_head`,
    `combination_mode: multi_head`). No key, code path, or frozen contract changes.
  - "Multi-head" is kept only for attention with several heads.
- **Applied.** The bare "multi-head" or "Multi-head" in prose was replaced in specs and
  docs. It is left unchanged in "multi-head attention", in the vocabulary paragraph that
  explains the literature meaning, and in the research log and findings register, which
  keep their history. The M-3 row and the vocabulary paragraph now record the decision.

## R-330 · 2026-11-30 · First G3 test release: rule (ii) and MLflow added; scope split

- **Request (project owner, 2026-11-30).** The owner first asked for the release outputs
  to be checked against their sources (R-182, R-211, R-223, and the
  `descriptive_reports_on_every_test_panel` block of training contract v2), then said
  "Prossiga com a primeira".
  - The first test release covers the scores, the row predictions, the intervals, the
    rule (ii) sensitivity, and MLflow.
  - The GC-only and CDS-only references, the coding strata, and the per-source reading go
    to a second release.
  - Code and draft only. No gate changed, and no real test file was read.
- **Test stage (`src/capsprom/g3_test.py`).**
  - **Rule (ii) sensitivity (R-182, F-209).** The release now names three inputs:
    - the committed residual-audit state (`15023ada…`);
    - its `test_removal.csv`, which is checked against the state's report digest;
    - the removal list staged on the host, which must hash to the state's
      `removed["orig-common-v1"]` digest (`4ad483a1…`) and hold its 293 records.
  - **Rule (ii) in the report.** Each dataset gets the same models without the removed
    test rows, with homology-group intervals.
  - **Rule (ii) checks.** The removed positives and negatives of each dataset must equal
    `test_removal.csv`, and the total matched must equal the list size. Otherwise the
    report stops.
  - **MLflow.** Each scored job gets one MLflow run, with the test MCC, the panel and
    prediction hashes, and the contract and release tags. It goes in the stage-3 tracking
    store (experiment `capsprom-g3-local-final-v1-test`) and is reused on resume.
- **Release draft (`configs/capsprom_g3_local_final_v1_test_release_v1.yaml`, still
  `draft_pending_owner_authorization`).**
  - It adds the rule (ii) keys and moves the other descriptive reports to
    `second_release`.
  - Its first blocker, the test stage, is marked met.
  - Two blockers remain: `test_evaluation_enabled` of the v6 execution successor, and the
    owner's decision on timing.
- **Tests (`tests/test_g3_test.py`, synthetic).**
  - The rule (ii) counts and intervals, with an unchanged dataset.
  - A count mismatch against the audit stops the report.
  - Eight MLflow runs with their test MCC.
- **Second release, not written.** It reads the returned row predictions and needs no GPU.
  It still needs:
  - per-window GC and CDS covariates from the v16 and v17 annotations, and whether the
    `orig-common-v1` records carry usable coordinates is still to be checked;
  - the two training-only logistic references;
  - the R-223 strata.

## R-331 · 2026-11-30 · Second G3 test release drafted with its descriptive stage

- **Request (project owner, 2026-11-30, "Pode escrever").** Write the code of the second test
  release split off in R-330.
- **Coordinates checked first.** Descriptive, reading only identity, partition, and
  coordinates; no model output exists.
  - Every record of the 36 builds has at least one locus in `loci.csv` (`none` is 0 in each
    build manifest).
  - The loci are zero-based and end-exclusive, 81 nt. Checked on 200 training records of
    *Anabaena*: each locus slice of the assembly FASTA equals the record sequence.
  - Every build contig falls in exactly one RefSeq GFF3 of acquisitions v10, v12, v15, and
    v16: 31 distinct files. The `orig` *E. coli* builds use NC_000913.3, so the v17 GenBank
    record of NC_000913.2 is not needed. The five v10 files of other assemblies, replaced by
    v16 in R-211, hold none of the build contigs.
- **Code.**
  - `src/capsprom/g3_test_descriptive.py` and `final --stage test-descriptive` in
    `scripts/run_g3_local_study.py`. The stage scores nothing. On the workstation it reads
    the row predictions returned by the first release, each checked against the pinned test
    plan state, plus the hash-checked records, loci, and annotations.
  - **Covariates.** The R-211 rule (41 of 81 bases in a CDS on either strand) is applied per
    locus. R-223 D4 assigns the coding, non-coding, and mixed strata. The CDS-only feature
    is the mean CDS base fraction over loci; GC-only uses the sequence.
  - **References.** One-feature logistic regressions with intercept and no penalty, fitted
    on the training partitions only, with the 0.5 decision of the models. MCC with the
    homology-group interval, AUROC, and the paired difference of each strategy's seed median
    from each reference.
  - **Strata and split.** The same metrics on each stratum. Intragenic and intergenic
    positives against all negatives get AUROC and recall only. A cell with fewer than 30 per
    class gets counts only.
  - **Per source.** CDBProm and CNNProm against iPro-MP within each scope, as medians over
    datasets.
  - `group_bootstrap_mcc_intervals` gains `differences`, paired on the same resamples. The
    protocol-gate check of `g3_test` moved to `open_protocol`, shared by both releases.
- **Release.** `configs/capsprom_g3_local_final_v1_test_descriptive_release_v1.yaml`, a draft
  with every gate false. It pins the 31 annotations by SHA-256. `test_plan_state_sha256` is
  null until the first release has run.
  - **Blockers.** The first release's results, the protocol gate (R-293), and the timing
    decision (R-323).
  - **Link.** The first release now names this file in its `second_release` field.
- **Tests.** `tests/test_g3_test_descriptive.py` (6 tests). All use synthetic builds and
  predictions, except one that checks the real contigs against the pinned annotations.
  `make check`: 762 passed, 1 skipped.
- **State.** No dataset, partition, contract with a state, gate, or run changed. No test
  outcome was read.

## R-332 · 2026-11-30 · Efficient-CapsNet arms and the draft of pilot Q

- **Request (project owner, 2026-11-30).** Model Efficient-CapsNet (Mazzia et al. 2021:
  depthwise-separable primary capsules and non-iterative self-attention routing) for binary
  promoter prediction; design first, no training.
- **Decision (project owner, 2026-11-30, "Aprovo como proposto").** The design proposed in chat:
  - **Entry.** A pilot first (pilot Q), not an ablation at the lock and not a candidate study.
    Efficient-CapsNet changes three components (primary capsules, routing, squash), so it is not
    one named ablation, and a candidate is reached only through a pilot (M-17 Part 3 rule).
  - **Anchor.** Each dataset's G3 lock (`capsprom_g3_local_study_v1_locks/locks.json`), not the
    reference configuration. Nothing is re-tuned: stem, learning rate, batch size, and the G3
    training rules come from the lock.
  - **Arms.** Q0 the lock; Q1 self-attention routing; Q2 depthwise-separable primary capsules;
    Q3 both; Q4 the reference-code form (whole-map depthwise kernel, `F / 8` capsules of
    dimension 8, exponential squash, Keras `he_normal` routing weights); Q3m Q3 widened to within
    5% of the lock's parameters.
  - **Matching.** Unmatched primary reading with counts reported (M-17); Q3m is the capacity
    control at the D3 tolerance of 5%; Q4 is not matched.
  - **Pilot.** The three pilot-P datasets, seeds 42 to 44, five inner folds, the promotion rule
    of P with δ = 0.01; 270 fits. A promoted arm goes to an ablation at the lock on all 36
    datasets; a candidate study needs a separate owner decision.
- **Reference code checked.** EscVM/Efficient-CapsNet `utils/layers.py`: the primary capsules
  are one grouped convolution (`groups=F`, linear, kernel equal to the map) with no pointwise
  step, although the article calls them depthwise separable; `FCCaps` computes
  `u[j,i] . sum_k u[j,k] / sqrt(D)`, a softmax over the classes, then adds a zero-initialized
  bias `b[j,i]`; the squash is `(1 - 1/(exp(n) + 1e-20)) s / (n + 1e-20)`.
- **Code.**
  - `src/capsprom/models/capsprom_efficient.py`: `capsprom_effcaps_routing`,
    `capsprom_effcaps_primary`, `capsprom_effcaps`, `capsprom_effcaps_faithful`, the parameter
    formulas `lock_parameter_count` and `efficient_parameter_count`, and
    `matched_primary_channels` for Q3m. `CapsProm` and its contracts are unchanged (M-10).
  - `src/capsprom/neural_training.py`: the four names are registered adapters with the capsule
    loss, decision, and validation extras; `NeuralTrainingConfig` rejects an enabled decoder
    and, for Q4, stem filters not divisible by 8.
- **Sizes.** The lock formula reproduces the `parameters` of all 36 locks. Median over the 36:
  lock 735,596; Q1 737,304; Q2 344,876; Q3 346,584 (0.48 of the lock); Q4 45,840 (0.07); Q3m
  needs 21 to 61 primary channels (median 32.5).
- **Contract.** `configs/modeling_pilot_q_v1.yaml`, a draft with `training_enabled` and
  `test_evaluation_enabled` false. It pins the G3 study contract, the lock record, training
  contract v2, and pilot P, and lists the arm sizes of the three datasets. Pending: a pilot Q
  driver with resumable state and an owner-authorized bounded release on bioserver03 after the
  E15 stage-1 screening ends.
- **Spec.** `specs/modeling_methodology.md`: roster row, Part 2 "Efficient-CapsNet arms", and
  Part 4 "Modeling pilot Q".
- **Tests.** `tests/test_capsprom_efficient.py` (shapes and gradients at stride 1 and 2,
  parameter formulas, the routing against a loop over the reference formula, the squash, the
  faithful grouping, matching on the 36 locks, training through the engine, exact resume) and
  `tests/test_modeling_pilot_q_v1.py` (pins, gates, design, arm sizes).
- **State.** No dataset, partition, contract with a state, gate, or run changed. No training
  ran and no test partition was read.

## R-333 · 2026-11-30 · Pilot Q driver

- **Request (project owner, 2026-11-30, "Sim, escreva o driver").** Write the driver of pilot Q
  (R-332); no training.
- **Fold job.** Each fold job is a G3 trial fit: `ReconFit` over the training contract v2
  materialized training file and fold manifest, the same path that produced the locks
  (`g3_local.LocalStudy.fit`). The lock's configuration gives the stem, learning rate, batch
  size, and the G3 rules (50 epochs, patience 15); the unit's seed replaces seed 42. A new
  optional field `ReconFit.adjust` changes the engine config after it is built: the arm's model
  name and, for Q3m, `matched_primary_channels`. With `adjust` unset, `ReconFit` is unchanged,
  so E15, E16, and the G3 study keep their behaviour.
- **Code.**
  - `src/capsprom/modeling_pilot_q.py`: `load_pilot` checks the four pins, that the lock record
    belongs to the pinned G3 study contract, each listed lock trial, and every arm size the
    contract lists; `materialized_inputs` checks the three datasets' files against the G3
    materialization record; `prepare_plan` pins the contract, locks, and files and refuses to
    rebuild; `run_unit` and `run_queue` open only through `training_enabled` or a release that
    opens that gate alone for the contract hash, and rewrite `plan_state.json` atomically after
    each fold job. Arm and seed enter the job config, so every job has its own folder and
    MLflow run. The promotion rule is `modeling_pilot.decide`, unchanged.
  - `scripts/run_modeling_pilot_q.py`: `prepare`, `run` (`--release`, `--limit`, `--device`),
    `decide`.
  - **Q0.** Rerun at seeds 42 to 44, not read from the G3 ledger, so every arm shares one code
    path and one host (as A0 in pilot P).
- **Contract.** `configs/modeling_pilot_q_v1.yaml` names the runner, the fold job, the output
  root, and the tracking URI; still a draft with every gate closed, so its hash changed with no
  state file.
- **Tests.** `tests/test_modeling_pilot_q.py` (15): each arm on each pilot lock builds the model
  whose size the contract lists with the lock's learning rate and batch size; unique job keys;
  the release check; plan, interruption, and resume with a fake fit (only the interrupted job
  reruns); the promotion rule; a refused foreign plan; and real `ReconFit` fits of Q0, Q3m, and
  Q4 through `adjust` on a synthetic materialized build.
- **State.** No dataset, partition, contract with a state, gate, or run changed. No training
  ran and no test partition was read.

## R-334 · 2026-11-30 · Pilot Q keeps the promotion rule of pilot P

- **Decision (project owner, 2026-11-30, "Mantenha a regra do piloto P").** Pilot Q promotes an
  arm only by the rule of pilot P: a median paired difference against Q0 of at least +0.01 MCC
  in two of the three datasets and not below −0.01 in the third. A parsimony reading (promotion
  of a smaller arm that is only not worse than Q0 by more than δ) was raised in chat and is not
  adopted. `configs/modeling_pilot_q_v1.yaml` already states this rule and does not change.
- **State.** No file other than this log changed; no run, gate, dataset, or partition changed.

## R-335 · 2026-11-30 · GPU cost of the G3 TPE search against its random start-up

- **Request (project owner, 2026-11-30, "Desejo analisar os tempos sem e com o TPE"; "Pode
  realizar a análise").** Descriptive and post hoc; it chooses nothing and changes no
  contract, gate, lock, dataset, or partition. Script `scripts/analyze_g3_tpe_cost.py`, test
  `tests/test_analyze_g3_tpe_cost.py`.
- **Inputs (returned snapshots, training rows only, no test row read).** The 36 ledgers and
  the MLflow store (`74aba84f…`) of `outputs/remote_snapshots/capsprom_g3_local_study_v1/`,
  the stage-3 `plan_state.json` (`2a2c588c…`) and MLflow store (`7719aff8…`) of
  `capsprom_g3_local_final_v1/final_fits/`, and the locks of
  `manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json` (`50df756e…`).
- **Method.** Fit time is MLflow `end_time − start_time`, joined by the `capsprom.fit_key`
  tag. Three iPro-MP 17 runs over 1 h (wall time of the R-305 reruns, not fit time) are
  imputed with that study's mean fit time. The counterfactual "start-up only" scenario applies
  rule B (M-17, δ 0.01) to trials 0–9 of each ledger, which are the S = 10 random, unpruned
  TPE start-up trials; its time is their fits. Pruning saving is the missing fits times the
  study's mean fit time. Stage 3 is inner folds plus strategy-A final fits; the epoch-floor
  sensitivity is left out.
- **Result.** Finding F-222.
- **Caveats.** Every score is inner-validation MCC. The maximum over 50 trials is more
  optimistic than over 10 on the same folds, so the gain of TPE in inner MCC is an upper
  bound; its benefit on held-out data is unknown until the test stage. Because the sampler
  seed and space are shared, the ten start-up configurations are the same in all 36 studies,
  so the start-up scenario is in effect one small fixed grid, not 36 independent random
  searches. Times are approximate (MLflow sums 60.4 h of search against about 59 h of wall
  clock; repeated configurations share a fit key).
- **State.** No run, gate, contract, dataset, or partition changed; the JSON output stays out
  of the repository (`--output`).

## R-336 · 2026-11-30 · Intermittent GPU host homegpu01

- **Request (project owner, 2026-11-30, "Desejo acrescentar um novo host para executar tarefas
  remotamente"; "Pode instalar").** Add the owner's home desktop with a GPU as a remote host.
  It is not available around the clock.
- **Access.** `ssh homegpu01` (`10.0.0.60`, user `lauro`) with the project-specific key
  `~/.ssh/capsprom_gpuhost`, generated on the local machine and installed by the owner;
  credentials stay out of the repository.
- **Host.** WSL2 Ubuntu 26.04.1 on Windows (WSL 3.0.5), i7-6700K 4 cores / 8 threads, 16 GB
  RAM with 7.6 GB visible to WSL, GTX 1080 8 GB (compute capability 6.1, driver 582.66,
  CUDA 13.0), 955 GB free on the WSL disk, no `sudo` without a password.
- **Environment.** Miniforge in `~/miniforge3`; `~/.conda/envs/capsprom-py313` with Python
  3.13.18 and `requirements/lock-py313.txt`, except `torch==2.13.0+cu126` for the CPU build
  and `nvidia-nccl-cu12==2.29.3` for 2.30.7 (pinned by that torch build); `pip check` clean.
  The cu128 and cu13 builds have no Pascal kernels; cu126 lists `sm_60`, which runs the
  card. Two direct installs ended with a restart of the WSL instance while pip held the
  multi-GB wheels in memory; the wheels were then downloaded first and installed with
  `--no-index`.
- **Validation (synthetic data, code snapshot `dc4ee8b`).** `tests/test_neural_training.py`
  9 passed; `scripts/validate_gpu_resume_equivalence.py --device cuda` passed;
  `scripts/benchmark_neural_training.py --rows 8000 --epochs 3 --device cuda --in-process`:
  CapsProm 1.98 s per epoch (peak 0.89 GB reserved), CNNProm 0.54 s (1.32 GB), five-fold
  tranche 25.3 s. That is about 3 and 2 times slower than the RTX 3060 of `bioserver03`
  (measures of `docs/experiment_infrastructure_audit.md`).
- **Policy.** `configs/capsprom_remote_usage_policy_v4.yaml` supersedes v3 and adds
  `homegpu01` as an intermittent GPU worker; an unreachable host is an interruption rather
  than a failure. Its worker role is defined in R-337. Operations are in
  `docs/remote_job_operations.md`.
- **State.** No dataset, partition, contract with a state, gate, or run changed; no project
  data was copied to the host.

## R-337 · 2026-11-30 · Distributed execution: bioserver03 coordinates, workers pull units

- **Request (project owner, 2026-11-30, "A ideia é que homegpu01 ajude os jobs de
  bioserver03. Os jobs devem estar definidos em bioserver03 e homegpu01 busca lotes para
  acelerar a finalização destes. Este mecanismo deve ser expansível").**
- **Decisions (project owner, 2026-11-30).**
  - Cross-host comparability: "Bloco pareado". Every arm of one (dataset, seed) runs on one
    host, so paired differences stay within a host.
  - Batch: "Unidade, 5 folds". A lease covers one unit (dataset, arm, seed) with all its
    folds; folds return one by one.
  - MLflow: "Store local por lote". Each lease has its own store, which is returned to the
    coordinator and referenced by its jobs.
  - Software: "Alinhar em cu126". After the impacts and risks were laid out in chat, new
    shared campaigns use `torch 2.13.0+cu126` on every host. The existing `bioserver03`
    environment (`2.11.0+cu128`) stays for the campaigns that already use it. The cu126
    build excludes GPUs newer than its toolkit (for example Blackwell); such a host joins
    only campaigns that pin another environment.
- **Protocol.** `specs/distributed_execution.md` (draft): `bioserver03` keeps each campaign
  and is the only writer of `plan_state.json`. Workers, including `bioserver03`, claim units
  through leases under a coordinator lock, with heartbeats and expiry. Each campaign pins one
  `environment_id` and a host pool. A block is assigned to the host of its first lease. A
  fold counts only after its verified return. The pilot P, pilot Q, learning-rate sweep, and
  final-fit pilot runners already share `run_unit` over a per-fold plan state, which
  justifies one adapter.
- **Network.** `homegpu01` reaches the SSH port of `bioserver03`, so workers can pull
  directly.
- **Configuration.** `configs/compute_pool_v1.yaml` lists the environment and the hosts;
  `configs/capsprom_remote_usage_policy_v4.yaml` adds the coordinator and worker roles.
- **Open.** Install and validate the cu126 environment on `bioserver03`; give `homegpu01` a
  key to `bioserver03`, restricted to the coordinator commands; implement the coordinator
  and worker with fixture tests.
- **State.** No campaign, contract with a state, gate, dataset, or run changed.

## R-338 · 2026-11-30 · RC-equivariant CapsProm and the draft of pilot R

- **Request (project owner, 2026-11-30, "Siga com as propostas"; "Draft the pilot").** After a
  chat discussion of capsule variants, the owner asked to pursue reverse-complement (RC)
  equivariance. Nothing was trained and no gate opened.
- **Negatives.** Every CNNProm *E. coli* and *B. subtilis* negative is an opposite-strand CDS
  window (F-129), so the RC of such a negative is a sense-strand CDS window. The design
  therefore keeps the class head oriented by default, as the DNA-specific extension boundary of
  `specs/capsprom_reproduction.md` requires for TSS-oriented windows.
- **Model.** `src/capsprom/models/capsprom_rc.py` (`CapsPromRC`, not registered in the runner):
  RC parameter sharing in the stem and the primary capsules, so an RC of the input permutes the
  primary capsules; an `oriented` head (ordinary dynamic routing) or an `invariant` head
  (routing weights tied across the permutation). The config refuses an RC-asymmetric position
  grid, odd widths, and the decoder. `tests/test_capsprom_rc.py` checks the permutation of the
  primary capsules (strides 1 and 2), exact invariance of the `invariant` head, the orientation
  dependence of the `oriented` head, and the parameter halving.
- **Locks.** All 36 G3 locks meet the grid condition; 15 have an odd `primary_channels`, which the
  draft rounds up to the next even number.
- **Draft.** `configs/modeling_pilot_r_v1.yaml` (status `draft_design_pending_owner_approval`,
  every gate false): arms R0 (lock), R1 (lock with RC augmentation of training rows), R2 (RC
  oriented, median 0.71 of the lock's parameters), R3 (R2 with doubled stem filters, about the
  lock's size), R4 (RC invariant, a strand-signal diagnostic, never promoted); the three pilot-P
  datasets, seeds 42 to 44, five inner folds, 225 fits; the promotion rule of pilots P and Q.
  `tests/test_modeling_pilot_r_v1.py` checks the pins, the arm sizes, and the closed gates.
- **Open for the owner.** Approval of the design, and whether a smaller arm that is not worse
  than R0 by more than δ should be promoted (pilot Q kept the P rule, R-334).
- **State.** No run, contract in force, dataset, or partition changed.

## R-339 · 2026-11-30 · Draft contract of ablation E8 (uniform routing at the G3 lock)

- **Request (project owner, 2026-11-30, "Desenvolva esta ideia"; "Prossiga"; "Yes, write the
  draft").** After a chat discussion of capsule variants, the owner asked to develop the
  no-routing ablation. It is E8 of `specs/modeling_methodology.md` and the uniform-routing
  ablation kept by R-151, never run at a lock. Nothing was trained and no gate opened.
- **Code reading.** `routing_mode: uniform` already exists in `DynamicRoutingCapsules`: one
  pass with zero logits, so each coupling coefficient is 1/2 (softmax over the two class
  capsules) and the parameter count equals the lock's. The 36 locks use 2 (7), 3 (16), or
  4 (13) routing iterations, with the gradient on the final iteration only in 30. Pilot Q's
  `ReconFit.adjust` hook can swap the routing mode without new model code.
- **Draft.** `configs/capsprom_g3_routing_ablation_v1.yaml`:
  - arm U (uniform) against arm D (the lock, dynamic) on all 36 datasets, the 10 stage-3
    seeds, five inner folds, U's own epoch selection, and strategy-A final fits (2,160 fits,
    E8's 60 per dataset);
  - D reuses stage 3 after a three-fit equivalence check;
  - the inner reading, fixed before execution, is descriptive (median over the 30 primary
    datasets of D − U against ±0.01). The test reading follows protocol v6 and the R-183
    robustness criterion under its own release, with no p-value and outside Holm;
  - it records that the locks were tuned with dynamic routing, which favors D;
  - estimated cost: at most about 13 to 14 GPU h.
- **Open.** Owner design approval, a driver with tests, and a release. The order against
  pilot Q and the E15 screening is the owner's.
- **State.** No run, gate, lock, dataset, or partition changed; the draft has no state file.
- **Design approval (project owner, 2026-11-30, "Approve the design").** The design of
  `configs/capsprom_g3_routing_ablation_v1.yaml` is approved as drafted; the contract now records
  `owner_design_approval: true`. Training and test gates stay closed until a driver with tests
  and an authorized release exist.
- **Driver (owner, 2026-11-30, "Yes, write the driver").**
  - `src/capsprom/g3_routing_ablation.py` and `scripts/run_g3_routing_ablation.py`, with the
    commands `check`, `epochs`, `final`, and `report`.
  - Arm U reuses the stage-3 plan, `ReconFit`, and the epoch rule of `capsprom.g3_final`, with
    its own plan state and output root. `uniform_routing` is the `adjust` hook, and changes only
    `capsule.routing_mode`.
  - `recon_inner_fit` and `recon_final_fit` gained an optional `adjust` argument; when it is
    omitted, nothing changes.
  - `check` reruns arm D on fold 0, seed 13 of the three pilot datasets, compares it with the
    pinned stage-3 plan state, and records the result; arm U refuses to start without it.
  - `report` gives the descriptive inner reading of the contract, with a label only once all 30
    primary datasets have all ten seeds.
  - Tests: `tests/test_g3_routing_ablation.py`. They cover the uniform layer (half the vote sum,
    the same parameters), the hook, the resumable check gating arm U, the reading on synthetic
    plans, and the closed gate of the real contract. `make check`: 833 passed, 1 skipped.
  - Nothing ran, and no gate or contract changed. A training release is still pending.

## R-340 · 2026-11-30 · Owner approval of the pilot R design

- **Decisions (project owner, 2026-11-30, in chat).** (1) The design of
  `configs/modeling_pilot_r_v1.yaml` is approved as drafted in R-338: arms R0 to R4, the three
  pilot-P datasets, seeds 42 to 44, five inner folds, 225 fits. (2) The promotion rule of pilot P
  is kept, as for pilot Q (R-334): a smaller arm that is only not worse than R0 by more than δ is
  reported, not promoted. (3) Odd `primary_channels` of a lock are rounded up to the next even
  number.
- **Contract.** Status `draft_design_approved_execution_blocked`, `owner_design_approval` true,
  the pilot Q precedent pinned (`3ae45700…`); `training_enabled` and `test_evaluation_enabled`
  stay false. Still pending: the runner, a section in `specs/modeling_methodology.md`, and a
  bounded release after pilot Q and the E15 screening.
- **State.** Nothing trained; no dataset or partition changed.

## R-341 · 2026-11-30 · Pilot R runner

- **Request (project owner, 2026-11-30, "Write the runner").** Nothing was trained; the training
  and test gates of `configs/modeling_pilot_r_v1.yaml` stay false.
- **Models.** `src/capsprom/neural_training.py` registers `capsprom_rc` (oriented head),
  `capsprom_rc_invariant`, and `capsprom_basic_rcaug` (the locked CapsProm wrapped by
  `RCAugmented`, which reads each training row in RC orientation with probability 0.5 from the
  CPU torch generator; the engine seeds it with the unit seed and saves it in every checkpoint;
  evaluation reads rows as given).
- **Runner.** `src/capsprom/modeling_pilot_r.py` and `scripts/run_modeling_pilot_r.py`
  (`prepare`, `run`, `decide`, `diagnose`) reuse the pilot Q plan, queue, and fit
  (`modeling_pilot_q.run_unit`, `make_fit`) and the promotion rule (`modeling_pilot.decide`);
  the arm's `adjust` sets the model, rounds odd `primary_channels` up, and doubles
  `convolution_filters` for R3. `load_pilot` checks the pins, the arms, the locks, and the listed
  sizes. `diagnose` rescores the validation rows of each completed R0 and R2 unit from the best
  checkpoints, as given and as their RC.
- **Contract edits before any state file** (`configs/modeling_pilot_r_v1.yaml`): R1 and R4 now
  name their registered models (`capsprom_basic_rcaug`, `capsprom_rc_invariant`); the runner
  and the augmentation wording describe the code; `parameter_matching.tolerance: 0.05` is added
  because the shared pilot Q fit reads it (pilot R matches nothing by it). Design, arms, sizes,
  and promotion rule are unchanged.
- **Tests.** `tests/test_modeling_pilot_r.py`: each arm is the lock with only its change and has
  the listed size; RC augmentation flips training rows only; the plan runs all 225 jobs with a
  fake fit and decides; real two-epoch fits of R1, R2, and R4 on the synthetic recon dataset;
  the diagnostic on real checkpoints. `make check`: 845 passed.
- **Pending.** A section in `specs/modeling_methodology.md`; a bounded release on bioserver03
  after pilot Q and the E15 screening.

## R-342 · 2026-11-30 · Pilot R in the modeling methodology

- **Request (project owner, 2026-11-30, "Write the spec").** `specs/modeling_methodology.md`
  gains Part 2 "Reverse-complement equivariant arms (pilot R, R-338)" (weight sharing, heads,
  grid and width conditions, augmentation control, sizes, and the strand signal of the CNNProm
  negatives) and Part 4 "Modeling pilot R (design approved, execution blocked)" (question, arms,
  replication, promotion, diagnostic, and the step after the pilot). The pending item for the
  spec leaves `configs/modeling_pilot_r_v1.yaml`, whose design is unchanged. Nothing trained.

## R-343 · 2026-11-30 · Decision M-1: CNNProm orig-pub replay on the two prokaryotic Table 2 datasets

- **Request (project owner, 2026-11-30).** "Replicar o CNNProm nas condições do artigo original
  (orig-pub). Fazer essa réplica só para os dois datasets procariotos da Tabela 2, marcada como
  não comparável com os resultados do protocolo comum." The owner asked to record the decision
  and draft the contract.
- **Decision M-1.** A CNNProm `orig-pub` replay on `cnnprom-ecoli-sigma70` and
  `cnnprom-bacillus-subtilis`, each with its Table 2 architecture. Its only purpose is to check
  that the reimplemented CNNProm reaches the published numbers. It is labeled not comparable
  with the common-protocol results and feeds no choice of the project.
- **Owner choices (2026-11-30).**
  - Timing: the replay runs only after the G1 and G3 test evaluations. Its test split is a
    random split of the same released records, so it overlaps the orig-common test panels of
    both datasets; running after keeps a defect it might expose from shaping G1 or G3 before
    their test.
  - Split: a new 70/10/20 split per seed, stratified by class, so the 10-seed range also
    covers split variance (the article's split was not released).
  - Epochs: maximum 50, patience 15, the checkpoint of best validation accuracy, trained on
    the 70% only with no refit, as in the article.
- **Fixed by precedent.** Files as released with no deduplication, homology grouping, or recon
  negatives; ten run seeds; D1 to D10 of `specs/cnnprom_baseline_pilot.md` except D9, which the
  epoch choice above replaces; the R-026 criterion (a published value is reproduced when it lies
  within the 10-seed range).
- **Draft contract.** `configs/cnnprom_orig_pub_replay_v1.yaml` (status
  `draft_execution_blocked`, every gate closed). It pins the four released files by SHA-256.
  The *B. subtilis* Sn and CC of Table 2 are left null until transcribed from the article
  (Sp 0.95 is already recorded in `docs/cnnprom_overlap_leakage_finding.md`).
- **Spec.** `specs/modeling_methodology.md`: Reproductions and the M-1 row now record the
  decision.
- **Pending.** The Table 2 values; a split materialization step with hashed manifests; a driver
  that reuses the G1 training path with this partition source, with tests; approval; a bounded
  release after the G1 and G3 test evaluations. Nothing was split or trained.

## R-344 · 2026-11-30 · cu126 environment validated on bioserver03

- **Request (project owner, 2026-11-30, "Pode instalar o ambiente cu126 no bioserver03").**
  Second step of R-337: the environment `capsprom-py313-torch2130-cu126` on the coordinator.
  First committed as R-338, a number another entry already had; renumbered here.
- **Install.** `/opt/anaconda3/bin/conda create -p
  /mnt/nupeb/dprom/envs/capsprom-py313-torch2130-cu126 python=3.13.18` (conda-forge only). It
  is on the data disk because the root volume is at 86% (60 GB free). The pip requirement was
  the frozen list of `homegpu01` (145 packages, `torch==2.13.0+cu126`). Wheels were downloaded
  to `/mnt/nupeb/dprom/install/cu126/wheels` and installed with `--no-index`; `pip check` was
  clean, and the installed freeze is identical to the `homegpu01` list. The original
  `~/.conda/envs/capsprom-py313` (`2.11.0+cu128`) and the main checkout were not touched.
- **Concurrent work.** The E15 screening (`run_global_recon_study.py screen`, PID 193749) was
  running on the GPU throughout and kept running. The install ran under `nice -n 10`.
- **Validation (synthetic data, code snapshot `dc4ee8b` in
  `/mnt/nupeb/dprom/env_validation/cu126_dc4ee8b`).** `tests/test_neural_training.py` 9
  passed; `scripts/validate_gpu_resume_equivalence.py --device cuda` passed;
  `scripts/benchmark_neural_training.py --rows 8000 --epochs 3 --device cuda --in-process`:
  CapsProm 1.14 s per epoch, CNNProm 0.40 s, five-fold tranche 15.0 s. The GPU was shared
  with E15, so these times are not a clean measure.
- **Cross-host fixture (same code, seeds, and package list as `homegpu01`, R-336).** History
  hashes differ, as expected across GPU architectures. CapsProm: best epoch 2 on both hosts,
  best validation MCC 0.786290 on both. CNNProm: best epoch 3 on both, MCC 0.778502 here
  against 0.781446 on `homegpu01`. The paired-block rule of R-337 keeps such differences out
  of the paired comparisons.
- **Configuration.** `configs/compute_pool_v1.yaml` lists the environment as validated on
  `bioserver03`.
- **State.** No campaign, contract with a state, gate, dataset, or run changed.

## R-345 · 2026-11-30 · Decision M-6: the G0 grid, and its draft contract

- **Request (project owner, 2026-11-30).** "Desejo executar em bioserver04. Vamos prosseguir
  interativamente com as decisões." Each point below was put to the owner with a
  recommendation and chosen in chat; then "Yes, write the draft".
- **Decision M-6.**
  - Grid as proposed in `specs/modeling_methodology.md`: logistic regression
    `C ∈ {0.01, 0.1, 1, 10}`; XGBoost `max_depth ∈ {3, 4, 6}` × `n_estimators ∈ {300, 600}`
    × `learning_rate ∈ {0.05, 0.1}`; 16 configurations × 5 inner folds per dataset; mean
    inner MCC; features fixed at R4a `k = 3` plus R4b.
  - Logistic regression is standardized, with the scaler fitted on the training rows of each
    fit only, so one C weighs the k-mer and GC blocks alike. The pilot had no scaling, so
    its logistic regression numbers are not comparable with G0.
  - Fixed values from the pilot (liblinear, `max_iter` 500, balanced class weights for
    logistic regression; subsample and colsample 0.9, `hist` for XGBoost, no class weights),
    with the XGBoost thread count fixed at 8.
  - Per-family lock: within 0.005 of the family's best, the cheapest configuration, then the
    grid order. Final fits: XGBoost with the ten run seeds; logistic regression once
    (deterministic). Strategy A only.
  - Best member per dataset: the family lock with the higher inner MCC, logistic regression
    within 0.005. Both family locks are also reported apart, descriptively.
  - The GC-only reference stays under R-225; it is not a G0 member.
  - Cost: number of fits as the primary measure; wall and CPU time, threads, and host as
    descriptive records.
  - Scope: prokaryotic and eukaryotic domains under separate gates. The eukaryotic inputs do
    not exist yet (DEP-5), so a successor contract pins them with the same grid.
  - Host: bioserver04, CPU only, persisting under `/mnt/data/dprom`; a conda env
    `capsprom-py313` from `/opt/miniconda` and the lock file; code by `git archive` of a
    pinned commit. Environment setup and data transfer each need the owner's confirmation.
- **Draft contract.** `configs/g0_local_grid_v1.yaml` (status `draft_execution_blocked`, every
  gate closed), pinning training contract v2, its materialization record, and evaluation
  protocol v6; `tests/test_g0_local_grid_v1.py` checks the pins, the grid, and the gates.
- **Specs.** `specs/modeling_methodology.md` (G0 rows, M-6), `specs/model_group_selection_protocol.md`
  (D2), and `specs/capsprom_canonical_experiment.md` (bioserver04 now runs the G0 grid).
- **Pending.** A grid runner over the materialized files, with tests; the bioserver04
  environment and file transfer; owner approval; a bounded release per gate; the eukaryotic
  successor. Nothing was fitted, and no file was copied to bioserver04.
- **Number.** First appended as a second R-344 and swept into commit `6184a09` by a
  parallel session; renumbered R-345.

## R-346 · 2026-11-30 · Spacing-capsule prototype on a synthetic spacing benchmark

- **Request (project owner, 2026-11-30, "Prossiga"; "Yes, stabilize").** Exploratory
  prototype, not a contract arm: capsules whose pose carries sequence position, so routing
  agreement tests motif spacing. Code `src/capsprom/models/spacing_caps.py`, benchmark
  `scripts/run_spacing_benchmark.py`, tests `tests/test_spacing_caps.py`. No project dataset,
  partition, contract, or gate is read or changed; CPU only.
- **Model.** A convolution gives each part capsule a presence at every position; part j at
  position t votes for a parent at t + δ_jk (δ learned, in nt); a parent fires where the vote
  maps of all its parts coincide (Gaussian kernel of width σ_k, geometric mean over parts,
  maximum over positions). Stabilized start: part 0 at offset 0 and the other parts on a grid
  of relative offsets over [−30, 30] nt, one point per parent (8 parents); σ bounded to
  [1, 15] nt. A first version with soft-argmax positions stayed at chance, and the unbounded
  random start varied from 0.50 to 0.97 across seeds.
- **Benchmark.** 3,000 training and 1,000 validation synthetic 81-nt sequences; every
  sequence carries TTGACA and TATAAT at a random offset, and only the spacer separates the
  classes (15–19 nt positive; 10–13 or 22–26 nt negative). 60 epochs, seeds 0–4.
- **Result.** Validation accuracy, spacing capsules: 0.942, 0.988, 0.923, 0.804, 0.957
  (median 0.942); ablation without position: median 0.500; convolution with global max
  pooling: median 0.506. The parent with the largest head weight learned a relative offset of
  21.9, 23.9, 27.0, 13.8, and 22.9 nt (planted start-to-start distance 21–25 nt) with σ 1.2–1.5
  nt; seed 3, the weakest run, settled on an offset outside the planted range. A hand-set
  model (hexamer detectors, offset 23 nt, σ 1) separates the classes perfectly in the tests,
  and its ablation cannot.
- **Reading.** The mechanism recovers a planted spacing from labels alone, which a pooled
  convolution cannot. This is a synthetic benchmark; it says nothing yet about real promoter
  windows, which are aligned near the TSS. Any use on project data needs its own versioned
  design (pilot arm, inner folds only).

## R-347 · 2026-11-30 · Restricted worker key from homegpu01 to bioserver03

- **Request (project owner, 2026-11-30, "Criar a chave").** Third step of R-337: give
  `homegpu01` access to the coordinator, limited to coordinator commands.
- **Key.** `~/.ssh/capsprom_bioserver03_worker` (ed25519, comment
  `capsprom-worker-homegpu01`) generated on `homegpu01`, which now has an SSH alias
  `bioserver03` with strict host-key checking. The host keys were copied from the local
  `known_hosts`, not accepted on first use.
- **Restriction.** In `~/.ssh/authorized_keys` of `bioserver03` the key is installed with
  `restrict` and the forced command `/mnt/nupeb/dprom/coordinator/bin/coordinator_ssh_gate.sh
  homegpu01`. The file was backed up first (`authorized_keys.bak-<UTC time>`). The deployed
  gate equals `scripts/coordinator_ssh_gate.sh` (SHA-256 `678cd45d…`). It allows only
  `ping` until the coordinator commands exist, and logs every request to
  `/mnt/nupeb/dprom/coordinator/gate.log`.
- **Checks from `homegpu01`.** `ping` answered; `ls /` and `ping; id` were refused (exit
  126); a terminal request failed; `scp` was refused (`sftp-server` logged as refused); a
  local port forward was rejected ("administratively prohibited"). Test
  `tests/test_coordinator_ssh_gate.py` covers the gate (7 cases).
- **State.** No campaign, contract with a state, gate, dataset, or run changed.

## R-348 · 2026-11-30 · Split step and runner of the CNNProm orig-pub replay

- **Request (project owner, 2026-11-30, "Yes, write them").** The split materialization step
  and the driver of `configs/cnnprom_orig_pub_replay_v1.yaml` (M-1, R-343).
- **Code.** `src/capsprom/cnnprom_orig_pub.py` and `scripts/run_cnnprom_orig_pub_replay.py`
  (`split`, `train`, `test`, `report`), each stage behind its own gate or a release that opens
  it alone (`recon_global.check_release`, contract key `replay_contract_sha256`).
  - `split` checks the four released files by SHA-256 and record count, applies the contract
    rule (per class, `numpy.random.default_rng(seed)` permutation; test, then validation, then
    train) and writes one index manifest per dataset and seed, pinned in `plan.json`.
  - `train` reuses the G1 path (`_canonical_training_config`, `run_training_with_validation`)
    on the train and validation rows only; test rows are never passed.
  - `test` checks each split manifest and checkpoint hash, scores the test rows, logs one MLflow
    run per job, and writes `report.json`: min, median, and max over seeds of Sn, Sp, and CC, and
    whether each published value lies in the range (null while a Table 2 value is missing).
- **Training loop.** `NeuralTrainingConfig.selection_metric` (default `validation_mcc`) adds
  `validation_accuracy`, where the earliest epoch wins a tie. The field leaves the serialized
  contract at its default, so existing state hashes are unchanged.
- **Contract edits before any state file.** `research_log` and `runner` name this entry; the
  split and driver items leave `pending`. Design unchanged.
- **Tests.** `tests/test_cnnprom_orig_pub.py` (synthetic FASTA only): the split rule; the real
  contract stays closed; stages resume and report; a changed raw file, split, or checkpoint
  stops the run; a real two-dataset CPU fit selects the earliest epoch of best validation
  accuracy; the default metric leaves contract hashes. `make check`: 866 passed.
- **Numbering.** R-344 to R-347 were taken by other sessions while this was written.
- **Pending.** The *B. subtilis* Sn and CC of Table 2; approval; a bounded release after the G1
  and G3 test evaluations. Nothing was split or trained.

## R-349 · 2026-11-30 · G0 grid runner

- **Request (project owner, 2026-11-30).** "Yes, write the runner", after the M-6 draft (R-345).
- **Code.** `src/capsprom/g0_grid.py` and `scripts/run_g0_grid.py` (`grid`, `final`, `report`).
  - Loading checks the three pins of `configs/g0_local_grid_v1.yaml`, then every training file
    and fold manifest of the 36 datasets against the materialization record. The fold column
    of the manifest gives the inner folds; test panels are never opened.
  - `grid` (gate `prokaryotic_grid_enabled`): each of the 16 configurations on folds 0 to 4 of
    every dataset, seed 42. The ledger is rewritten atomically after each fold fit; a rerun
    resumes at the next fold and refuses a ledger of another contract or other files.
  - Locks: within a family, ties within 0.005 of the best go to the cheapest (C ascending;
    trees × depth, then the higher learning rate), then the grid order. The best member is
    the family lock with the higher criterion, logistic regression within 0.005.
  - `final` (gate `final_fits_enabled`): needs a complete grid; pins the ledger hash in its
    plan, refits both family locks on all training rows (logistic regression seed 42, XGBoost
    the ten run seeds), and saves each model with its hash.
  - Logistic regression is a `StandardScaler` plus `LogisticRegression` pipeline, so the
    scaler is fitted on each fit's training rows. Decision: positive above 0.5, exact ties to
    class 0.
  - Cost per fit: wall and CPU time, threads, host, and library versions. MLflow gets one run
    per grid trial and per final fit in the contract's own store; the store path, like the
    output root, can be overridden for tests and staging.
  - Releases use the scope key `g0_contract_sha256` and must open their gate alone.
- **Tests.** `tests/test_g0_grid.py`: grid order and size of the contract, the in-fit
  scaler and the tie decision, the lock rule, resume plus locks plus final fits, changed
  inputs, MLflow records, and the real contract refused without a release (all synthetic).
  The real contract was loaded on the workstation (36 datasets, hashes matching); no model
  was fitted on real data.
- **Contract.** The draft's pending list drops the runner and names it under `execution`; it
  is still a draft, so no state exists.
- **Not covered.** The eukaryotic domain (inputs pending, DEP-5) and test scoring of G0,
  which belongs with the G1 and G3 test step.

## R-350 · 2026-11-30 · Owner approval of the G0 grid contract

- **Decision (project owner, 2026-11-30).** "Approve the contract": `configs/g0_local_grid_v1.yaml`
  (R-345, runner R-349) is approved in design. Status `design_approved_execution_blocked`;
  `owner_study_approval` is true and every execution gate stays closed.
- **Contract hash after approval.** `07d7501bcb6b561b2f1237b8d194a2530331c610b2b16e3805d63a2ec79d4dba`. No state file exists, so the approval edit
  is the last change to v1; any later change of grid, data, seeds, or host needs v2.
- **Specs.** `specs/modeling_methodology.md` (G0 rows, M-6) and
  `specs/model_group_selection_protocol.md` (D2) now say approved.
- **Next, each with the owner's confirmation.** The conda env `capsprom-py313` on bioserver04;
  the copy of the training files and fold manifests to `/mnt/data/dprom`; a bounded release
  that opens `prokaryotic_grid_enabled` alone. Nothing was fitted or copied.

## R-351 · 2026-11-30 · Coordinator and worker of the distributed execution protocol

- **Request (project owner, 2026-11-30, "Implementar").** Fourth step of R-337.
- **Code.**
  - `src/capsprom/distributed/coordinator.py`: owner commands (`register`, `set-status`,
    `status`) and worker commands (`ping`, `snapshot`, `claim`, `heartbeat`, `return`,
    `release`, `close`).
    - Every state change runs under a `flock`, and the coordinator alone writes
      `plan_state.json`.
    - Paired-block affinity follows R-337.
    - A return is accepted only on a live lease. The coordinator verifies its contract
      hash, unit, job, and file hashes, refuses unsafe paths and overwrites across units,
      and records `host`, `environment_id`, `lease_id`, and the MLflow copy in the job
      entry.
  - `src/capsprom/distributed/worker.py`: snapshot with hash check, claim loop, one process
    per job with heartbeats, per-job return with the new files and a copy of the lease's
    MLflow store, `DRAIN`, and stop on failure.
  - `src/capsprom/distributed/unit.py`: runner map (`modeling_pilot_q`, `modeling_pilot`,
    `final_fit_pilot`, and `synthetic` for protocol checks). The worker masks later jobs as
    completed in a local plan, so `run_unit` runs exactly one job.
  - `scripts/coordinator_ssh_gate.sh` now dispatches the seven worker commands, with exact
    word counts and a strict word pattern (no leading `-`), to a fixed interpreter, code
    folder, and root. Owner commands stay unreachable.
- **Tests.** `tests/test_distributed_execution.py` (15) covers:
  - claim order and affinity, pool, environment, and pause checks;
  - release of an idle unstarted block, and a block with results never moving;
  - merging a return, and refusing bad returns (hash, path, contract, dead lease, other
    worker);
  - overwrites across units, close and release;
  - registration over earlier results, plan masking;
  - a whole campaign run by a worker through the local coordinator.

  `tests/test_coordinator_ssh_gate.py` (26) covers the gate.
- **Deployment on `bioserver03`.** `/mnt/nupeb/dprom/coordinator/code/src` holds
  `capsprom/__init__.py`, `state.py`, and `distributed/` from this change. The gate in
  `bin/` equals the repository file (SHA-256 `218d05d4…`). `homegpu01` got the same
  `distributed/` package in its checkout.
- **Live check (synthetic, no data or training).**
  - Campaign `synthetic-check-1` under `/mnt/nupeb/dprom/coordinator/selftest/`: 3
    datasets × 2 arms × 1 seed × 3 jobs, with pool `bioserver03` and `homegpu01`.
  - Two workers ran at once: `bioserver03` locally, and `homegpu01` through
    `ssh:bioserver03` and the gate. All 18 jobs completed.
  - Blocks: `syn1` and `syn3` went to `bioserver03` (12 jobs), `syn2` to `homegpu01` (6
    jobs); each block stayed on one host.
- **State.** No research campaign, contract with a state, gate, dataset, or run changed; the
  E15 screening kept running.

## R-352 · 2026-11-30 · Table 2 values of B. subtilis for the orig-pub replay

- **Request (project owner, 2026-11-30, "Yes, look them up").** Transcribe the *B. subtilis*
  Sn and CC that R-343 left null in `configs/cnnprom_orig_pub_replay_v1.yaml`.
- **Source.** The article XML of Umarov and Solovyev (2017), PLOS ONE, DOI
  10.1371/journal.pone.0171410, read through PLOS's file service. Table 2 ("The accuracy and
  parameters of CNN models"; columns Organism, Sn, Sp, CC, CNN architecture): *B. subtilis*
  0.91, 0.95, 0.86, `100,15, 2 / 250, 17, 2`; *E. coli* σ70 0.90, 0.96, 0.84,
  `100,7, 0 / 150, 21, 12`. Both architectures equal the contract's, and the *E. coli* values
  equal those already recorded. The abstract gives the same *B. subtilis* values.
- **Contract edit before any state file.** *B. subtilis* `published` is now 0.91, 0.95, 0.86,
  with a note that Table 1 reports 746 promoters and 2,000 non-promoters, twice the released
  counts (`docs/dataset_reconstruction_sources.md`), so the published values come from a set
  reported as twice the size of the released files the replay uses. The transcription item
  leaves `pending`.
- **Tests.** `tests/test_cnnprom_orig_pub.py` checks the transcribed CC instead of a null.
  The full suite passed (907 passed, 1 skipped).
- **Numbering.** R-350 and R-351 were taken by other sessions while this was written.
- **Pending.** Owner approval; a bounded release after the G1 and G3 test evaluations.

## R-353 · 2026-11-30 · Owner approval of the CNNProm orig-pub replay contract

- **Approval (project owner, 2026-11-30).** "Aprovo o contrato da réplica orig-pub."
- **Contract.** `configs/cnnprom_orig_pub_replay_v1.yaml` becomes version 1.0.0, status
  `design_approved_execution_blocked`, `owner_contract_approval: true`. SHA-256 after approval
  (LF): `f1444ce9b4dcc7d462413b380ce8abf43728ddad29896aa903d741f82f8d1b08`. Design unchanged
  from R-343, R-348, and R-352. Split, training, and test gates stay closed.
- **Runner.** `Replay.gate` now refuses any stage while `owner_contract_approval` is not true;
  a test covers it. `make check`: 908 passed, 1 skipped.
- **Spec.** `specs/modeling_methodology.md` (Reproductions and the M-1 row) records the
  approval.
- **Next.** One bounded release per gate, drafted only after the G1 and G3 test evaluations
  (R-343). Nothing was split or trained.

## R-354 · 2026-11-30 · G0 environment on bioserver04

- **Request (project owner, 2026-11-30).** "Yes, set up the env", after the G0 contract
  approval (R-350), for the host and storage of M-6 (R-345).
- **Install.** `/opt/miniconda/bin/conda create -p /mnt/data/dprom/envs/capsprom-py313
  -c conda-forge --override-channels python=3.13.11 pip` (conda 25.11.1; the workstation's
  Python version, where the lock was made). Then `pip install -r requirements/lock-py313.txt
  --extra-index-url https://download.pytorch.org/whl/cpu`. The lock was copied to
  `/mnt/data/dprom/install/g0-env/` (SHA-256 `3684de8754c06b57…`, equal to the repository
  file); the conda and pip logs and the freeze are kept there.
- **Checks.** `pip check` clean; the sorted `pip freeze` is identical to the lock; imports of
  numpy 2.5.1, scikit-learn 1.9.0, xgboost 3.3.0, mlflow 3.14.0, and torch 2.13.0+cpu. The
  env takes 2.6 GB on the data disk.
- **Placement.** The env is a prefix env on the data disk, as on bioserver03 (R-344), not a
  named env under `/opt/miniconda`; the contract's `execution.environment` names its origin,
  and this entry gives its path. `/mnt/data/dprom` was created for this; `/mnt/data/prom` and
  the old `~/workspace/capsprom` were not touched.
- **Not done.** No code archive and no data on bioserver04 yet; no fit. Next: the code by
  `git archive` of a pinned commit and the training files with their hashes, each with the
  owner's confirmation, then a release for `prokaryotic_grid_enabled`.

## R-355 · 2026-11-30 · G0 code and training files on bioserver04

- **Request (project owner, 2026-11-30).** "Yes, copy them", after the G0 environment (R-354).
- **Code.** `git -c core.autocrlf=false archive` of commit `9b96688307ab553f10ad8cc54d32d7861cafd4d2`
  (tar SHA-256 `fce1f9946d2da709…`), extracted to
  `/mnt/data/dprom/g0_local_grid_v1/repo-9b96688/`. A first archive made with the
  workstation's `core.autocrlf=true` carried CRLF line endings, so every pinned hash
  differed and `load_g0_grid` refused it; that copy, minutes old, was deleted and replaced.
  Future archives for remote hosts must disable the conversion.
- **Data.** Only the 36 training files and 36 fold manifests of
  `data/interim/prokaryotic_orig_common_training_v2/` (72 files, 60 MB), streamed by tar into
  the same tree. No test file was copied (0 files matching `test` under `data/`).
- **Checks on bioserver04.** With the env of R-354, `load_g0_grid` passed: the three pins of
  `configs/g0_local_grid_v1.yaml` and the training and fold hashes of all 36 datasets match
  the materialization record. `report` gives "not started". `tests/test_g0_grid.py` and
  `tests/test_g0_local_grid_v1.py` passed there (10 tests, synthetic).
- **Not done.** No fit. The output root `/mnt/data/dprom/g0_local_grid_v1/outputs` and the
  MLflow store do not exist yet. Next: a bounded release that opens
  `prokaryotic_grid_enabled` alone, naming this commit.

## R-356 · 2026-11-30 · Primary-capsule redundancy of the G3 locks (OrthCaps diagnostic)

- **Request (project owner, 2026-11-30, "Faça isso"; "Yes, register it").** Descriptive
  diagnostic before any OrthCaps-style arm (Geng et al., CVPR 2024, arXiv 2403.13351; code
  github.com/ornamentt/Orthogonal-Capsnet). It trains nothing and chooses nothing; no
  contract, gate, lock, dataset, or partition changed.
- **Run.** `scripts/diagnose_g3_primary_redundancy.py` on bioserver03, CPU only
  (`CUDA_VISIBLE_DEVICES` empty, E15 untouched), in
  `/mnt/nupeb/dprom/capsprom_g3_local_study_v1` (code commit `4c5d34d7…`), over the 360
  strategy-A final checkpoints (36 locks × 10 seeds) and 256 training rows per dataset
  (shuffled with seed 0); no test row read. Output `result.json` (`21b32de0…`) and `run.log`
  in `/mnt/nupeb/dprom/capsprom_g3_redundancy_diag/`; not in the repository.
- **Measures.** Weight level: maximum |cosine| between flattened primary filters of capsule
  types. Activation level: a capsule is redundant at τ when a larger-norm capsule of the same
  sample has cosine > τ with it (upper bound of the greedy OrthCaps pruning); inactive when
  its norm is below 0.1. Effect: prediction agreement after zeroing redundant (τ 0.95) and
  inactive capsules before routing, without retraining.
- **Result.** Finding F-223.
- **Caveats.** Rows were seen by the final fits, so this describes model structure, not
  performance. Zeroing without retraining changes the vote mass of the routing and is the
  harshest form of pruning.

## R-357 · 2026-11-30 · Pilot Q v2: the first shared campaign

- **Request (project owner, 2026-11-30, "Crie o contrato da primeira campanha
  compartilhada").** The owner chose pilot Q ("Pilot Q (Recomendado)") over pilot R, whose
  runner has no worker adapter yet.
- **RegulonDB decision (project owner, 2026-11-30, "Autorizar homegpu01").** The choice of
  R-152 and R-172 extends to `homegpu01`: the CNNProm *E. coli* training-partition rows of
  pilot Q may go to the owner's home GPU worker. No acquired RegulonDB file goes there.
  Recorded in `docs/regulondb_license_compliance.md`, rule 3.
- **Contract.** `configs/modeling_pilot_q_v2.yaml` supersedes v1 (`3ae45700…`), still a draft
  with every gate closed and no state file. The science is v1's: inputs, datasets, arms,
  seeds, folds, training rules, parameter matching, primary measure, pairing, and promotion
  rule. Only the execution changes:
  - two hosts, `bioserver03` (coordinator and worker) and `homegpu01`;
  - one environment, `capsprom-py313-torch2130-cu126`;
  - paired-block affinity: 9 blocks (dataset, seed) of 6 arms;
  - units of five fold jobs, leases of 30 min, blocks releasable after 12 h idle;
  - output on `/mnt/nupeb/dprom/modeling_pilot_q_v2`, one MLflow store per lease;
  - the host of each block is reported.
  It pins the remote usage policy v4 and the compute pool v1 by hash.
- **Tests.** `tests/test_modeling_pilot_q_v2.py` checks that v2 equals v1 outside the
  execution, that the execution block matches the policy and the compute pool (every pool
  host has the environment, and the runner exists in `capsprom.distributed.unit`), and that
  `load_pilot` accepts v2.
- **Pending (owner).** Prepare the plan on `bioserver03`, register the campaign with the
  coordinator, and give a bounded release; on `bioserver03` the GPU stays with E15 until its
  stage-1 screening ends.
- **State.** No run, gate, dataset, or partition changed.

## R-358 · 2026-11-30 · Pilot Q v2 plan prepared and registered, paused

- **Request (project owner, 2026-11-30, "Preparar e registrar").**
- **Snapshot.** `/mnt/nupeb/dprom/modeling_pilot_q_v2/snapshot` (11 MB) is the worker
  snapshot and the campaign root:
  - `src`, `configs`, `manifests`, `scripts`, and `pyproject.toml` at commit `7697d68`
    (`SNAPSHOT_COMMIT`);
  - for each of the three datasets, only the contract-v2 materialized training file and
    fold manifest, copied from `/mnt/nupeb/dprom/capsprom_g3_local_study_v1`. No test file is
    in it.
- **Pitfall.** The first archive was exported with this machine's `core.autocrlf=true`,
  which turned LF into CRLF. `load_pilot` then refused the G3 study pin. The code was
  re-exported with `git -c core.autocrlf=false archive`; the pins and the v2 hash
  (`5aea466f…`) match, and no file has a carriage return. Snapshots must always be exported
  that way.
- **Plan.** `prepare_plan` (cu126 environment, CPU only, the E15 GPU untouched) wrote
  `/mnt/nupeb/dprom/modeling_pilot_q_v2/out/plan_state.json` (`1df5d1ad…`): 54 units, 270
  fold jobs, 9 blocks, with `config_sha256` of v2. Each dataset's files were checked against
  the G3 materialization record.
- **Registration.** Campaign `modeling-pilot-q-v2` under `/mnt/nupeb/dprom/coordinator`
  (`register.json` beside the plan):
  - pool `bioserver03` and `homegpu01`, environment `capsprom-py313-torch2130-cu126`;
  - runner `modeling_pilot_q`, device `cuda`;
  - lease 30 min, block release 12 h;
  - planned release `configs/modeling_pilot_q_v2_release_v1.yaml`, which does not exist yet.

  The campaign was set to `paused` right away. A claim from `homegpu01` through the gate
  answered "campaign is paused", and no lease was created.
- **To start.** The owner approves a release. It is committed and copied to
  `snapshot/configs/`. Then `set-status modeling-pilot-q-v2 open`, and a worker loop on each
  host is launched as a registered persistent job. On `bioserver03`, only after the E15
  stage-1 screening frees the GPU.
- **State.** No run, gate, dataset, or partition changed; nothing was trained.

## R-359 · 2026-11-30 · Draft release of pilot Q v2

- **Request (project owner, 2026-11-30, "Redigir o release").** A draft for approval; it opens
  nothing yet.
- **Draft.** `configs/modeling_pilot_q_v2_release_v1.yaml` targets pilot Q v2 (`5aea466f…`)
  and the registered plan (`1df5d1ad…`): 54 units, at most 270 fold jobs, hosts
  `bioserver03` and `homegpu01`, environment `capsprom-py313-torch2130-cu126`, device `cuda`.
  - **Start.** `homegpu01` when the owner opens the campaign; `bioserver03` only after the E15
    stage-1 screening frees the GPU.
  - **Stop.** The owner may pause at any time.
  - **Transfer.** Only the gate snapshot goes to the workers: code, configs, manifests, this
    release, and the training file and fold manifest of each dataset. The *E. coli* rows go
    under R-152, R-172, and R-357.
  - **Retention.** Only `plan_state.json` returns to the workstation. The `homegpu01` copies
    are removed after the pilot unless the owner decides otherwise.

  Only `training_enabled` is listed, and it stays `false` until approval.
- **Test.** `tests/test_modeling_pilot_q_v2.py` checks that the release targets v2, names its
  pool and environment, and lists only the training gate. A draft must fail
  `check_pilot_release`, and an authorized release must pass it.
- **Approval steps.** Set `training_enabled: true` and `status: authorized` with the date and
  the owner's words, then commit. Copy the file to `snapshot/configs/`, open the campaign,
  and launch the worker loops as registered persistent jobs.
- **State.** No gate opened; nothing ran.

## R-360 · 2026-11-30 · Draft release for the G0 grid on bioserver04

- **Request (project owner, 2026-11-30, "Sim, redija a release").** After R-355, which left a
  bounded release for `prokaryotic_grid_enabled` as the next step.
- **Draft.** `configs/g0_local_grid_v1_grid_release_v1.yaml`, status `draft`, gate
  `prokaryotic_grid_enabled: false`; it names no other gate. Scope: the prokaryotic grid of
  `configs/g0_local_grid_v1.yaml` (`07d7501b…`) on its 36 datasets, 16 configurations, seed
  42, at most 2,880 fold fits, CPU only on bioserver04; no final fit, no eukaryotic dataset,
  and no test evaluation.
- **Code on the host.** The release runs the archive of `9b96688` already on bioserver04
  (R-355). `git diff 9b96688 HEAD` is empty for the contract, `g0_grid.py`,
  `run_g0_grid.py`, `recon_global.py`, and `requirements/`, so no new archive is needed;
  only this release file is copied next to it and its hash checked there before start.
- **Host state (read only, 2026-11-30 22:19 UTC).** bioserver04: load 0.00, 27 of 30 GB
  free; no training job; only an idle Jupyter kernel of another project. The output root
  and MLflow store do not exist yet.
- **Policy note.** `configs/capsprom_remote_usage_policy_v4.yaml` gives bioserver04 the role
  `heavy_cpu_auxiliary_and_remote_backup` with `canonical_training_workers: 0`; the release
  records that the G0 contract, approved after it (R-350), names this host for the CPU-only
  grid, which is not a worker of the distributed protocol. The owner's authorization of the
  release settles this; the policy itself is unchanged.
- **Tests.** `tests/test_g0_local_grid_v1.py` checks the release pins, that it names only the
  grid gate, that the draft is refused, and that an opened copy passes the grid gate and not
  `final_fits_enabled`. `make check`: 913 passed, 1 skipped.
- **Next (owner).** Authorize the release (status `authorized`, gate true, `authorized_on`,
  `authorization_source`), then copy it to the host, register the job in
  `manifests/remote_jobs.json`, and start the grid.
- **State.** No run, gate of the contract, dataset, or partition changed.

## R-361 · 2026-11-30 · G0 grid release authorized and started on bioserver04

- **Authorization (project owner, 2026-11-30, "Autorizo, pode iniciar").** The release of
  R-360 is now `authorized` with `prokaryotic_grid_enabled: true` and no other gate
  (SHA-256 `fc7d0ef8…`). It was copied into `/mnt/data/dprom/g0_local_grid_v1/repo-9b96688`
  and its hash, and the contract's (`07d7501b…`), matched on the host.
- **Start.** 2026-11-30 22:25:41 UTC, `setsid nohup`, PID 41528, log `logs/grid.log`, exit
  code to `logs/exit_code`; registered as `g0-local-grid-v1-grid` in
  `manifests/remote_jobs.json`. The ledger records the contract and release hashes and
  `test_partitions_read: false`; 426 fold fits were done at 22:27 UTC.
- **State.** No other gate, dataset, or partition changed; final fits need their own release.

## R-362 · 2026-11-30 · Pilot Q v2 release authorized; homegpu01 worker launched

- **Number.** Committed first as R-361, which a concurrent G0 entry already had. The release
  file and commit `ac6add0` cite R-361 for this entry; the release is not edited, since its
  hash is pinned in the snapshot and the job registry.

- **Approval (project owner, 2026-11-30, "Aprovar o release").**
  `configs/modeling_pilot_q_v2_release_v1.yaml` was set to authorized with
  `training_enabled: true` in commit `ac6add0` (SHA-256 `6bc190f0…`).
- **Snapshot.** The committed release was copied to `snapshot/configs/` (same hash), and
  `SNAPSHOT_COMMIT` now also names `ac6add0`. The snapshot code stays at `7697d68`: `src`,
  `scripts`, and `manifests` have no change between `7697d68` and `ac6add0`. `PilotQ.gate`
  accepted the release on the snapshot.
- **Opened.** `set-status modeling-pilot-q-v2 open` was run at about 22:25 UTC.
- **homegpu01 worker.** Launched with `setsid nohup` and `CUBLAS_WORKSPACE_CONFIG=:4096:8`:
  - log: `~/capsprom_worker/jobs/modeling-pilot-q-v2.log`;
  - exit-code file: `~/capsprom_worker/jobs/modeling-pilot-q-v2.exit` (atomic);
  - PID: 3841.

  It took lease `9fdc2e98…` on unit `cdbprom-chlamydophila-pneumoniae.orig-common-v1--Q0--s42`,
  and fold 0 was accepted by the coordinator at 22:26:31 UTC (4 files).
- **bioserver03 worker.** Not launched: the E15 screening (PID 193749) still holds the GPU.
- **Pending.** A registry entry in `manifests/remote_jobs.json` for the worker loop.
- **State.** Training of pilot Q v2 has started on `homegpu01`; no test partition is read.

## R-363 · 2026-11-30 · Pilot Q v2: workers finish their blocks first; worker registered

- **Problem.** Pilot plans list every seed of an arm before the next arm. The coordinator
  took the first claimable unit in plan order, so the first worker to start took a new
  block with each Q0 unit. At the 22:31 UTC check, `homegpu01` held all three Chlamydophila
  blocks (s42, s43, s44) after 18 jobs. Alone, it would have taken all nine blocks before
  `bioserver03` joined, leaving `bioserver03` nothing to claim.
- **Fix.** `claim` now offers a worker the units of the blocks it already holds first, in
  plan order, and only then the units that would assign a new block. Affinity, expiry, and
  the release window are unchanged. This is a scheduling change only; no result or job
  identity changes.
  - New test: `test_a_worker_finishes_its_blocks_before_taking_a_new_one`.
  - The reassignment test was adapted: a worker takes over an idle block only when it holds
    no started block of its own.
- **Deployment.** On `bioserver03`, only `code/src/capsprom/distributed/coordinator.py` was
  replaced, by one atomic rename (SHA-256 `a2a67d81…`). The earlier file is kept as
  `coordinator.py.before-block-preference`. The running `homegpu01` worker was not touched
  and kept its lease. After the change it holds the three Chlamydophila blocks and will
  finish them (18 units) before it takes another block.
- **Registry.** `manifests/remote_jobs.json` gained
  `modeling-pilot-q-v2-worker-homegpu01-1` (PID 3841, log, atomic exit-code file, release
  hash, and result and checkpoint paths).
- **E15.** Still running on the `bioserver03` GPU, so the `bioserver03` worker stays off.

## R-364 · 2026-11-30 · G0 grid complete; results returned

- **Request (project owner, 2026-11-30).** "Do it here": record the end of the grid started in
  R-361 and bring its results back.
- **Completion.** The process ended with exit code 0; the ledger was last written at
  2026-11-30T22:34:57Z, about 9 minutes after the start. 2,880 fold fits, 576 of 576 trials
  complete, `test_partitions_read: false`; the ledger names contract `07d7501b…` and release
  `fc7d0ef8…`. The MLflow store passes `PRAGMA integrity_check` and holds 576 runs.
- **Return.** `run_g0_grid.py report` was written on the host as `outputs/grid/report.json`.
  Ledger (`9727dc22…`), report (`caf9a31f…`), `mlflow.db` (`c591f3e6…`), `grid.log`, and
  `exit_code` were hashed into `outputs/grid/return.sha256` on the host, copied to
  `outputs/g0_local_grid_v1/` here, and all five checked OK. The registry entry
  `g0-local-grid-v1-grid` is `completed`. The host copies stay in place.
- **Cost.** 0.11 h wall and 0.81 h CPU in all; logistic regression 720 fits in 55 s, XGBoost
  2,160 fits in 358 s (8 threads), at most 1.0 s per fit. The budget disclosed next to every
  G0 contrast is 16 configurations and 80 fold fits per dataset.
- **Locks (inner folds only).** Best member: logistic regression on 25 datasets (19 primary,
  6 sensitivity), XGBoost on 11 (all primary). XGBoost minus logistic regression family lock,
  median −0.010 (−0.063 to +0.028). Best mean inner MCC per dataset: median 0.459 (0.230 for
  `ipro-mp-15-pseudomonas-putida-kt2440` to 0.714). XGBoost locks are mostly the cheapest
  corner (depth 3, 300 trees on 23 datasets); 5 sit at depth 6.
- **Finding F-224: the logistic regression lock sits on the lower edge of C.** C = 0.01 is the
  lock on 28 of 36 datasets and the strict best on 17; the criterion falls with C on 9. The
  margins are small (C = 0.01 minus the best larger C: median −0.0005, at most +0.0175), so
  stronger regularization than the grid allows may help logistic regression a little. The
  grid is fixed in v1, whose state now exists; widening it needs a v2 contract and an owner
  decision, and it must be decided on inner folds before any G0 test result.
- **Next.** The final-fit release (`final_fits_enabled`) for both family locks of every
  dataset, needing the owner's authorization. Nothing was refitted and no test file was read.
- **Cross-check.** The session that started the grid read the same ledger independently and
  got the same best members, C-edge count, and median, with its own checksum-verified copy in
  `outputs/remote_snapshots/g0_local_grid_v1`. It adds, descriptively: G3 lock minus G0 best,
  primary inner MCC, median +0.336 (minimum +0.046), positive on 30 of 30.
- **Numbering.** The log has two R-361 headings: the G0 release authorization (`ae24bca`) and
  pilot Q v2 (`174d5de`). The authorized release `fc7d0ef8…`, pinned in the ledger, cites
  R-361 for the G0 entry, so neither heading is renumbered; G0 references to R-361 mean the
  G0 entry.

## R-365 · 2026-11-30 · Draft release for the G0 final fits

- **Request (project owner, 2026-11-30, "Redija a release dos fits finais do G0").** After
  the complete grid (R-364).
- **Draft.** `configs/g0_local_grid_v1_final_release_v1.yaml`, status `draft`, gate
  `final_fits_enabled: false`; it names no other gate. Scope: both family locks of the 36
  datasets refitted on all training rows, logistic regression with seed 42 and XGBoost with
  the ten run seeds, 396 fits, CPU only on bioserver04; no grid trial, no eukaryotic
  dataset, and no test evaluation. It pins the contract (`07d7501b…`), the grid release
  (`fc7d0ef8…`), and the complete grid ledger (`9727dc22…`), which the runner also pins in
  its final plan.
- **Code.** The archive of `9b96688` already on the host; `git diff 9b96688 HEAD` is still
  empty for the contract, the G0 runner, `recon_global.py`, and `requirements/`.
- **Caveat recorded in the release.** F-224 (logistic regression lock at C = 0.01 on 28 of 36
  datasets): these fits use the v1 locks; a wider grid would be a v2 contract with its own
  grid and final fits.
- **Tests.** `tests/test_g0_local_grid_v1.py` checks the pins, the single gate, that the
  draft is refused, and that an opened copy passes `final_fits_enabled` and not the grid
  gate. `make check`: 915 passed, 1 skipped.
- **Next (owner).** Authorize the release; then copy it to the host, check its hash, register
  the job, and start `run_g0_grid.py final`.
- **State.** No run, contract gate, dataset, or partition changed.

## R-366 · 2026-11-30 · E15 screening: halfway check and a shared-GPU interval

- **Progress (22:57 UTC).** 945 of 1,920 jobs completed and none failed. The last completed job
  was s31 on iPro-MP 02, the largest recon dataset. That is about 32 s per fit since 14:33 UTC,
  so the run should end near 2026-12-01 07:30 UTC. The run folder's code still matches the
  `570e904` file list, and the screening process (pid 193749, 5.2 GB) is the only one on the
  GPU. The log has no traceback and no out-of-memory message.
- **Shared-GPU interval.** The release requires that no other run use the GPU while this
  screening holds it, but the cu126 validation of R-344 did use it. It ran
  `test_neural_training.py`, the GPU resume check, and a three-epoch benchmark, for a few
  minutes, in its own environment and folder. That changes only timing: another process's
  kernels do not change this run's arithmetic, and no fit failed in that interval. Later
  GPU work (pilot Q v2, the bioserver03 worker) waited for the screening, as R-357 to R-363
  record.
- **Registry.** `last_checked_at_utc` of `capsprom-global-recon-study-v1-screening` was
  updated.
- **State.** No gate, contract, or run changed.

## R-367 · 2026-11-30 · G0 v2: C extended downwards, v2 primary (draft)

- **Request (project owner, 2026-11-30).** After the discussion of F-224: "Desejo robustez com
  a v2". Choices put to the owner with a recommendation:
  - logistic regression lock in v2: the highest mean inner MCC, no tolerance; an exact tie to
    the smaller C (recommended and chosen), because the v1 rule would push the lock to any new
    lower edge where the curve is flat;
  - scope: logistic regression refitted over C ∈ {0.0001, 0.001, 0.01, 0.1, 1, 10}, the four
    v1 values serving as an exact equivalence check; XGBoost not refitted, its lock taken from
    the v1 ledger (recommended and chosen);
  - use: **v2 replaces v1 as the primary G0** (owner's choice; the recommendation was a
    side-by-side sensitivity). The extension was chosen after inspecting v1 inner-fold results
    only, with no test result anywhere in G0, so the contract declares it an adaptive step and
    the budget disclosed next to every G0 contrast becomes 18 configurations per dataset.
- **Draft contract.** `configs/g0_local_grid_v2.yaml` (status `draft_execution_blocked`, every
  gate closed). It pins the same training contract, materialization record, and protocol as
  v1, plus `g0_reference`: the v1 contract (`07d7501b…`), its grid release (`fc7d0ef8…`), and
  the complete v1 ledger (`9727dc22…`, read on the host from
  `/mnt/data/dprom/g0_local_grid_v1/outputs/grid/ledger.json`). Final fits under v2: the v2
  logistic regression lock (seed 42) and the v1 XGBoost lock (ten run seeds), 396 fits.
- **Code.** `g0_grid.py` gains a per-family `lock_tolerance`, a pinned reference ledger for
  families the grid does not fit, and `check_reference`, which refuses locks unless every
  trial shared with the reference reproduces its fold MCCs exactly. `grid_configurations`
  accepts a family without a grid. v1 behaviour is unchanged: with the real returned v1
  ledger the new lock code gives the same 36 XGBoost locks as the v1 report.
- **Tests.** `tests/test_g0_grid.py` (lock rule with tolerance 0, a synthetic v2 run against a
  v1 reference, tampered reference and non-reproduced MCCs refused) and
  `tests/test_g0_local_grid_v2.py` (pins, grid, gates, and the returned v1 ledger).
- **v1 final-fit release superseded.** The draft `configs/g0_local_grid_v1_final_release_v1.yaml`
  (R-365, written in parallel by another session) refits the v1 locks. With v2 primary it must
  not be authorized; it is left unchanged as a draft. v1's `final_fits_enabled` stays closed.
- **Pending.** Owner approval of v2; the code of the approving commit on bioserver04 (the
  training files of R-355 are reused); a grid release, then a final-fit release for v2.
  Nothing was fitted.

## R-369 · 2026-11-30 · E15 screening analysis written (rule A, weighted score)

- **Request (project owner, "Yes, the analysis").** The analysis of the E15 stage-1 screening is
  written while the screening runs, so that the returned plan can be read as soon as it ends.
- **Script.** `scripts/analyze_e15_screening_rule_a.py`.
  - **Score.** Rule A of M-17 (specs/modeling_methodology.md, Part 3) with the one change in
    the study contract's `stage_1_screening.analysis`. A configuration's score is the
    cluster-weighted fold-0 trial score over the 30 primary recon datasets
    (`recon_global.screening_scores`). A configuration that failed on any dataset has no score.
  - **Steps 2 to 4.** The equivalent set, the lean set, and the per-axis ranges reuse `rule_a`
    of `scripts/analyze_g3_screening_rule_a.py` unchanged.
  - **Plan check.** The script refuses a plan whose identity is not that of this study's
    screening: the 64 configurations, the 30 identities, and fold 0.
  - **Running plans.** It refuses a plan with pending jobs unless `--allow-incomplete` is
    given. Such a report is marked provisional and proposes no space.
- **Report contents** (descriptive, for the owner's approval under R-151):
  - the proposed space in the field form of `CapsPromSearchSpace`, which is the form of
    `stage_2_search.frozen_space` in the successor contract;
  - the axes on which the reference configuration lies outside that space. The reference is
    E15's trial 0 only if it lies inside (study contract, M-17);
  - the median score by value of each discrete axis, including the primary stride
    (see F-221);
  - each dataset's best fold-0 configuration, and the table of all scored configurations.
- **Tests.** `tests/test_analyze_e15_screening_rule_a.py`, 5 tests:
  - a synthetic finished plan gives a space that `CapsPromSearchSpace` accepts, and every
    lean member lies inside it;
  - the weighted score, not the median, drives the ranking;
  - failed configurations are left unscored, and incomplete plans are provisional;
  - a plan of another screening is refused;
  - on the returned G3 plans (local data), the field conversion reproduces the approved
    frozen G3 space of R-279 exactly, except the stride that came from screening v3.
- **Check on the live plan.** A copy of the running plan, taken at about 23:20 UTC and then
  deleted, matched the study identity (`d4ac2d31…`). It had 955 of 1,920 jobs completed, 31
  configurations fully scored, and none failed. Only those counts were read. No ranking or
  provisional space was looked at, so nothing is chosen before the screening ends.
- **State.** No contract, run, or gate changed.

## R-368 · 2026-11-30 · Owner approval of the G0 v2 contract

- **Decision (project owner, 2026-11-30).** "Approve v2": `configs/g0_local_grid_v2.yaml`
  (R-367) is approved in design and is the primary G0. Status
  `design_approved_execution_blocked`; `owner_study_approval` is true and every execution
  gate stays closed.
- **Contract hash after approval.** `065b95c629f3e9ff756b9db55b16c39e81d68f68f95d2e855b028ab3e53eb6c9`.
  No v2 state exists, so this is the last change to v2.
- **v1.** Its grid ledger stays the pinned reference for XGBoost; its final-fit release draft
  (R-365) stays unauthorized and its `final_fits_enabled` closed.
- **Next, each with the owner's confirmation.** The code of the approving commit on
  bioserver04 (LF archive), next to the training files of R-355; a bounded release that opens
  `prokaryotic_grid_enabled` of v2 alone; then the v2 final-fit release. Nothing was fitted.

## R-370 · 2026-11-30 · G0 v2 code on bioserver04 and draft grid release

- **Request (project owner, 2026-11-30).** "Yes, both": send the v2 code to bioserver04 and
  draft its grid release, after the v2 approval (R-368).
- **Code.** `git -c core.autocrlf=false archive` of commit
  `1ce426f58adff7923003f278529332c0ac10fc74` (tar SHA-256 `59182c9a4622300799314c3eef3a3b29d2a594ceb479031d48c387dbb32ed162`,
  checked on the host), extracted to `/mnt/data/dprom/g0_local_grid_v2/repo-1ce426f/`.
- **Data.** The 36 training files and 36 fold manifests of R-355 were copied on the host from
  the v1 tree (`cp -a --parents`); no file crossed the network and no test file is there.
- **Checks on bioserver04.** `load_g0_grid` with the v2 contract passed (pins and the
  training and fold hashes of all 36 datasets); the grid is C ∈ {0.0001, …, 10} with
  tolerance 0 for logistic regression and 0.005 for XGBoost; `reference_ledger` read the v1
  ledger with its pinned hash and contract (2,880 fits); `report` gives "not started". The
  G0 tests passed there (16, with the returned-ledger test skipped because that copy is on the
  workstation only).
- **Draft release.** `configs/g0_local_grid_v2_grid_release_v1.yaml` (status `draft`,
  SHA-256 `96a0b4d2064b98a171cd3664490c6cbba80abaa37f0f3f33741d5ed2cb9704ff`), opening only `prokaryotic_grid_enabled` of v2: logistic regression only,
  1,080 fold fits, about 2 min of CPU, output in `/mnt/data/dprom/g0_local_grid_v2`. The
  contract, runner, `recon_global`, pins, and lock are byte-identical between `1ce426f` and
  this commit. Completion requires the equivalence check (the 4 × 36 trials shared with v1
  reproduce the v1 fold MCCs exactly) before any final fit.
- **Tests.** `tests/test_g0_local_grid_v2.py`: the release pins, its single gate, refusal while
  draft, and refusal for the v1 contract.
- **Numbering.** An uncommitted E15 entry briefly shared R-368 with the v2 approval; its
  session renumbered it R-369 (`3f2fadf`).
- **Next (owner).** Authorize the release; then copy it to the host, check its hash, register
  the job, and start the grid. Nothing was fitted.

## R-371 · 2026-11-30 · Residual stem axis for the global G3 search (proposal)

- **Request (project owner, 2026-11-30).** After a discussion of whether ResNets suit the
  project: "rascunhe a opção 2 como proposta de eixo do G3". A ResNet as its own comparator
  group was set aside, because it is a tuned modern CNN outside the R-149 question and it
  would add test contrasts.
- **Draft.** `specs/g3_residual_stem_axis_proposal.md`.
  - **Architecture.** `stem_residual_blocks` B ∈ {0, 1, 2}: basic blocks of width F, kernel
    3, padding 1, no normalization, between the stem convolution and the primary capsules.
    B = 0 is exactly the current CapsProm.
  - **Scope.** E15 only, through a targeted residual screening of the E15 stage-1 lean set,
    patterned on the stride screening v3 (F-221). The admission rule is the median paired
    difference against B = 0 being at least −0.01. E3 is out of scope because its space is
    frozen and has been run.
  - **Consequences.** D3 must carry the blocks into G2a. Equal effort suggests the same axis
    in the E16 CNN space; that is an owner decision.
  - **Inconsistency found.** `specs/model_group_selection_protocol.md` anchors G2a on the
    global G3 lock; `specs/modeling_methodology.md` (R-180) anchors it on the local lock.
- **G2a anchor reconciled (project owner, "sim, resolva a âncora do G2a").** The specs do not
  disagree on a decision. The group protocol was never updated after R-149. The decisions in
  force:
  - R-180 moved the anchor of the primary-setting G2a to the local G3 locks (experiment E4);
  - M-19d (R-261) added a second instance, the matched CNN of the global `recon` CapsProm lock
    (contrast E15-3);
  - D3 (R-263, R-264) is the matching rule for both (`matched_cnn_rule_d3`, "applies to E15-3
    and E4").

  Editorial changes only, with no new decision:
  - `specs/model_group_selection_protocol.md`: G2a row, the secondary G2a contrast, and the
    G2a contract timing. A status note says that R-180, M-18, and M-19 are not yet carried
    through the rest of the body and govern where it conflicts.
  - `specs/modeling_methodology.md`: the roster and tuned-family rows of G2a name both
    instances and mark D3 as decided.
  - The proposal: an E15-only residual axis reaches E15-3 but not E4.
- **Follow-up.** The body of the group protocol still describes the pooled global setting of
  R-149 and says there is no searched CNN group. A full revision against R-180, M-18, and M-19
  is pending.
- **State.** No contract, code, run, or gate changed. The E15 stage-1 screening is untouched.
  No test partition was read.

## R-372 · 2026-11-30 · E16 study contract v2 drafted with the stage-1 sample

- **Request (project owner, "Yes, E16 successor").** The successor of the E16 contract that
  carries the 64-point screening sample, which v1 left to a successor (R-263, R-265).
- **Draft.** `configs/cnn_global_recon_study_v2.yaml`, status `draft_pending_owner_approval`,
  with every gate false, `owner_study_approval` included.
  - **Pin.** It supersedes v1 (`300f8562…`) and pins that hash.
  - **What changes.** The sample is written as the top-level `configurations` block, c00 to
    c63. It is the exact output of `scripts/generate_cnn_global_screening_sample.py` (seed
    2026112301, conditional mapping of R-265), and a test compares the two. The
    `stage_1_screening.sample_generation` line now names the generator.
  - **Execution block.** Host bioserver03, the shared run folder of R-270,
    `outputs/cnn_global_recon_study_v2`, and its own MLflow store. It never runs at the same
    time as an E15 run or any other GPU run.
  - **Pending list.** Brought up to date: the screening release and its analysis, the frozen
    space, and a stage-3 contract with the epoch-floor sensitivity (R-327).
  - **Everything else.** Unchanged from v1, which the tests check: model, space, starting
    trials, stages 2 and 3, inference, and D3.
- **Code.**
  - `ReconStudy.screening_configurations` also reads a top-level `configurations` block, as the
    G3 screening configs do.
  - `ReconStudy.gate` now refuses a study contract whose `owner_study_approval` is not true,
    so a release cannot open a draft. The E15 contract is approved and is not affected. The
    running E15 screening uses the code of `570e904` and is not affected either.
- **Tests.**
  - `tests/test_cnn_global_recon_study_v2.py` (3 tests): only the sample blocks change from
    v1; the sample equals the generator output and every point round-trips in
    `CnnSearchSpace`; the runner reads v2, refuses it while it is a draft, and has no frozen
    space yet.
  - `tests/test_run_global_recon_study.py` adds a test of the approval check.
- **Related proposal (R-371, another session).** The residual-stem proposal would add its
  axis to E15 through a targeted screening of the stage-1 lean set, patterned on screening
  v3. If the owner extends it to E16, the same pattern applies after the E16 screening, so
  this Sobol sample does not depend on that decision.
- **State.** Nothing was sent or run. No gate opened.

## R-373 · 2026-11-30 · E16 study contract v2 approved

- **Decision (project owner, 2026-11-30, "Approve E16 v2").** `configs/cnn_global_recon_study_v2.yaml`
  (R-372) is approved in design. It now has status `design_approved_execution_blocked`,
  approval log R-373, and `owner_study_approval` true. The screening, search, final-fit, and
  test gates stay closed.
- **Effect.** v2 replaces v1 as the E16 study contract. v1 stays in the repository as the
  approved design that v2 supersedes and pins. The E16 stage-1 screening can now get a
  release that pins the v2 hash. It needs the GPU, so it waits until the E15 screening
  ends.
- **State.** Nothing was sent or run.

## R-374 · 2026-11-30 · G0 v2 grid authorized, run, and returned

- **Authorization (project owner, 2026-11-30, "Authorize and start").** The release of R-370
  is `authorized` with `prokaryotic_grid_enabled: true` and no other gate (SHA-256
  `1832da7a7734e7b000bdd780e89f8098ae1991f0c5a5922dbed900192aaa7d29`). Its
  `authorization_source` cites R-372, the next free number when it was written; R-372 and
  R-373 were then taken by the E16 contract, so this entry is R-374. The release is pinned in
  the ledger and is not changed.
- **Start.** The release was copied into `/mnt/data/dprom/g0_local_grid_v2/repo-1ce426f`; its
  hash and the contract's (`065b95c6…`) matched on the host, and no ledger existed. Started
  2026-11-30T23:22:37Z with `setsid nohup`, PID 42872, log `logs/grid.log`, exit code to
  `logs/exit_code`; registered as `g0-local-grid-v2-grid`.
- **Completion.** Exit code 0; ledger last written 2026-11-30T23:24:28Z. 1,080 fold fits,
  `test_partitions_read: false`; the MLflow store passes `PRAGMA integrity_check` with 216
  runs. **Equivalence check passed:** `check_reference` found the 144 trials shared with v1
  (C = 0.01, 0.1, 1, 10 on 36 datasets) reproducing the v1 fold MCCs exactly, so `report`
  computed the locks.
- **Return.** Ledger (`a377224a…`), report (`1c36695e…`), `mlflow.db` (`b24b6646…`), log, and
  exit code hashed on the host into `outputs/grid/return.sha256`, copied to
  `outputs/remote_snapshots/g0_local_grid_v2/`, and all five checked OK. Registry entry
  `completed`.
- **Result (F-225).** The v2 logistic regression locks spread over C; only 2 sit at the new
  edge 0.0001. Gain over the v1 lock: median +0.0011, at most +0.0129, never negative. Best
  member: logistic regression 28, XGBoost 8; it changes on 3 datasets. The XGBoost locks equal
  v1's. F-224's edge was mostly the tolerance rule on a flat curve.
- **Next.** The v2 final-fit release (`final_fits_enabled`): the v2 logistic regression lock
  (seed 42) and the v1 XGBoost lock (ten run seeds), 396 fits, with the owner's
  authorization. Nothing was refitted and no test file was read.

## R-375 · 2026-11-30 · E16 stage-1 screening release drafted

- **Request (project owner, "Yes, draft it").** The screening release of E16 is drafted now,
  so it can start once the E15 screening ends.
- **Draft.** `configs/cnn_global_recon_study_v2_screening_release_v1.yaml`, status
  `draft_pending_owner_authorization`, with every gate false. It pins the E16 contract v2
  (`c1e7dc5e…`, approved in R-373), the E15 contract, and the training contract. It would open
  only `screening_enabled`.
  - **Fits.** c00 to c63 of the v2 sample on the 30 primary recon identities, which makes
    1,920 fits. Each trains on inner folds 1 to 4 and scores fold 0, with seed 42, at most
    50 epochs, and patience 15.
  - **Host.** bioserver03, in the shared run folder of R-270, with
    `expandable_segments` set from the start, as for E15.
  - **Start condition.** The E15 screening has ended and been returned, and no other job
    holds the GPU. The order against the pilot Q v2 worker queued for bioserver03 (R-362)
    is the owner's.
  - **Code.** The authorizing commit is sent only after the E15 process has ended, because
    E15 runs from the same folder with the code of `570e904`. That commit holds the R-372
    loader, which reads the v2 sample and refuses unapproved contracts.
- **Cost.** About 6 to 12 GPU hours, rough. E15 runs at about 32 s per fit, and the layered
  CNN is about 2 to 3 times faster per epoch (R-344, a shared-GPU benchmark).
- **Still missing for the analysis.** A rule A script for the CNN space: its size axes
  (layers, filters, pool, stride, dense units), the two-layer conditional axes, and the
  extension of the frozen ranges to the four starting trials. The E15 script covers only the
  CapsProm space.
- **Test.** `tests/test_cnn_global_recon_study_v2.py` checks the pins and the fit count, and
  that the release opens only its gate.
- **State.** Nothing was sent or run.

## R-376 · 2026-11-30 · Model group selection protocol v2

- **Request (project owner, "revise o protocolo de grupos contra R-180, M-18 e M-19").** The
  group protocol still described the pooled global setting of R-149, the 13 datasets, and
  protocol v5. `specs/modeling_methodology.md` listed it under "Documents that lag behind the
  log". R-232 had already noted that R-163 was complete and that the update could be made.
- **File.** `specs/model_group_selection_protocol_v2.md`.
  - v1 stays in place, because approved contracts cite it by path (G3 screenings, the local
    G3 study, E15, G0, the training contracts). It gains only a pointer to v2.
  - v2 records no new decision. Where it and a log entry disagree, the log entry governs.
- **What v2 carries.**
  - **Settings.**
    - local on 36 datasets (M-11), with inference on the 30 primary datasets in 24 clusters
      (R-181);
    - cluster-out transfer with the local lock reused, no search, and the M-8 training rules
      (R-180 to R-189, R-232);
    - zero-shot (R-185);
    - the global configuration on `recon` (M-18).
  - **Groups.** G2b restored for the global `recon` setting only (M-19). G2a with two
    instances (E4, E15-3).
  - **Selection.** Rule B of M-17 replaces the tie rule. Final-fit A with C as sensitivity
    (R-189). Global pruning rungs span all datasets (M-18c).
  - **Screenings.** Local v1 to v3 with rule A over 36 datasets (R-279); E15 and E16 each
    screen on `recon`.
  - **Contrasts by family.** Primary E3 and E6; secondary E4, E5, and E7; the E15 family
    E15-1 to E15-3; descriptive items apart.
  - **Mapping.** The current contracts. D1, D7, and D8 restated as revised or restored by
    R-180, M-18, and M-19b.
- **Other changes.**
  - `specs/modeling_methodology.md`: the protocol leaves the lag list, and Part 3 points to v2.
  - `docs/CODEBASE_MAP.md`: the model-group pointer.
- **Left open.** M-16, where the Holm families end, is still unconfirmed. v2 states it as
  pending.
- **State.** No contract, code, run, or gate changed.

## R-377 · 2026-12-01 · Draft release for the G0 v2 final fits

- **Request (project owner, 2026-12-01, "Draft the release").** Drafted
  `configs/g0_local_grid_v2_final_release_v1.yaml`, `status: draft`, opening only
  `final_fits_enabled` of the G0 v2 contract (`065b95c6…`).
- **Scope.** Both family locks of all 36 prokaryotic datasets on all training rows: the v2
  logistic regression lock once with seed 42, and the v1 XGBoost lock with the ten run seeds;
  396 fits, strategy A only, no test file. It pins the grid release (`1832da7a…`), the
  returned v2 grid ledger (`a377224a…`), and the v1 reference ledger (`9727dc22…`); the runner
  pins both ledgers in the final plan.
- **Code.** The archive of `1ce426f` already on bioserver04 runs it. Since that commit only
  `recon_global.ReconStudy` changed (R-372); `check_release`, the runner, the contract, and
  the lock are byte-identical, so no new archive is needed.
- **Supersedes.** The v1 final-fit draft (R-365) stays a draft and is never authorized.
- **Test.** `tests/test_g0_local_grid_v2.py` checks the pins, the returned ledger hash when
  present, and that the release opens `final_fits_enabled` alone.
- **State.** No gate opened; nothing was fitted and no test file was read. The run needs the
  owner's authorization.

## R-378 · 2026-12-01 · Pilot R release drafted and authorized

- **Request (project owner, "Redija a release do piloto R").** The training release of pilot R
  is drafted now, so it can start once the bioserver03 GPU is free.
- **Draft.** `configs/modeling_pilot_r_v1_release_v1.yaml`, status `draft`, with
  `training_enabled: false`. It pins the pilot R contract (`cf67759f…`, design approved in
  R-338 and R-340) and would open only its training gate, which `check_pilot_release`
  checks.
  - **Fits.** 45 units (3 datasets x 5 arms x 3 seeds), 225 inner-fold fits, in plan order,
    one at a time.
  - **Host.** bioserver03 on CUDA, in `/mnt/nupeb/dprom/modeling_pilot_r_v1/repo-<commit>`,
    with the `capsprom-py313-torch2130-cu126` environment of pilot Q v2 and
    `CUBLAS_WORKSPACE_CONFIG=:4096:8`. The output and the MLflow store stay in the run tree.
  - **Data.** Only the contract-v2 training file and fold manifest of each of the three
    datasets, with the hashes of the materialization record (`materialized_inputs` checks
    them before the plan is written). For CNNProm E. coli, training-partition rows only.
  - **Start condition.** E15 has ended and been returned, and no other job holds the GPU.
    The bioserver03 worker of pilot Q v2 (R-362) and the E16 screening (R-375, draft) wait
    for the same GPU. The contract forbids sharing it with pilot Q, so the owner sets the
    order of the three when authorizing.
- **Cost.** About 3 to 6 GPU hours, rough (contract estimate).
- **After return.** `decide` applies the fixed promotion rule, and `diagnose` rescores the
  R0 and R2 validation rows as given and as their RC. Both read only validation folds.
- **Test.** `tests/test_modeling_pilot_r_v1.py` checks the contract hash, the host, the fit
  count, the dataset order, and that the release opens only `training_enabled`.
- **Authorization (project owner, 2026-12-01, "Autorizo a release do piloto R").** The
  release was set to `authorized` with `training_enabled: true` before its first commit.
- **GPU at 08:36 UTC.** The E15 process (pid 193749) has ended, and the bioserver03 GPU is
  idle. The order of pilot R and the queued pilot Q v2 worker is still the owner's.
- **State.** Nothing was sent or run; no test partition was read.

## R-379 · 2026-12-01 · Decision M-16: where the Holm families end

- **Decision (project owner, 2026-12-01).** Two questions, each answered with the recommended
  option. No test result exists for any contrast below, and no model output informed the
  choice.
  - **Ablations and candidates.** "Outside, always." E8, E9, and E10 stay outside every Holm
    family. So does the contrast of a promoted candidate variant against G3, even though the
    candidate gets its own G3-sized study. Each is reported as an effect with its
    cluster-bootstrap CI and read with the robustness criterion of R-183. None carries a
    confirmatory p-value. This matches the promotion rule of pilots Q and R.
  - **Members of the secondary family.** "E4, E5-G0, E7":
    - E4: local G3 against its G2a;
    - E5: local G3 against the best G0 member;
    - E7: zero-shot G3 against zero-shot G1 on the `recon` test.

    The G3-against-reference part of E5 stays descriptive, because the reference is a
    descriptive arm (M-12).
- **Families in force.** Each at α = 0.05:
  - primary: E3 and E6;
  - secondary: E4, E5-G0, and E7;
  - E15: E15-1 to E15-3, set by the E15 contract (M-18e).

  No contrast enters a family after any test result exists.
- **Options not taken.** A promoted candidate joining the secondary family, which would make
  the family size depend on the pilot outcome; a one-contrast family of its own, which would
  amount to one more uncorrected test; E7 as descriptive; G3 against the reference as
  confirmatory.
- **Changes.**
  - `specs/modeling_methodology.md`: the M-16 row, the candidate-variant rule, and the
    inference paragraph of Part 4.
  - `specs/model_group_selection_protocol_v2.md`: the contrasts table and the Holm rules.
- **State.** No contract, code, run, or gate changed.

## R-380 · 2026-12-01 · G0 v2 final-fit release authorized

- **Authorization (project owner, 2026-12-01, "Authorize and start").** The release of R-377,
  `configs/g0_local_grid_v2_final_release_v1.yaml`, is `authorized` with
  `final_fits_enabled: true` and no other gate (SHA-256
  `84114924f3e0bdb5428c01b34ab1566dbb153f9c0372e7d5d91c2abb4d150b11`).
- **Run.** 396 final fits on bioserver04 from the `1ce426f` archive; the start, completion, and
  return are recorded in the next G0 entry and in `manifests/remote_jobs.json`
  (`g0-local-grid-v2-final`).
- **State.** The v1 final-fit release (R-365) stays a draft. No test file is on the host or read.

## R-381 · 2026-12-01 · E15 screening returned; pilot R launched on bioserver03

- **Order (project owner, 2026-12-01, "Piloto R primeiro").** Pilot R takes the bioserver03
  GPU before the queued pilot Q v2 worker (R-362). The E16 screening release (R-375) is
  still a draft.
- **E15 end.** The screening process (pid 193749) ended at 2026-12-01T08:04:32Z with exit
  code 0, and the plan shows 1,920 of 1,920 jobs completed. Following its release, `plan.json`
  (`bb1aa87e…`) and `mlflow.db` (`c643335e…`) were copied to
  `outputs/remote_snapshots/capsprom_global_recon_study_v1/`. Both hashes match the host;
  the store passes `PRAGMA integrity_check` and holds 1,920 runs. Checkpoints stay on the
  host. The registry entry is now `completed`. The rule A readout (R-369) has not run yet.
- **Pilot R transfer.** An LF `git archive` of `999aa5b` (the commit that authorizes the
  release), plus the three contract-v2 training files and fold manifests, went to
  `/mnt/nupeb/dprom/modeling_pilot_r_v1/repo-999aa5b`. All 1,026 files were checked against
  `SHA256SUMS` on the host. On the host, the release hashes to `d9b945d2…` and the contract to
  `cf67759f…`. No test file and no acquired RegulonDB file was sent.
- **Prepare.** `run_modeling_pilot_r.py prepare` checked the pins, the lock trials, the arm
  sizes, and the materialized files. It wrote a plan of 45 units (`plan_state.json`
  `956ce3dd…`). `check_pilot_release` accepted the release.
- **Launch.** At 08:50:32Z, with the GPU empty, the run started through `setsid nohup`:
  - launcher `run.sh`, PID 231609;
  - environment `capsprom-py313-torch2130-cu126`, with `CUBLAS_WORKSPACE_CONFIG=:4096:8`;
  - log `logs/run.log`;
  - an atomic exit-code file, `logs/exit_code`.

  At 08:52Z, the first unit (C. pneumoniae, R0, s42) had 5 of 5 folds completed, and the
  log had no error.
- **Registry.** The entry `modeling-pilot-r-v1` was added to `manifests/remote_jobs.json`.
- **State.** Training of pilot R has started. Only validation folds of train(D) are scored,
  and no test partition is read. The pilot Q v2 bioserver03 worker waits for pilot R to end.

## R-382 · 2026-12-01 · Rule A analysis script for the E16 CNN screening

- **What.** `scripts/analyze_e16_screening_rule_a.py` reads the returned plan of the E16
  stage-1 screening (R-375, not yet run) and proposes the frozen CNN space, as
  `stage_1_screening.analysis` of `configs/cnn_global_recon_study_v2.yaml` asks. It reads no
  test partition and refuses a plan whose identity is not that screening's.
- **Score, E and E_lean.** As for E15 (R-369): the cluster-weighted fold-0 score of the 30
  primary datasets, with no score for a configuration that failed anywhere. Steps 2 and 3 are
  now one function, `lean_sets`, in `scripts/analyze_g3_screening_rule_a.py`, and G3's
  `rule_a` calls it. Its arithmetic is unchanged, and the G3 and E15 tests pass as before.
- **Step 4 on the CNN space.** The size axes (`layers`, `filters`, `pool`, `stride`,
  `dense_units`) are read from E_lean, and the other axes (`kernel`, `learning_rate`,
  `batch_size`) from E, as in `space.size_axes` and `space.other_axes` of the contract.
  - Per-layer axes are shared by both layers in `CnnSearchSpace`, so a range pools every
    layer of every member.
  - Filters, dense units, and learning rate become [low, high]. Kernel becomes the odd grid
    values between the lowest and highest used.
  - Layers, pool, stride, and batch size become the set of values used. Pool 0 means no
    pooling, so pool is not read as an ordered range.

  These are reading choices made in this script, not written in M-17 or M-19c; the owner
  sees them with the proposed space.
- **Starting-trial extension.** Every field is then widened to include every value of the
  four starting trials (`starting_trials.frozen_space_rule`). The proposed space is the
  extended one, in the field form of `CnnSearchSpace`. The report also gives:
  - the rule-A space before the extension;
  - which starting trials lie outside it, and on which axes;
  - the fields the extension widened.
- **Checks in the report.** Every lean member and every starting trial must round-trip
  through the proposed space. A decode check maps 4,096 scrambled Sobol points (seed
  2026120101) through the conditional mapping and counts failures, because narrowed kernel,
  pool, or stride sets can leave a two-layer configuration with no valid option. The report
  also adds the median score by axis value and each dataset's best fold-0 configuration.
- **Tests.** `tests/test_analyze_e16_screening_rule_a.py` (5 tests); `make check` passes
  (938 passed, 1 skipped).
- **State.** The E15 plan has returned (R-381), and its readout (R-369 script) has not run.
  The E16 screening release is still a draft, and the GPU is held by pilot R (R-381).

## R-383 · 2026-12-01 · E15 stage-1 rule A readout

- **Input.** The returned plan `outputs/remote_snapshots/capsprom_global_recon_study_v1/screening/plan.json`
  (`bb1aa87e…`, as in R-381), plan identity `d4ac2d3113a0187e`, study contract `73ae6aa1…`.
  All 1,920 jobs completed; no configuration failed; all 64 have a score.
- **Run.** `python -m scripts.analyze_e15_screening_rule_a` (R-369), unchanged. The report is
  `outputs/e15_rule_a_readout/report.json` (`35b417c4…`), local and not committed.
- **Scores.** The score is the cluster-weighted fold-0 inner MCC.
  - Best: `s47`, 0.7428 (1,116,052 parameters).
  - Median of the 64: 0.7104. Lowest: `s35`, 0.5279.
  - Gaps to the best: `s20` 0.0024; `s23` 0.01009; `s19` 0.01214; `s31` 0.0125; `s13` 0.01347.
- **Rule A as written.**
  - E holds `s20` and `s47`. `s23` misses δ = 0.01 by 0.00009.
  - E has fewer than 8 members, so E_lean is all of E (step 3).
  - Proposed frozen space (field form):
    - convolution filters [224, 480]; convolution kernel [13];
    - primary channels [12, 28]; primary dims 8 to 11; primary kernels [7, 9, 11];
    - primary stride [1];
    - routing iterations [2, 4]; routing gradient modes both;
    - learning rate [5.345e-4, 7.654e-4]; batch size [32].
  - Fixed axes: batch size, convolution kernel, primary stride.
- **Reference.** `configs/capsprom_basic_canonical_gpu_execution_v4.yaml` lies outside on six
  axes (convolution kernel, primary channels, primary stride, routing iterations, learning
  rate, batch size), so it is not trial 0 (R-369 rule).
- **Observations for the owner, descriptive only.**
  - The space is spanned by two points, so most axes are fixed or narrow. Rule A did not
    foresee an E this small; the minimum of 8 applies to E_lean, not to E.
  - The lean member `s20` (713,664) is smaller than the reference (869,888).
  - Per-dataset winners are spread over 15 configurations. `s35`, last on the weighted
    score, is the best fold-0 configuration on 5 of 30 datasets.
  - These are single-seed fold-0 scores.
- **Not done.** No successor contract is written. Step 5 of rule A says the owner approves the
  space. The residual stem-axis proposal of R-371 (another session) is still open, and it
  bears on the same space.

## R-384 · 2026-12-01 · Pilot Q v2: homegpu01 went down; worker restarted

- **Stop.** homegpu01 went down after 01:08:23 UTC, during fold 4 of
  `ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1--Q2--s44`. The worker left no
  exit-code file. The coordinator kept running; the lease expired after its 30-minute TTL.
- **State at the stop.** 254 of 270 fold jobs completed (Chlamydophila 90, E. coli 90,
  P. putida 74), no failed job. The 16 pending jobs are all in the block (P. putida, seed 44).
  That block has completed jobs, so by the paired-block rule it stays on homegpu01 and does
  not move to bioserver03.
- **E15.** The E15 stage-1 screening ended with exit code 0 before the restart; the
  bioserver03 GPU was idle. No bioserver03 worker was started: no claimable unit remains for it.
- **Restart.** After the owner turned the host on and opened WSL, the worker was relaunched
  at 09:15 UTC with the same command (`modeling-pilot-q-v2-worker-homegpu01-2`, PID 1124,
  log `jobs/modeling-pilot-q-v2-2.log`). Lease `10f4c571…` reruns fold 4 of Q2 s44.
- **Operations note.** The WSL sshd does not start with Windows; WSL must be opened on
  homegpu01 before the coordinator gate or SSH can reach it.

## R-385 · 2026-12-01 · G0 v2 final fits run and returned

- **Start.** The authorized release of R-380 (`84114924…`) was copied into
  `/mnt/data/dprom/g0_local_grid_v2/repo-1ce426f`; on the host its hash, the contract's
  (`065b95c6…`), the v2 grid ledger's (`a377224a…`), and the v1 reference ledger's
  (`9727dc22…`) matched, no final plan existed, and no other training job ran. Started
  2026-12-01T08:49:10Z with `setsid nohup`, PID 44250, log `logs/final.log`; registered as
  `g0-local-grid-v2-final`.
- **Completion.** The process stopped; `final/plan.json` was last written 08:50:39Z with
  396 of 396 jobs completed, each with its own model hash, `test_partitions_read: false`, and
  both ledger hashes pinned. The log has no traceback. The MLflow store passes
  `PRAGMA integrity_check` with 612 runs (216 grid, 396 final).
- **Launcher defect.** The wrapper's `$?` was expanded by the local shell, so
  `logs/final_exit_code` reads 0 whatever the exit; completion was judged by the plan, the log,
  and the stopped process instead. Later launches quote the exit status for the remote shell.
- **Cost.** Fit wall time 2.9 s for the 36 logistic regression fits and 40.5 s for the 360
  XGBoost fits (320.6 s CPU at 8 threads); about 90 s in all.
- **Locks used.** As in F-225: logistic regression C = 0.0001: 2, 0.001: 5, 0.01: 10, 0.1: 8,
  1: 5, 10: 6; XGBoost from v1; best member logistic regression 28, XGBoost 8.
- **Return.** Plan (`103c3bba…`), `mlflow.db` (`12cf57a1…`), log, and exit-code file hashed on
  the host into `outputs/final/return.sha256`, copied to
  `outputs/remote_snapshots/g0_local_grid_v2/`, and all four checked OK. The returned
  `mlflow.db` replaces the grid copy of R-374, whose runs it contains. The 396 models stay on
  the host for the test step.
- **Next.** G0 test scoring belongs with the G1 and G3 test step under its own
  `test_evaluation_enabled` release. No test file was read.

## R-386 · 2026-12-01 · E15 targeted stride screening drafted

- **Decision (project owner, 2026-12-01, "B: targeted screening").** The owner saw the rule A
  readout (R-383) and four routes:
  - A: approve the space as written;
  - B: a targeted screening of the lean set, on the pattern of G3 screening v3;
  - C: adopt the approved G3 space;
  - D: change δ or the size rule.

  The owner chose B. The decision is taken with the E15 stage-1 scores known. The readout
  rule is fixed in the contract before any score of the new screening exists.
- **Contract.** `configs/capsprom_global_recon_stride_screening_v1.yaml`, status
  `draft_pending_owner_approval`, with every gate false.
  - **Configurations.** s20 and s47 with primary stride 1, 2, and 3, every other axis
    unchanged. That gives 6 configurations on fold 0 of the 30 primary recon datasets, 180
    fits, about 2 h of GPU (rough).
  - **Controls.** The stride-1 entries are reruns, compared with the pinned E15 stage-1 plan
    (`bb1aa87e…`).
  - **Readout rule.** Stride s joins if the cluster-weighted median of its 60 paired
    differences against stride 1 is at least −0.01. Each pair is weighted by its dataset's E15
    weight divided by 2.
  - **Difference from G3 v3.** G3 v3 used the unweighted median, because the G3 score was a
    median. The weighting here follows the E15 objective. The unweighted median and the
    per-member change in trial score are reported but not used to choose.
  - **Other axes.** They keep the rule A ranges of R-383.
- **Scope.** The residual stem axis (R-371) is not included. It needs its own owner
  decisions and new model code, and it remains an open proposal.
- **Code.** `ReconStudy.screening_configurations` now reads a contract's own top-level
  `configurations` block first, for any model. Without that block, E15 still reads its
  inherited sample, and E16 v2 is unchanged. Fit arithmetic is unchanged, so the runner
  contract version stays 7.
- **Tests.** `tests/test_capsprom_global_recon_stride_screening_v1.py` checks:
  - the pins, with the stage-1 plan skipped when it is absent;
  - that each configuration is its base with only the stride changed, with the parameter
    counts;
  - that the contract loads as E15 with the same datasets and weights;
  - that the gate refuses it while it is unapproved.

  `make check` passes (941 passed, 1 skipped).
- **State.** Nothing was run or sent. The GPU queue on bioserver03 is pilot R (running), then
  the pilot Q v2 worker, the E16 screening, and this screening; the owner sets the order.

## R-387 · 2026-12-01 · E15 targeted stride screening approved

- **Approval (project owner, 2026-12-01, "Approve it").** The owner approved the contract
  drafted in R-386 as written, including the cluster-weighted median readout.
- **Contract.** `configs/capsprom_global_recon_stride_screening_v1.yaml` now has status
  `design_approved_execution_blocked`, `owner_study_approval: true`, and sha256
  `ebd92c93…` (LF). Nothing else changed: the configurations, the readout rule, and the
  pins are unchanged. The screening and search gates stay false.
- **Tests.** The contract test now checks that the gate is closed without a release.
  `make check` passes (941 passed, 1 skipped).
- **State.** Nothing was run or sent. Still pending:
  - a bounded release for bioserver03, with the GPU order decided by the owner;
  - the readout script.

## R-388 · 2026-12-01 · Pilot Q v2: all 270 fold jobs returned

- **Completion.** The last unit, `ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1--Q3m--s44`,
  closed at 09:34:23 UTC. All 270 fold jobs are completed (90 per dataset); none failed.
- **Worker.** `modeling-pilot-q-v2-worker-homegpu01-2` (R-384) found no claimable unit and
  exited with code 0. All 9 paired blocks ran on homegpu01; the bioserver03 worker was never
  started.
- **State.** `plan_state.json` on the coordinator: SHA-256 `85a1e788cefef3b91472395075a334a64b199830e79677c9f050bbefcf03bd8f`.
  The campaign status is still `open`.
- **Next.** Close the campaign, copy `plan_state.json` to the workstation (release retention
  rule), run the pilot `decide` step, and remove the homegpu01 worker copies unless the owner
  decides otherwise.

## R-389 · 2026-12-01 · E15 stride screening release drafted

- **Request (project owner, 2026-12-01, "Yes, draft it").**
- **Release.** `configs/capsprom_global_recon_stride_screening_v1_release_v1.yaml`, status
  `draft_pending_owner_authorization`, every gate false. Once authorized, it opens only
  `screening_enabled` of the approved contract (`ebd92c93…`, R-387).
  - **Scope.** 180 fits: s20 and s47 at stride 1, 2, and 3, on the 30 primary `recon`
    datasets. Each fit trains on inner folds 1 to 4 and scores fold 0, with seed 42 and the
    full epoch rule. No test file is opened.
  - **Where.** bioserver03, in the shared run folder of R-270, with `expandable_segments`
    set from the start.
  - **Code.** The authorizing tree goes to the run folder only while no process runs from
    that folder. The E15 code of `570e904` there lacks the loader change of R-386.
  - **Start condition.** The GPU must be free. The order against the E16 screening (R-375) is
    the owner's. The bioserver03 pilot Q v2 worker is no longer needed: pilot Q v2 finished on
    homegpu01 (R-388). Pilot R (R-381) still holds the GPU.
  - **Estimate.** About 2 h, rough.
- **Tests.** A test checks that the release pins the contract hash and opens one gate, and
  that the gate refuses the draft. `make check` passes (942 passed, 1 skipped).
- **State.** Nothing was run or sent. The readout script is still to be written.

## R-390 · 2026-12-01 · Pilot Q v2: campaign paused, plan returned, decide run

- **Campaign.** `set-status modeling-pilot-q-v2 paused` on the coordinator (the protocol has
  no closed status; paused stops new claims). Nothing was pending.
- **Plan.** `plan_state.json` copied to `outputs/remote_snapshots/modeling_pilot_q_v2/`
  (local, not committed); SHA-256 `85a1e788…` matches the coordinator copy (R-388). All 270
  fold jobs ran on homegpu01 (GTX 1080, torch 2.13.0+cu126).
- **Decide.** `capsprom.modeling_pilot.decide` with `configs/modeling_pilot_q_v2.yaml`
  (`5aea466f…`), unchanged rule (delta 0.01, two datasets at or above, none below −delta).
  Report `outputs/modeling_pilot_q_v2_decide/report.json` (`0bdae8c1…`), local.
- **Promotion.** No arm promoted. Median paired difference against Q0 (Chlamydophila,
  E. coli, P. putida):
  - Q1: −0.0074, −0.3661, −0.3200.
  - Q2: −0.0439, −0.0246, −0.0056.
  - Q3: −0.0343, −0.0268, −0.0074.
  - Q4: −0.0367, −0.0582, −0.0079.
- **Readings only.** Q3m − Q3: −0.0147, −0.0005, −0.0092. Q3 − Q1: −0.0171, +0.3339,
  +0.3126. Q3 − Q2: 0.0000, −0.0021, +0.0006.
- **Observations, descriptive only.**
  - Q1 (self-attention routing over the lock primary capsules) nearly fails to learn on
    E. coli (seed means 0.31 to 0.47) and P. putida (0.00 to 0.08); Q3, which adds the
    separable primary capsules, does not show this.
  - On Chlamydophila the arm means of Q2, Q3, and Q4 exceed Q0, but Q0 seed 42 is low
    (0.641), so the paired medians are negative.
  - Q2 and Q3 reach the lock within 0.01 to 0.04 MCC with about 40 to 45% of its parameters
    (M-17 parsimony is not a promotion criterion in this rule).
- **Consequence.** Under the contract, failed arms are reported as exploratory nulls and not
  expanded. The homegpu01 worker copies (snapshot and output) are still in place, pending
  the owner's decision on removal (release retention rule).

## R-391 · 2026-12-01 · Pilot Q v2: homegpu01 worker copies archived and removed

- **Owner decision.** Remove the homegpu01 worker copies and keep what is needed on
  bioserver03 or bioserver04. bioserver03 was used: it already holds the campaign and is
  authorized for the E. coli training rows (R-152, R-172); bioserver04 is not.
- **Comparison.** The 1,080 files under the worker's `out/units` were compared by SHA-256
  with the coordinator's `out/units` (1,079 files): no hash differs, and one file exists only
  on homegpu01, `best.pt` of P. putida Q2 seed 44 fold 4. It was written by the attempt
  interrupted at 01:08 UTC (R-384); the rerun left it in place, and the worker returns only
  files that changed during the lease, so it never reached the coordinator.
- **Archive.** To `/mnt/nupeb/dprom/modeling_pilot_q_v2/homegpu01_worker_archive/` on
  bioserver03: that `best.pt` (`c2cd67f2…`), the worker's local `mlflow.db` (`9a0f72e2…`) and
  masked `plan_state.json` (`0867fb68…`), and the two worker logs and the exit-code file.
  All six SHA-256 values match the source.
- **Removal.** `~/capsprom_worker/modeling-pilot-q-v2` (snapshot with training rows, outputs,
  checkpoints; 4.3 GB) was deleted from homegpu01. Kept there: `jobs/` (logs only) and the
  self-test `synthetic-check-1`.
- **Protocol finding (open).** A file left by an interrupted lease and not rewritten by the
  rerun is not returned. A later fix could return every file of a job's folder, not only
  the changed ones.

## R-392 · 2026-12-01 · bioserver03 GPU order after pilot R

- **Order (project owner, 2026-12-01, "Stride screening first").** After pilot R (R-381),
  the bioserver03 RTX 3060 runs the E15 targeted stride screening (release draft R-389)
  first, then the E16 stage-1 screening (release draft R-375). The pilot Q v2 bioserver03
  worker is no longer in the queue: pilot Q v2 finished on homegpu01 (R-388).
- **Pilot R at 09:54Z** (read-only check): launcher PID 231609 alive after 1 h 03 min; no
  exit code yet; 174 of 225 fold jobs completed, 51 pending; GPU at 96 %.
- **State.** Neither release is authorized. Each needs the owner's authorization, and code is
  sent to the run folder only once pilot R has ended and the GPU is free.

## R-393 · 2026-12-01 · Distributed worker returns every file of the folders a job wrote

- **Cause (R-391).** The trainer resumes an interrupted fold from its `state.json` and latest
  checkpoint; `best.pt` is rewritten only when validation improves. The rerun of P. putida
  Q2 seed 44 fold 4 did not improve on the interrupted attempt's best epoch, so its
  `best.pt` was the job's real best checkpoint but was unchanged, and the worker returned
  only changed files.
- **Fix.** `capsprom.distributed.worker.returned_files` returns the changed files plus every
  other file in the folders the job wrote to. Test
  `test_a_rerun_returns_the_unchanged_files_left_in_its_job_folder`;
  `specs/distributed_execution.md` step 3 updated. `make check`: 943 passed, 1 skipped.
- **Not changed.** The pilot Q v2 results: that `best.pt` is kept in the bioserver03
  archive (R-391), not copied into the coordinator output. The fix reaches the coordinator
  and workers with the next campaign snapshot.

## R-394 · 2026-12-01 · E15 stride screening authorized and launched on bioserver03

- **Numbering.** The release and commit `d1d1a9c` cite R-393, the next free number when they
  were written; another session took R-393 at the same time. The release is authorized and on
  the host, so it is not edited; this entry is its authorization record.

- **Authorization (project owner, 2026-12-01, "Authorize and run").** The release
  `configs/capsprom_global_recon_stride_screening_v1_release_v1.yaml` is `authorized`, with
  `screening_enabled: true` and every other gate false. It was committed as `d1d1a9c`; the
  release sha256 is `1ffd0077…` (LF), and the contract it opens is `ebd92c93…` (R-387).
- **Start condition.** Pilot R (R-381) wrote exit code 0, and at 10:33:49Z no process held the
  GPU. This follows the owner order of R-392.
- **Transfer.** An LF `git archive` of `d1d1a9c` (tar `10d10a48…`) went to
  `/mnt/nupeb/dprom/capsprom_global_recon_v1`. All 1,025 files were verified by SHA-256 after
  extraction, and the list is kept in `logs/code_d1d1a9c.sha256`. No data was sent.
- **Precheck.** On the host:
  - every training file and fold manifest of the 30 primary identities matched the
    materialization record (R-270);
  - the contract and release hashes matched;
  - `ReconStudy.gate` accepted the release;
  - 6 configurations were read from the contract.
- **Launch.** About 10:34Z, through `nohup setsid ./run_e15_stride_screening.sh`:
  - launcher PID 236468;
  - `expandable_segments` set;
  - log `logs/e15_stride_screening.log`;
  - an atomic exit-code file, `logs/e15_stride_screening_exit_code`.

  At 10:35:16Z, 1 of 180 fits had completed, the log held no error, and the GPU was at 46 %.
- **Registry.** The entry `capsprom-global-recon-stride-screening-v1` (running) was added to
  `manifests/remote_jobs.json`. The pilot R entry belongs to its own session and was not
  changed.
- **State.** Only fold 0 of the inner folds is scored, and no test partition is read. The
  E16 screening (R-375) waits for this run to end. The readout script is still to be written.

## R-395 · 2026-12-01 · Readout script for the E15 stride screening

- **What.** `scripts/analyze_e15_stride_screening.py` applies the readout that
  `configs/capsprom_global_recon_stride_screening_v1.yaml` fixed before any of its scores
  existed (R-386, R-387). The screening is running (R-394), and the script has not read its
  plan.
- **Checks.**
  - The stage-1 plan must hash to the contract pin (`bb1aa87e…`).
  - The stride plan identity must be that of the contract's 6 configurations on the 30
    primary datasets, fold 0.
  - A job without a score stops the readout, as in G3 v3.
- **Readout.**
  - The 60 stride-1 controls are compared with stage 1. The contrasts use this run's
    controls.
  - For stride 2 and 3, it computes the weighted median of the 60 paired differences.
    Each pair weighs its dataset's E15 cluster weight divided by 2. The weighted median is
    the smallest d at which the cumulative weight reaches 0.5.
  - A stride joins at −0.01 or above.
  - The unweighted median, the change in trial score per base, the counts, and a sign test
    are reported but not used to choose.
- **Proposed space.** The R-383 rule A space, recomputed from the stage-1 plan, with
  `primary_strides` set by the readout. The report also checks the reference configuration
  against that space.
- **Reuse.** `mcc_table` and `sign_test` come from the G3 v3 readout, and `inside` and the
  rule A readout from the E15 script (R-369), all unchanged.
- **Tests.** `tests/test_analyze_e15_stride_screening.py` (3 tests; the two that use data
  skip when the local stage-1 plan is absent). `make check` passes (946 passed, 1 skipped).

## R-396 · 2026-12-01 · E8 driver rechecked and its training release drafted

- **Request (project owner, 2026-12-01, "Avance com E8").** Motivation from the owner: in pilot Q,
  Q1 (self-attention routing over the lock's primary capsules) barely learned on E. coli and
  P. putida, which points at routing as the most sensitive part of the capsule block. E8 measures
  how much dynamic routing contributes at the lock.
- **Contract text.** The header and `pending` block of `configs/capsprom_g3_routing_ablation_v1.yaml`
  still say "no driver, no test", although R-339 records both. The contract is immutable after
  approval, so the text stays as it is; this entry and R-339 are the record.
- **Driver recheck.** `tests/test_g3_routing_ablation.py` passes on the current tree (10 passed).
  The contract pins (study, lock record, stage-3 contract and plan state `2a2c588c…`, training
  contract) all match; the contract hashes to `da1df524…`. Locally the driver needs the search
  ledgers, which stay on the host, so `report` runs there.
- **Release draft.** `configs/capsprom_g3_routing_ablation_v1_release_v1.yaml`: opens only
  `training_enabled` for `check`, `epochs`, and `final` (at most 2,163 fits) on bioserver03, run
  folder `/mnt/nupeb/dprom/capsprom_g3_routing_ablation_v1`, data, ledgers, and the stage-3 plan
  state copied on the host from the G3 search run folder. Status `draft_awaiting_owner_approval`,
  gate false. `check_release` refuses the draft and accepts a copy with the gate set to true.
- **GPU.** At 11:01Z the E15 stride screening (R-394) held the bioserver03 GPU with 54 of 180 fits
  completed; E8 starts only after it ends.
- **State.** Nothing trained; no gate, lock, dataset, or partition changed.
- **Release approval (project owner, 2026-12-01, "Aprovar o release").** The release is
  authorized as drafted: status `authorized`, `training_enabled` true, `test_evaluation_enabled`
  false. It starts on bioserver03 after the E15 stride screening ends.

## R-397 · 2026-12-01 · Pilot Q v2: why Q1 fails (diagnostic, no training)

- **Request (project owner, 2026-12-01, "A, depois B").** Option A: find why Q1 failed before
  any new pilot; option B (a corrected-routing pilot) follows.
- **Sources (read only).** The 270 fold `state.json` files under
  `/mnt/nupeb/dprom/modeling_pilot_q_v2/out/units` on bioserver03 (per-epoch validation capsule
  norms and training loss); six fold-0 `best.pt` files (P. putida Q1/Q3 s42, E. coli Q1/Q3 s42,
  Chlamydophila Q1 s42/s43) copied to a local scratch folder and run on 256 random one-hot
  windows only. No training row, validation row, or test file was read; nothing was trained.
- **Primary capsules.** N = positions x `primary_channels` at the lock: Chlamydophila 767,
  E. coli 1,764, P. putida 1,449; 416 to 2,457 (median 854) over the 36 locks. Q4 has 36 to 56.
  The reference code was written for about 16 (MNIST).
- **Fold histories (medians of 15 folds).** In P. putida Q1, the mean norm of class capsule 0 is
  0.9999 at epoch 1 and at the best epoch, MCC 0, and the last training loss 0.138 (Q3 0.043,
  Q0 0.005). In E. coli Q1 the last training loss is 0.089 (Q3 0.003). Q1 underfits the
  training rows: an optimization failure, not a capacity limit.
- **Initialization.** On random windows every arm starts with class norms near 0.001 and
  couplings of exactly 1/2, so the saturation develops during training.
- **Trained checkpoints.** P. putida Q1: mean vote norm 0.060 (Q3 0.006), median pre-squash
  norm `||s_0||` 140.6 (Q3 1.9), class-0 norm 0.9999 for every window. The squash gradient falls
  as `1/||s||^2`, so capsule 0 cannot leave saturation. `s_j = sum_i c_ji u_j|i` sums about
  1,450 votes with no normalization, so a tenfold growth of the votes is enough.
- **Routing is inactive.** In every checkpoint except P. putida Q1 the median logit difference
  between the two classes is 0.00 to 0.03 and no coupling exceeds 0.99: the agreement
  `u . sum_k u / 4` stays near zero with vote norms near 0.006, so self-attention routing acts as
  uniform routing (1/2 per class). This agrees with Q3 - Q2 near 0 (R-390).
- **Reading, descriptive only.** Q1 fails through an unbounded vote sum over many primary
  capsules, not through the attention itself; in Q3 the attention does no routing. Limits: one
  fold per unit, synthetic input, six checkpoints.
- **Consequence.** A corrected pilot must bound the sum (scale by N) and give the attention a
  logit scale that can move the couplings; E8 (R-339, R-396) gives the matching reading for
  uniform routing at the lock. No contract, gate, or result changed.
- **Staging and launch (2026-12-01, owner: "Esperar o bioserver03").** Run folder
  `/mnt/nupeb/dprom/capsprom_g3_routing_ablation_v1` (R-245).
  - Code `0bf489c`, LF git archive, 1,028 files verified by SHA-256.
  - The 72 contract-v2 training files and fold manifests, the 36 search ledgers, and the
    stage-3 plan state (`2a2c588c…`) were copied on the host from the G3 search run folder and
    verified. `report` on the host accepted them, with the ledgers checked against the lock
    record. No test file and no data from the workstation.
  - `run_e8.sh` (`a1a70f2e…`), detached at 11:05:53Z, PID 239270. It waits for the E15
    screening exit code to be 0 and for the GPU to be idle, then runs `check`, `epochs`, and
    `final` in the stage-3 conda env, stopping at the first nonzero exit. It writes
    `logs/exit_code` atomically; 90 means E15 failed and E8 did not start.
  - Registered in `manifests/remote_jobs.json` as `capsprom-g3-routing-ablation-v1`.

## R-398 · 2026-12-01 · Pilot S (corrected Efficient-CapsNet routing) approved and drafted

- **Decision (project owner, 2026-12-01, "Aprovo, datasets do P").** The design proposed in chat
  after R-397: three arms at the G3 lock on the three pilot-P datasets, Q0 read from pilot Q v2
  rather than rerun, and the promotion rule of pilot Q.
  - **S1** `capsprom_effcaps_mean`: Q3 with the vote sum scaled by `J / N`.
  - **S2** `capsprom_effcaps_pool`: Q3 with attention pooling (softmax over input capsules).
  - **S2L** `capsprom_effcaps_routing_pool`: the pooling of S2 on the lock's primary capsules.
- **Code.** `src/capsprom/models/capsprom_efficient.py`: `SelfAttentionRoutingCapsules` takes an
  `aggregation` (`reference`, `mean`, `pool`); Q1 to Q4 keep `reference`. The three names join
  `EFFICIENT_MODELS`, so the engine registers them. `src/capsprom/modeling_pilot_q.py`: arms S1,
  S2, S2L; a contract names either the pilot Q arms or the pilot S arms; `with_anchor` adds the Q0
  units of the pinned anchor plan after checking datasets, locks, training files, seeds, and
  folds. `scripts/run_modeling_pilot_q.py decide` applies it.
- **Contract.** `configs/modeling_pilot_s_v1.yaml`, status
  `draft_design_approved_execution_blocked`, every gate false; precedent pilot Q v2
  (`5aea466f…`); anchor plan `outputs/remote_snapshots/modeling_pilot_q_v2/plan_state.json`
  (`85a1e788…`); 135 fits; homegpu01 only, as the Q0 jobs.
- **Spec.** `specs/modeling_methodology.md`: roster row, Part 2 "Corrected Efficient-CapsNet
  routing", Part 4 "Modeling pilot S".
- **Tests.** `tests/test_capsprom_efficient.py` (the mean and pooled formulas, the bound of the
  pooled sum at N = 1,500, primary capsules shared with Q1 and Q3; the parametrized tests now
  cover the new names) and `tests/test_modeling_pilot_s_v1.py` (science shared with pilot Q v2,
  arm models, anchor merge and refusals). `make check`: 969 passed, 1 skipped.
- **State.** Nothing trained or sent. Pending: the plan and campaign on bioserver03 and an
  owner-authorized release that records the anchor-equivalence diff.

## R-399 · 2026-12-01 · Pilot S plan prepared; release drafted

- **Request (project owner, 2026-12-01, "Prepare o plano e redija o release do piloto S").**
- **Snapshot.** `/mnt/nupeb/dprom/modeling_pilot_s_v1/snapshot` (11 MB) on bioserver03:
  `src`, `configs`, `manifests`, `scripts`, and `pyproject.toml` at commit `5eb0195`
  (`SNAPSHOT_COMMIT`), exported with `git -c core.autocrlf=false archive` (no carriage return);
  the six contract-v2 training files and fold manifests copied from the pilot Q v2 snapshot. No
  test file is in it.
- **Plan.** `prepare_plan` in the cu126 environment, CPU only, wrote
  `/mnt/nupeb/dprom/modeling_pilot_s_v1/out/plan_state.json` (`8bfbdb1e…`): 27 units (S1, S2,
  S2L), 135 fold jobs, `config_sha256` `c101425b…`. Each dataset's files were checked against the
  G3 materialization record; datasets, locks, and file hashes equal those of the anchor plan
  (`85a1e788…`).
- **Anchor equivalence.** `git diff 7697d68 5eb0195 -- src/ pyproject.toml` (7697d68 is the pilot
  Q v2 snapshot) leaves `models/capsprom.py`, `neural_training.py`, `ReconFit`, and
  `pyproject.toml` unchanged; `recon_global.py` changed only in `ReconStudy`, and
  `modeling_pilot_q.py` keeps `adjust_for`. The Q0 training path is the anchor's.
- **Registration spec, not registered.** `/mnt/nupeb/dprom/modeling_pilot_s_v1/register.json`
  (`32b88ac2…`): pool `homegpu01` only, environment `capsprom-py313-torch2130-cu126`, runner
  `modeling_pilot_q`, device `cuda`, lease 30 min, block release 12 h. The campaign is not
  registered with the coordinator.
- **Release draft.** `configs/modeling_pilot_s_v1_release_v1.yaml`, status
  `draft_pending_owner_authorization`, `training_enabled` false: 27 units, at most 135 fits on
  homegpu01; it records the anchor-equivalence diff, transfer, and retention (as pilot Q v2).
  `tests/test_modeling_pilot_s_v1.py` checks that it pins the pilot S contract and the anchor,
  names a pool host with the environment, lists only the training gate, and that the draft fails
  `check_pilot_release`.
- **To start.** The owner authorizes the release; it is committed and copied to
  `snapshot/configs/`; the campaign is registered from `register.json` and opened; a worker loop
  on homegpu01 is launched as a registered persistent job.
- **State.** Nothing trained or sent to a worker; no gate opened.

## R-400 · 2026-12-01 · Pilot S release authorized; campaign opened; homegpu01 worker launched

- **Authorization (project owner, 2026-12-01, "Autorizar o release").**
  `configs/modeling_pilot_s_v1_release_v1.yaml` set to `authorized` with `training_enabled: true`
  in commit `0f5986f` (SHA-256 `c7bb792d…`).
- **Snapshot.** The committed release was copied to `snapshot/configs/` (same hash);
  `SNAPSHOT_COMMIT` now reads `5eb0195` and `release 0f5986f`. The snapshot code stays at
  `5eb0195`: commit `0f5986f` changes only the release. `PilotQ.gate` accepted the release on the
  snapshot (returned `c7bb792d…`).
- **Campaign.** `register modeling-pilot-s-v1 --spec register.json` at 11:23:31 UTC (plan
  `8bfbdb1e…`, pool `homegpu01`, runner `modeling_pilot_q`, device `cuda`), set `paused`, then
  `open`. The deployed coordinator (`a2a67d81…`) equals the repository file.
- **homegpu01 worker.** GTX 1080 idle before the start (0 %, 575 MiB). Launched at 11:23:48 UTC
  with `setsid nohup` and `CUBLAS_WORKSPACE_CONFIG=:4096:8`, the command of pilot Q v2 with
  campaign `modeling-pilot-s-v1`; PID 14415; log `~/capsprom_worker/jobs/modeling-pilot-s-v1.log`;
  atomic exit-code file `jobs/modeling-pilot-s-v1.exit`. It took lease `09ad0be6…` on
  `cdbprom-chlamydophila-pneumoniae.orig-common-v1--S1--s42`.
- **Worker code.** The worker module runs from the homegpu01 checkout (`worker.py` `e4dc9996…`),
  as for pilot Q v2; it lacks the R-393 return fix, which matters only when a job is interrupted
  and rerun. Fold jobs run with the snapshot code at `5eb0195`.
- **Registry.** `modeling-pilot-s-v1-worker-homegpu01-1` in `manifests/remote_jobs.json`.
- **First returns.** Folds 0 and 1 of `--S1--s42` were accepted by 11:24 UTC. Both show the
  opposite of the Q1 fault: with the sum scaled by `J / N` (2/767), one class capsule stays near
  norm 0 for many epochs (fold 1: class 1 at 1e-5 to 4e-5 from epoch 4 to 16; training loss
  0.51), where the squash gradient vanishes. Fold 0 left that state at epoch 22 (best MCC 0.587,
  epoch 26); fold 1 stopped by patience at epoch 16 (best MCC 0.121, epoch 1). Descriptive only;
  the pilot runs as registered.
- **Decision (project owner, 2026-12-01, "Manter rodando").** The pilot continues as registered; S1 is read as an exploratory null if it fails the rule.

## R-401 · 2026-12-01 · Pilot S paused to revise S1

- **Decision (project owner, 2026-12-01, "Mudei de ideia. Pausar para revisar o S1").** This
  replaces "Manter rodando" (R-400).
- **Pause.** `set-status modeling-pilot-s-v1 paused` at 11:30 UTC. The live lease
  (`--S1--s43`) returned its fold 4 and closed at 11:30:18 UTC; the worker found nothing to claim
  and exited with code 0 (PID 14415). 20 of 135 fold jobs are completed, all Chlamydophila:
  S1 s42, S2 s42, S2L s42, S1 s43. `plan_state.json` `a1fc5cd4…`; no live lease.
- **Reading, descriptive only (inner validation folds, Chlamydophila).** Fold-mean best MCC:
  S1 s42 0.527, S2 s42 0.584, S2L s42 0.614, against Q3 0.774 and Q0 0.641/0.805 (s42/s43) in
  pilot Q v2. Most S folds reach the 50-epoch cap with the best epoch near the end and a last
  training loss of 0.11 to 0.19 (Q3 about 0.016): the arms underfit. In S1, one class capsule
  sits below norm 0.01 for 21 to 24 epochs in every fold.
- **Mechanism.** Both corrections put `s[j]` on the scale of one vote (S1: the mean; S2, S2L: a
  convex combination). Adam's step does not depend on the gradient scale, so the class-capsule
  pre-activations move about `N / J` times more slowly than in Q3 at the lock's learning rate; at
  init the class norms are near zero, where the squash gradient also vanishes. The R-397 fix
  bounded the sum but removed the scale the lock's learning rate was tuned for.
- **Status.** Campaign paused, not closed. Any revision is a new contract version designed after
  reading these 20 jobs, on the same datasets (forking paths; R-398 note applies with more force).
- **Registry.** `modeling-pilot-s-v1-worker-homegpu01-1` set to `stopped`, exit code 0.

## R-402 · 2026-12-01 · Pilot S v2 (learned gain) approved and drafted

- **Decision (project owner, 2026-12-01, "Ganho aprendido (S v2)").** Of the options proposed in
  chat after R-401 (learned gain, fixed `J / sqrt(N)` scale, close pilot S as a null, a tuned
  learning rate), the learned gain, as a new contract version.
- **Arms.** S1g `capsprom_effcaps_mean_gain` and S2g `capsprom_effcaps_pool_gain`: S1 and S2 with
  `s[j]` multiplied by `exp(g[j])` before the squash, `g[j]` a trainable scalar per class
  initialized at `log(N / J)`. S1g equals Q3 at initialization; S2g equals Q3 under uniform
  couplings. S2L is not carried over (the proposal named S1 and S2).
- **Code.** `src/capsprom/models/capsprom_efficient.py`: `SelfAttentionRoutingCapsules` takes
  `gain` (refused with the reference aggregation); `GAIN_MODELS`; the parameter formula adds one
  per class. S1, S2, S2L and Q1 to Q4 are unchanged. `src/capsprom/modeling_pilot_q.py`: arms
  S1g and S2g as a third arm list.
- **Contract.** `configs/modeling_pilot_s_v2.yaml`, status
  `draft_design_approved_execution_blocked`, every gate false; supersedes v1 (`c101425b…`);
  same datasets, seeds, folds, anchor (pilot Q v2 Q0, `85a1e788…`), training rules, and promotion
  rule; 90 fits on homegpu01. The v1 campaign stays paused; its 20 jobs are reported
  descriptively and never pooled with v2.
- **Spec.** `specs/modeling_methodology.md`: roster rows, Part 2 and Part 4 pilot S sections.
- **Tests.** `tests/test_capsprom_efficient.py` (S1g starts as the reference sum and its gain gets
  a gradient; S2g formula; gain refused without a bounded aggregation; primary capsules and
  parameter counts against S1 and S2; the parametrized tests cover both names) and
  `tests/test_modeling_pilot_s_v2.py` (only the arms change from v1; the contract loads).
- **State.** Nothing trained or sent. `make check`: 986 passed, 1 skipped. Pending: snapshot, plan, and release for v2.

## R-403 · 2026-12-01 · Pilot S v2 plan prepared; release drafted

- **Request (project owner, 2026-12-01, "Sim, preparar").**
- **Snapshot.** `/mnt/nupeb/dprom/modeling_pilot_s_v2/snapshot` (11 MB) on bioserver03: code at
  commit `f809656` (`SNAPSHOT_COMMIT`), exported with `git -c core.autocrlf=false archive` (no
  carriage return); the six contract-v2 training files and fold manifests copied from the pilot
  Q v2 snapshot. No test file is in it.
- **Plan.** `prepare_plan` in the cu126 environment, CPU only, wrote
  `/mnt/nupeb/dprom/modeling_pilot_s_v2/out/plan_state.json` (`78391226…`): 18 units (S1g, S2g),
  90 fold jobs, `config_sha256` `2575e02a…`. Datasets, locks, and file hashes equal those of the
  anchor plan (`85a1e788…`).
- **Anchor equivalence.** `git diff 7697d68 f809656 -- src/ pyproject.toml` adds only the S v2
  arms and the learned gain to the R-399 list; `models/capsprom.py`, `neural_training.py`,
  `ReconFit`, and `pyproject.toml` are unchanged.
- **Registration spec, not registered.** `/mnt/nupeb/dprom/modeling_pilot_s_v2/register.json`
  (`9cc0b43e…`): as v1 with the v2 paths, config, and release; pool `homegpu01` only.
- **Release draft.** `configs/modeling_pilot_s_v2_release_v1.yaml`, status
  `draft_pending_owner_authorization`, `training_enabled` false: 18 units, at most 90 fits on
  homegpu01; the pilot S v1 campaign stays paused. `tests/test_modeling_pilot_s_v2.py` checks
  that it pins the v2 contract and the anchor, names a pool host with the environment, lists only
  the training gate, and that the draft fails `check_pilot_release`.
- **State.** Nothing trained or sent to a worker; no gate opened. `make check`: 987 passed, 1 skipped.

## R-405 · 2026-12-01 · E15 stride screening returned and read out

- **Numbering.** This entry was committed first as R-404 (`8335ed5`). Another session's
  authorized pilot S v2 release cites R-404, so this entry moved to R-405.

- **End.** The run of R-394 ended at 11:46Z with exit code 0. The wall clock was 1:12:26, and
  all 180 jobs completed with no failure and no traceback in the log.
- **Return.**
  - `plan.json` (`6dd3aa56…`) and `mlflow.db` (`3badea19…`, `PRAGMA integrity_check` ok, 180
    runs) were copied to
    `outputs/remote_snapshots/capsprom_global_recon_stride_screening_v1/`.
  - Both hashes match the host.
  - Checkpoints (3.1 GB) stay on the host.
  - The registry entry is now `completed`.
- **Readout.** `scripts/analyze_e15_stride_screening.py` (R-395) ran unchanged. The report is
  `outputs/e15_stride_readout/report.json` (`f2adf435…`), kept local. Plan identity
  `e2ef2615cfef5e53`.
  - **Controls.** All 60 stride-1 controls equal their E15 stage-1 scores exactly.
  - **Stride 2.** The weighted median difference is −0.00014, so stride 2 joins.
  - **Stride 3.** The weighted median difference is −0.00857, at least −0.01, so stride 3
    joins.
  - **Frozen stride values:** 1, 2, 3, searched as a categorical axis.
- **Reported, not used to choose.**

  | | Stride 2 | Stride 3 |
  | --- | --- | --- |
  | Unweighted median | −0.0002 | −0.0097 |
  | Pairs with d > 0 | 27 of 60 | 12 of 60 (1 tie) |
  | Sign test p | 0.52 | 5.1e-6 |
  | Change in trial score, s20 | −0.0072 | −0.0121 |
  | Change in trial score, s47 | −0.0012 | −0.0164 |

  Stride 3 joins because its median deficit is within δ, not because it equals stride 1.
  Its deficit is consistent across pairs, and both bases lose more than δ in trial score.
  G3 v3 (R-278) had admitted only stride 2, with a stride-3 median of −0.0121.
- **Proposed frozen E15 space, for owner approval.** The rule A ranges of R-383, with stride
  {1, 2, 3}:
  - convolution filters 224 to 480; convolution kernel 13;
  - primary channels 12 to 28; primary dimension 8 to 11; primary kernel 7, 9, 11;
    primary stride 1, 2, 3;
  - routing iterations 2 or 4; both routing gradient modes;
  - learning rate 5.345e-4 to 7.654e-4; batch size 32.

  The reference configuration lies outside it on five axes (convolution kernel, primary
  channels, routing iterations, learning rate, batch size), so it is not trial 0.
- **Host.** When the run ended, the GPU was taken by a G3 routing ablation check from another
  session (PID 244794, started at about 11:48Z). There was no overlap with this run.
- **State.** No successor contract is written. The E16 screening (R-375) is next in the owner
  order of R-392, and its release is still a draft. No test partition was read.

## R-404 · 2026-12-01 · Pilot S v2 release authorized; campaign opened; homegpu01 worker launched

- **Authorization (project owner, 2026-12-01, "Autorizar o release").**
  `configs/modeling_pilot_s_v2_release_v1.yaml` set to `authorized` with `training_enabled: true`
  in commit `bcea6df` (SHA-256 `a6153337…`).
- **Snapshot.** The committed release was copied to `snapshot/configs/` (same hash);
  `SNAPSHOT_COMMIT` reads `f809656` and `release bcea6df`; the snapshot code stays at `f809656`.
  `PilotQ.gate` accepted the release on the snapshot (returned `a6153337…`).
- **Campaign.** `register modeling-pilot-s-v2` at 11:48:44 UTC from `register.json` (plan
  `78391226…`, pool `homegpu01`), set `paused`, then `open`. The pilot S v1 campaign stays
  `paused`.
- **homegpu01 GPU.** Before the start the GTX 1080 showed a steady 31 to 33 % use and 787 MiB
  with no compute process in WSL: Windows-side use, not another run. The worker was launched; this
  can lengthen run times but does not change the fits.
- **homegpu01 worker.** Launched at 11:49:09 UTC with `setsid nohup` and
  `CUBLAS_WORKSPACE_CONFIG=:4096:8`, the command of pilot S v1 with campaign
  `modeling-pilot-s-v2`; PID 16787; log `~/capsprom_worker/jobs/modeling-pilot-s-v2.log`; atomic
  exit-code file `jobs/modeling-pilot-s-v2.exit`. Worker module from the homegpu01 checkout
  (`e4dc9996…`), as before; fold jobs run with the snapshot code at `f809656`.
- **Registry.** `modeling-pilot-s-v2-worker-homegpu01-1` in `manifests/remote_jobs.json`.
- **First return.** Lease `628bda67…` on `cdbprom-chlamydophila-pneumoniae.orig-common-v1--S1g--s42`;
  fold 0 accepted by the coordinator at 11:49:36 UTC (4 files).

## R-406 · 2026-12-01 · Frozen E15 global space approved; study contract v2 written

- **Approval (project owner, 2026-12-01, "Approve, write it").** The owner approved the frozen
  E15 space proposed in R-405. The space keeps the rule A ranges of R-383 and adds primary
  stride {1, 2, 3}, admitted by the targeted stride screening.
- **Contract.** `configs/capsprom_global_recon_study_v2.yaml` (`b9daf224…`, LF) has status
  `design_approved_execution_blocked` and `owner_study_approval: true`. Every other gate is
  false. It supersedes v1 (`73ae6aa1…`).
  - **`stage_2_search.frozen_space`** is in the field form of `CapsPromSearchSpace`:
    - convolution filters 224 to 480, convolution kernel 13;
    - primary channels 12 to 28, primary dimension 8 to 11, primary kernel 7, 9, 11, and
      primary stride 1, 2, 3;
    - routing iterations 2 or 4, both gradient modes;
    - learning rate 5.345e-4 to 7.654e-4, batch size 32.
  - **`frozen_space_source`** records where the space came from. It also notes that the
    stride screening was chosen with the stage-1 scores known, and that stride 3 joined on a
    median deficit within δ, despite a consistent loss (reported, not used).
  - **`trial_0_resolved`.** The reference lies outside on five axes, so it is not enqueued and
    stays a descriptive arm. No starting configuration is enqueued.
  - **Execution.** Outputs go to `outputs/capsprom_global_recon_study_v2`, in the R-270 run
    folder, and the runner is named. Stage 1 is not rerun.
  - **Pending list.** Updated: the search release, the E16 lock, the stage-3 contract, and the
    residual axis of R-371 kept out of this space.
- **Unchanged.** The objective, weights, datasets, folds, selection seed, K = 50, S = 10,
  pruning, lock rule B, stage 3, and inference are those of v1. E16 v2 still pins E15 v1 for
  these shared settings, and they are equal in both versions.
- **Tests.** `tests/test_capsprom_global_recon_study_v2.py` (3 tests) checks:
  - that only the header, the stage-2 space, the execution paths, and the pending list
    changed;
  - that the space builds through `load_study(...).search_space()`;
  - that the six stride-screening points are inside and round-trip;
  - that the reference is outside on exactly the five axes;
  - that the space equals the rule A readout with strides 1 to 3, a test skipped without the
    local plan.

  `make check` passes (990 passed, 1 skipped).
- **State.** No release or run. The search (stage 2) needs its own release. The E16 screening
  (R-375) is next on the bioserver03 GPU (R-392), and its release is still a draft.

## R-407 · 2026-12-01 · E16 screening release authorized; queued behind E8

- **Authorization (project owner, 2026-12-01, "Pode autorizar.").** The owner authorized the
  E16 stage-1 screening release drafted in R-375
  (`configs/cnn_global_recon_study_v2_screening_release_v1.yaml`). Its status is `authorized`,
  and it opens only `screening_enabled` of `configs/cnn_global_recon_study_v2.yaml`
  (`c1e7dc5e…`): 64 configurations x 30 primary identities, fold 0, at most 1,920 fits.
- **Order.** R-392 placed the E16 screening after the E15 stride screening. When the stride
  screening ended (R-405), the GPU went to the E8 routing ablation (R-396), launched by
  another session with a launcher that waited for the stride screening. E8 is not stopped.
  The E16 launcher waits for E8's exit code and an empty GPU, then starts.
- **E8 at 13:13Z** (read-only check): epochs phase, 330 of 1,800 inner fits completed after
  85 min. At that rate, the remaining inner and 360 final fits end about 21:00 to 22:00Z,
  rough.
- **Launch (13:16Z).** Code 11175e8 went to the R-270 run folder as an LF git archive, 1,049
  files verified by SHA-256. The precheck matched the 30 training files and fold manifests
  to the materialization record, and `ReconStudy.gate` accepted the release (`0aad6f0e…`).
  The launcher `run_e16_screening.sh` (PID 253388, `nohup setsid`) polls every 2 min for
  E8's exit code and an empty GPU, writes `logs/e16_screening_start`, runs the screening,
  and writes `logs/e16_screening_exit_code` atomically. Registered in
  `manifests/remote_jobs.json` as `cnn-global-recon-study-v2-screening`.

## R-408 · 2026-12-01 · Pilot S v2: campaign paused, plan returned, decide run

- **Completion.** All 90 fold jobs of `modeling-pilot-s-v2` (R-404) were accepted on the
  coordinator by 12:37:45 UTC, all on homegpu01. The worker found no claimable unit and
  exited with code 0. Registry entry `modeling-pilot-s-v2-worker-homegpu01-1` set to
  stopped.
- **Campaign.** `set-status modeling-pilot-s-v2 paused` at 13:46 UTC; no live lease.
- **Plan.** `plan_state.json` copied to `outputs/remote_snapshots/modeling_pilot_s_v2/`
  (local, not committed); SHA-256 `c8ded70a…` matches the coordinator copy.
- **Decide.** `capsprom.modeling_pilot.decide` over the S v2 plan merged by `with_anchor`
  with the 45 Q0 fold jobs of the pilot Q v2 plan (`85a1e788…`; datasets, locks, training
  files, seeds, and folds checked), config `configs/modeling_pilot_s_v2.yaml`
  (`2575e02a…`), unchanged rule (delta 0.01, two datasets at or above, none below −delta).
  Report `outputs/modeling_pilot_s_v2_decide/report.json` (`56e7f6c1…`), local.
- **Promotion.** No arm promoted. Median paired difference against Q0 (Chlamydophila,
  E. coli, P. putida):
  - S1g: −0.0351, −0.0278, −0.0077.
  - S2g: −0.0439, −0.0255, −0.0069.
- **Readings only.** S2g − S1g: −0.0066, +0.0023, +0.0003. Against pilot Q v2 (same seeds,
  folds, host, and environment): S1g − Q3: 0.0000, −0.0030, −0.0002; S2g − Q3: −0.0037,
  −0.0015, +0.0005; S2g − Q1: −0.0207, +0.3307, +0.3131.
- **Diagnostic, descriptive only** (median over the 15 fold jobs of each dataset and arm).
  - Learned gain at the best epoch stays within about 3% of its initial value N/J
    (Chlamydophila 383.5 → 385; E. coli 882 → 900 to 906; P. putida 724.5 → 725 to 727;
    range over folds and classes 718 to 940). The optimizer keeps the Q3 scale.
  - Class-capsule norms at the best epoch are not saturated (0.31 to 0.75), and no class
    capsule dies; final training losses are 0.003 to 0.041; best epochs 6 to 17.
- **Interpretation.** With the gain free, both corrected aggregations return to the scale
  of Q3 and match its validation MCC within 0.004. The pilot S v1 underfitting (R-401) came
  from the reduced scale, not from the aggregation form. The gap to the lock is that of Q3
  (R-390), so on these three datasets the routing aggregation is not what limits the
  Efficient-CapsNet arms. Under the contract, S1g and S2g are reported as exploratory nulls
  and not expanded. The 20 completed fold jobs of pilot S v1 stay descriptive only.
- **Pending.** The homegpu01 worker copies of S v1 and S v2 (snapshots with training rows,
  outputs, checkpoints) remain in place until the owner decides on removal (release
  retention rule).

## R-409 · 2026-12-01 · Pilot S v2: S2g pooling weights are uniform (diagnostic, no training)

- **Request (project owner, 2026-12-01, "Faça isso").** Measure whether the S2g pooling
  softmax moved away from uniform weights (open point of R-408).
- **Method.** On bioserver03, CPU only, with the S v2 snapshot code (`f809656`): each of the
  45 S2g `best.pt` files was loaded into the model built by the pilot's own path
  (`make_fit`, `fit_config`, `adjust_for`) and run on the validation rows of its own inner
  fold (training partition; no test file read; nothing trained). The pooling weights
  `c[j,i] = softmax_i(u[j,i] . mean_k u[j,k] / 4 + b[j,i])` were recomputed from the inputs
  of the class-capsule layer.
- **Result (median over windows, then over the 15 fold jobs of each dataset).**
  - Normalized entropy `H / log N`: 0.9999 to 1.0000 (range over folds 0.9998 to 1.0000).
  - Largest weight times N: 1.0 to 1.2; mass of the top 1% of inputs: 0.009 to 0.011.
  - Relative distance between the pooled and the plain mean vote: 0.006 (Chlamydophila),
    0.030 (E. coli), 0.026 (P. putida).
  - Spread of the agreement logits over inputs: below 0.0005; spread of the learned bias:
    0.014 to 0.037.
- **Reading, descriptive only.** The S2g attention does no pooling: with vote norms this
  small, the agreement term is near zero and the bias stays near its zero start, so S2g
  computes the mean vote times the learned gain. With the gain near N/J (R-408), this is the
  uniform routing of Q3 (R-397), which explains S1g ≈ S2g ≈ Q3. Neither corrected form
  activates the self-attention at the lock on these datasets.

## R-410 · 2026-12-01 · Pilot S v2: S2g pooling weights at initialization, best, and last epoch

- **Request (project owner, 2026-12-01, "Verifique").** Follow the S2g pooling weights over
  training (limit of R-409, which read only the best epoch).
- **Available points.** Each fold job keeps `best.pt` (best epoch) and `best.latest.pt`
  (last epoch); intermediate epochs are not stored, and recording them would need a new,
  released run. The initialization was rebuilt with the unit's seed; its bias is exactly
  zero, so its uniform weights do not depend on that reconstruction.
- **Method.** As in R-409 (bioserver03 CPU, snapshot `f809656`, the pilot's own model path,
  validation rows of each fold's own inner fold, nothing trained), for the 45 S2g fold jobs
  at the three points.
- **Result (median over the 15 fold jobs; Chlamydophila, E. coli, P. putida).**
  - Epoch: init 0; best 8, 17, 6; last 23, 32, 21.
  - Normalized entropy `H / log N`: init 1.00000; best 0.99999, 0.99994, 0.99989; last
    0.99995, 0.99987, 0.99961 (lowest fold 0.99959).
  - Largest weight times N: init 1.00; best 1.05, 1.12, 1.15; last 1.08, 1.16, 1.28 (worst
    window over all folds 1.4).
  - Relative distance between pooled and mean vote: best 0.006, 0.030, 0.026; last 0.013,
    0.047, 0.065.
  - Spread of the agreement logits: at most 0.00001 at every point. Spread of the learned
    bias: 0 at init; best 0.014, 0.028, 0.037; last 0.023, 0.043, 0.074.
  - Median vote norm: init 0.001 to 0.002; best 0.004 to 0.006; last 0.007 to 0.017.
  - Learned gain (mean of the two classes): init N/J; best within 3%; last 391, 948, 876
    (+2%, +7%, +21%).
- **Reading, descriptive only.** The weights drift monotonically away from uniform, but
  stay within 1.4 times the uniform weight for every window. The drift comes from the
  position bias `b`, not from vote agreement, which stays near zero throughout. It grows
  mostly after the best epoch, during the patience epochs, together with the gain in
  P. putida. The self-attention never becomes active; R-409's reading holds over training.

## R-411 · 2026-12-01 · Pilot S v2: S2g votes carry an agreement signal hidden by scale (diagnostic, no training)

- **Request (project owner, 2026-12-01, "Sim").** Before any new arm, check whether the S2g
  votes hold a directional agreement signal that the vote scale hides (R-409, R-410).
- **Method.** As in R-409 (bioserver03 CPU, snapshot `f809656`, the pilot's own model path,
  the 45 S2g `best.pt` files on the validation rows of each fold's own inner fold, nothing
  trained). For each window and class, `cos(u[j,i], mean_k u[j,k])` over the N inputs; the
  window-specific part is the spread left after subtracting each input's mean over windows.
  The concentration of `softmax_i(tau * cos)` was computed for tau = 1, 5, 20.
- **Result (median over the 15 fold jobs; Chlamydophila, E. coli, P. putida).**
  - Median cosine: 0.70, 0.31, 0.26; spread over inputs 0.69, 0.74, 0.53; range 1.99, 1.99,
    1.93; fraction below zero 0.31, 0.42, 0.37.
  - Window-specific spread: 0.55, 0.67, 0.49 (spread over windows 0.60, 0.65, 0.51).
  - `H / log N` at tau = 1, 5, 20: 0.98 / 0.91 / 0.84; 0.97 / 0.89 / 0.80; 0.98 / 0.89 /
    0.69 (R-410: 0.9996 or more at every point).
- **Reading, descriptive only.** The votes are not parallel, and most of the spread changes
  with the window, so a content-dependent agreement signal exists; the dot-product logit
  hides it because the vote norms are about 0.005. A scale-free logit (cosine with a learned
  temperature) could make the pooling concentrate.
- **Limits.** The votes were trained without active attention; near-zero votes have
  unreliable directions and were not separated by norm. This shows the attention could act,
  not that it would raise MCC: R-408 places the gap to the lock outside the routing on these
  datasets. Any new arm would be chosen after reading these three datasets (forking paths).

## R-412 · 2026-12-01 · Pilot S v3 (cosine-logit pooling) approved and drafted

- **Approval (project owner, 2026-12-01, "Aprovo o braço de cosseno com temperatura
  aprendida").** One new arm after R-411: the S2g pooling with a scale-free logit.
- **Arm S2c `capsprom_effcaps_pool_cos`.** Logits
  `tau[j] cos(u[j,i], mean_k u[j,k]) + b[j,i]`, softmax over inputs, the learned gain of S2g
  kept. `tau[j] = exp(t[j])` per class, trained with the other weights at the lock's
  learning rate, no clamp. Two parameters more than S2g (Chlamydophila 329,841; E. coli
  533,964; P. putida 478,414).
- **Initial temperature 10.** At `tau = 1` the S2g votes give `H / log N` of 0.97 to 0.98
  (R-411), and Adam steps change `t` by at most about the learning rate (6.0e-4 to 7.0e-4 at
  the locks), so leaving 1 would take over 3,000 steps, the slow-scale failure of pilot S v1
  (R-401). 10 is the initial logit scale of the scaled cosine attention of Swin Transformer V2
  (Liu et al. 2022); on the S2g votes it gives `H / log N` of about 0.8 to 0.9 (R-411, tau 5
  and 20).
- **Contract.** `configs/modeling_pilot_s_v3.yaml` (`adaa68ed…`), draft, every gate closed.
  As v2 except the arm: the three pilot-P datasets, seeds 42 to 44, five inner folds, the G3
  training rules, the Q0 anchor from the pilot Q v2 plan, and the promotion rule against Q0;
  45 fits on homegpu01. S2c - S2g (pilot S v2 plan `c8ded70a…`) and S2c - Q3 are read
  descriptively; pooling concentration at initialization, best, and last epoch is a
  descriptive diagnostic.
- **Code.** `SelfAttentionRoutingCapsules` takes `cosine=True` (pool aggregation only);
  `EfficientCapsProm` and `efficient_parameter_count` handle the new model;
  `capsprom.modeling_pilot_q` adds arm S2c and the arm list `("S2c",)`. Earlier arms are
  unchanged.
- **Tests.** The cosine logit matches its formula, its pooling weights do not change with the
  vote scale, and the temperature receives a gradient; the arm shares the S2g primary
  capsules and has two more parameters; v3 differs from v2 only in its arm.
- **Forking paths.** The arm was chosen after reading pilot S v2 and its checkpoints on the
  same three datasets (inner folds only), so a promotion would be weak evidence and needs the
  36-dataset ablation at the lock. R-408 places the gap to the lock outside the routing; an
  active pooling may not raise MCC.
- **Pending.** Prepare the plan on bioserver03 and draft the release with the
  anchor-equivalence diff; both need the owner.

## R-413 · 2026-12-01 · Pilot S v3 plan prepared; release drafted

- **Request (project owner, 2026-12-01, "Sim, preparar").**
- **Snapshot.** `/mnt/nupeb/dprom/modeling_pilot_s_v3/snapshot` (11 MB) on bioserver03: code at
  commit `d4d710a` (`SNAPSHOT_COMMIT`), exported with `git -c core.autocrlf=false archive`; the
  six contract-v2 training files and fold manifests copied from the pilot S v2 snapshot. No
  test file is in it.
- **Plan.** `prepare_plan` in the cu126 environment, CPU only, wrote
  `/mnt/nupeb/dprom/modeling_pilot_s_v3/out/plan_state.json` (`dc330faf…`): 9 units (S2c),
  45 fold jobs, `config_sha256` `adaa68ed…`. Datasets, locks, and file hashes equal those of
  the anchor plan (`85a1e788…`).
- **Anchor equivalence.** `git diff 7697d68 d4d710a -- src/ pyproject.toml` adds to the R-403
  list the cosine logit, arm S2c, and the removal of the unused
  `run_canonical_inner_fold_jobs` from `canonical_neural.py` (`0d16bba`; the functions
  `ReconFit` calls there are unchanged). `models/capsprom.py`, `neural_training.py`,
  `ReconFit`, and `pyproject.toml` are unchanged.
- **Registration spec, not registered.** `/mnt/nupeb/dprom/modeling_pilot_s_v3/register.json`
  (`c5fd099f…`): as v2 with the v3 paths, config, and release; pool `homegpu01` only.
- **Release draft.** `configs/modeling_pilot_s_v3_release_v1.yaml`, status
  `draft_pending_owner_authorization`, `training_enabled` false: 9 units, at most 45 fits on
  homegpu01. `tests/test_modeling_pilot_s_v3.py` checks that it pins the v3 contract and the
  anchor, names a pool host with the environment, lists only the training gate, and that the
  draft fails `check_pilot_release`.
- **State.** Nothing trained or sent to a worker; no gate opened. `make check`: 1001 passed, 1 skipped.

## R-414 · 2026-12-01 · Pilot S v3 release authorized; campaign opened; homegpu01 worker launched

- **Authorization (project owner, 2026-12-01, "Autorizar o release").**
  `configs/modeling_pilot_s_v3_release_v1.yaml` set to `authorized` with `training_enabled: true`
  in commit `7b51fec` (SHA-256 `09f519db…`).
- **Snapshot.** The committed release was copied to `snapshot/configs/` (same hash);
  `SNAPSHOT_COMMIT` reads `d4d710a` and `release 7b51fec`; the snapshot code stays at `d4d710a`.
  `PilotQ.gate` accepted the release on the snapshot (returned `09f519db…`).
- **Campaign.** `register modeling-pilot-s-v3` at 14:44:57 UTC from `register.json` (plan
  `dc330faf…`, pool `homegpu01`), set `paused`, then `open`.
- **homegpu01 GPU.** Before the start the GTX 1080 showed 0 % use and 623 MiB, with no compute
  process and no other registered job on the host.
- **homegpu01 worker.** Launched at 14:45:05 UTC with `setsid nohup` and
  `CUBLAS_WORKSPACE_CONFIG=:4096:8`, the command of pilot S v2 with campaign
  `modeling-pilot-s-v3`; PID 21020; log `~/capsprom_worker/jobs/modeling-pilot-s-v3.log`; atomic
  exit-code file `jobs/modeling-pilot-s-v3.exit`. Worker module from the homegpu01 checkout
  (`e4dc9996…`), as before; fold jobs run with the snapshot code at `d4d710a`.
- **Registry.** `modeling-pilot-s-v3-worker-homegpu01-1` in `manifests/remote_jobs.json`.
- **First return.** Lease `b0bb3652…` on `cdbprom-chlamydophila-pneumoniae.orig-common-v1--S2c--s42`;
  fold 0 accepted by the coordinator at 14:45:35 UTC (4 files), 24 epochs, best epoch 9.
  Descriptive: learned temperature at the best epoch 10.4 and 10.3 (classes 0 and 1).

## R-415 · 2026-12-01 · Six RegulonDB-derived files released to bioserver04 for remote checks

- **Decision (project owner, 2026-12-01, "Libere só os 6 derivados para bioserver04").** The
  six git-ignored files that `docs/regulondb_license_compliance.md` lists as kept local may be
  copied to `bioserver04`: the pilot contracts v1 and v2, the manual review configuration, the
  two placement summaries, and the filled review sheet.
- **Scope.** `bioserver04` only, in the scratch folder `~/workspace/capsprom-check` that
  `make check-remote` synchronizes (`scripts/check_remote.sh`). The script sends them only when
  the host is `bioserver04`.
- **Not released.** Acquired RegulonDB files, the TSS union, placement and pair ledgers,
  exclusion intervals, and `outputs/cnnprom_ecoli_pilot_v3/` stay on the workstation. Rule 3 of
  the compliance document still applies to them.
- **Use.** No test reads the six files; `tests/test_regulondb_restricted.py` needs only `.git`
  and the public copies. The release keeps the remote copy equal to the working tree.
- **State.** No model, contract, state, dataset, partition, or gate changed. Owner actions 1 to
  3 of the compliance document remain open.

## R-416 · 2026-12-01 · Residual stem axis approved for E15, E16, and the 251 nt G3

- **Decision (project owner, 2026-12-01).** The owner approved the residual stem-axis proposal
  of R-371 (`specs/g3_residual_stem_axis_proposal.md`), with the recommended answers except
  for scope:
  - adopt the axis `stem_residual_blocks`, B ∈ {0, 1, 2}, with the block design of section 2;
  - scope: E15 and the 251 nt G3; the local G3 (E3) stays out;
  - admission rule as written: B > 0 joins a frozen space if the median paired fold-0
    difference against B = 0 is at least −0.01;
  - symmetric: the E16 CNN space gets the same axis, design, and admission rule. The
    same holds at 251 nt: any optimized CNN search space compared with the 251 nt G3 gets
    the axis too (owner, follow-up the same day).
- **Before the decision.** The proposal was brought up to date with R-383, R-406, and R-407:
  the E15 space v2 is frozen without the axis, the rule A lean set is `s20` and `s47`
  (180 targeted fits), and the E16 stage-1 screening is queued behind E8.
- **Consequences.** The E15 stage-2 release waits for an E15 study contract v3 carrying the
  admitted values. The E16 lock waits for a targeted residual screening after the E16 stage-1
  screening and an E16 successor contract. The targeted screenings are chosen with the
  stage-1 scores known, and their contracts must say so, as for the stride (R-406).
- **Not done.** No code, contract, release, or run. The code of section 7 (B = 0
  bit-identical, the axis appended last in the search spaces, the targeted runner, D3
  carrying the blocks) comes first.

## R-417 · 2026-12-01 · Residual stem axis implemented (no contract, no run)

- **Scope.** The code of section 7 of `specs/g3_residual_stem_axis_proposal.md`, approved in
  R-416.
- **Model.** `StemResidualBlock` (`src/capsprom/models/residual.py`) is the block of section 2.
  - `CapsPromConfig.stem_residual_blocks` and `CnnPromLayeredConfig.stem_residual_blocks`
    both default to 0.
  - In CapsProm, the blocks sit between the stem and the primary capsules. In the layered
    CNN, they sit after the first layer's ReLU and before its pooling. This CNN placement is
    an implementation choice and is recorded in the proposal.
  - The pilot P variants, the pilot Q arms, and the RC-equivariant model refuse B > 0.
- **Spaces.** The axis is the last coordinate of `CapsPromSearchSpace` and `CnnSearchSpace`.
  It exists only when its values differ from the default `(0,)`. Existing spaces keep their
  dimensions, decodes, and plan identities.
- **Runner.** `model_contract` and `_canonical_training_config` carry the axis. The state
  payload omits B = 0, so earlier state hashes are unchanged; the pinned hash in
  `tests/test_cnnprom_baseline.py` still holds.
- **Tests.** `tests/test_residual_stem_axis.py` (9 tests):
  - B = 0 has the same modules and the same random stream;
  - each block adds 6F² + 2F parameters;
  - the axis is last and absent by default, and it round-trips;
  - identities and state payloads leave out the default;
  - the runner path carries the blocks for both models.

  `make check` in WSL: 1,010 passed, 1 skipped.
- **Not done.**
  - The targeted residual-screening contracts for E15 and E16 and their readout script.
  - The E15 study contract v3.
  - A D3 builder in code.
  No release and no run.

## R-418 · 2026-12-01 · Pilot S v3: paused, decided, and read with learning curves

- **Request (project owner, 2026-12-01, "Sim, fazer leitura"; "Analise também as épocas de
  treino e como a rede aprendeu").**
- **Completion.** All 45 fold jobs of `modeling-pilot-s-v3` (R-414) were accepted by
  15:12:23 UTC on homegpu01; the worker exited with code 0 (about 27 min). Registry entry set
  to stopped. `set-status modeling-pilot-s-v3 paused` at 15:21 UTC.
- **Plan.** `plan_state.json` copied to `outputs/remote_snapshots/modeling_pilot_s_v3/`
  (local, not committed); SHA-256 `4e270a65…` matches the coordinator copy.
- **Decide.** As R-408, with `configs/modeling_pilot_s_v3.yaml` (`adaa68ed…`) and the Q0
  anchor of the pilot Q v2 plan. Report `outputs/modeling_pilot_s_v3_decide/report.json`
  (`289b5a49…`), local.
- **Promotion.** S2c not promoted. Median paired difference against Q0 (Chlamydophila,
  E. coli, P. putida): −0.0373, −0.0365, −0.0133.
- **Readings from earlier plans.** S2c − S2g: +0.0028, −0.0090, −0.0064. S2c − Q3: −0.0013,
  −0.0077, −0.0059.
- **Pooling, descriptive** (45 fold jobs, each on its own inner validation fold, as R-410;
  median over 15 fold jobs). The attention is active from initialization:
  - `H / log N` at init, best, last: Chlamydophila 0.70, 0.60, 0.56; E. coli 0.73, 0.61,
    0.58; P. putida 0.72, 0.71, 0.43 (S2g: 0.9996 or more, R-410).
  - Mass of the top 1% of inputs: init 0.32 to 0.35; best 0.44, 0.54, 0.33; last 0.53,
    0.61, 0.79. Largest weight times N at the best epoch: 84, 148, 68.
  - Learned temperature at the best epoch 9.5 to 15.8 (median 10.3, 10.9, 9.8); in P. putida
    it rises after the best epoch to 17.5 to 21.7. Learned gain stays near N/J (within 6%
    at the best epoch).
  - No class capsule dies in any epoch (45 folds); class-capsule norms at the best epoch
    0.27 to 0.77.
- **Learning curves, descriptive** (median over 15 fold jobs per dataset and arm; Q0 and Q3
  from the pilot Q v2 plan, S2g from the pilot S v2 plan; same seeds, folds, host):
  - S2c fits the training rows much faster. First epoch with training loss below 0.01:
    Chlamydophila 10 (15 of 15 folds) against Q3 and S2g 26 (3 to 4 of 15) and Q0 17.5;
    E. coli 9 against 24 and 15; P. putida 21 (5 of 15) against never for Q3 and S2g and 14
    for Q0. Last training loss about 0.0000 on Chlamydophila and E. coli.
  - Validation does not follow. The best epoch moves earlier (E. coli 11 against 17 for
    Q3 and S2g), the validation-loss minimum comes earlier (E. coli epoch 7 against 18), and
    validation loss at the best epoch is equal or higher (E. coli 0.065 against 0.060 to
    0.062; P. putida 0.165 against 0.162). The validation margin between the correct and
    the wrong class capsule grows (Chlamydophila 0.56 against 0.43 at epoch 16), so the
    model is more confident on validation rows without being more accurate.
  - S2c starts faster: E. coli validation MCC 0.33 at epoch 1 against 0 for Q3, S2g, and
    Q0.
  - Q0 learns more slowly at the start (validation MCC 0 until epochs 5 to 8 on
    Chlamydophila and E. coli) and ends higher; on P. putida every arm peaks at epochs 3 to
    6 and then overfits, near 0.38 to 0.39.
  - S2g and Q3 curves agree to two or three decimals at every epoch read (R-409).
- **Reading, descriptive only.** A scale-free logit makes the self-attention select a small
  share of the primary capsules, and this mainly speeds up fitting of the training rows; it
  does not improve validation MCC or loss on these three datasets. With R-408, the gap of the
  Efficient-CapsNet arms to the lock does not come from routing. Under the contract, S2c is an
  exploratory null and is not expanded.
- **Pending.** The owner's decision on removing the homegpu01 worker copies of S v1, S v2,
  and S v3.

## R-419 · 2026-12-01 · E15 targeted residual stem screening drafted

- **Request.** The owner asked for a draft of the E15 residual screening contract, following
  the adoption in R-416 and the code in R-417.
- **Contract.** `configs/capsprom_global_recon_residual_screening_v1.yaml`, status
  `draft_pending_owner_approval`, every gate false. It follows the stride screening
  (R-386, R-405):
  - **Configurations.** The rule A set of R-383, `s20` and `s47`, each with
    B ∈ {0, 1, 2} residual stem blocks. Every other axis is as in stage 1, including primary
    stride 1.
  - **Size.** 6 configurations on fold 0 of the 30 primary recon datasets, 180 fits, about
    2 to 3 h, rough.
  - **Parameters.** `s20` has 713,664 / 2,097,024 / 3,480,384 and `s47` has
    1,116,052 / 1,417,556 / 1,719,060, for B = 0, 1, 2.
  - **B = 0 is rerun.** The stride screening reproduced stage 1 exactly, but with code
    before R-417. The rerun checks on the GPU that B = 0 is still the stage-1 model, and it
    keeps every contrast within one run.
  - **Readout rule, fixed before any score.**
    - For each B > 0, take the cluster-weighted median of the 60 paired fold-0 differences
      against B = 0.
    - B joins if that median is at least −0.01 (δ of M-17).
    - The frozen values are {0} plus every value that joins.
    - Other statistics are reported but not used to choose.
  - **Disclosure.** The axis was proposed and adopted with the stage-1 and stride scores
    known.
  - **Not tested.** The interaction with stride 2 and 3 is not tested.
- **Pins.**
  - E15 study v2 (`b9daf224…`);
  - the training contract, the dependency manifest, and the screening sample;
  - the stage-1 plan (`bb1aa87e…`);
  - the stride screening contract (`ebd92c93…`) and its plan (`6dd3aa56…`).
- **Tests.** `tests/test_capsprom_global_recon_residual_screening_v1.py` (4 tests) checks:
  - the pins;
  - that the configurations are the bases with only the blocks changed, and that each block
    adds 6F² + 2F;
  - that the runner passes the blocks;
  - that the contract loads as an E15 contract and opens no gate.
- **Pending.**
  - Owner approval.
  - A release, and the GPU order behind E8 and E16.
  - The readout script.
  - The E15 contract v3.
  - The E16 residual screening.

## R-420 · 2026-12-01 · E15 targeted residual stem screening approved

- **Approval (project owner, 2026-12-01, "Approve it").** The owner approved the contract
  drafted in R-419 as written.
- **Contract.** `configs/capsprom_global_recon_residual_screening_v1.yaml` (`d5313805…`, LF)
  is now `design_approved_execution_blocked`.
  - `owner_study_approval` is true; `screening_enabled` and `search_enabled` stay false.
  - Only the header, the pending list, and that gate changed. The configurations, pins, and
    readout rule are those of R-419.
- **Tests.** The contract test now checks the approved gates and that the screening gate
  stays closed without a release.
- **Pending.**
  - A bounded release for bioserver03, with the GPU order after the E8 routing ablation and
    the E16 screening (R-407), unless the owner decides otherwise.
  - The readout script.
  - The E15 contract v3.
  - The E16 residual screening.

## R-421 · 2026-12-01 · Efficient CapsProm local search study proposed (not approved)

- **Request (project owner, 2026-12-01).** Whether a network whose own stem and training
  settings are optimized from the start could do better than the Efficient arms at the lock,
  then "Sim, redija a proposta do estudo".
- **Proposal.** `specs/efficient_capsprom_local_study_proposal.md`: a TPE search for an
  Efficient CapsProm with the G3 local protocol (K = 50, S = 10, fold pruning, seed 42, rule B
  lock), then a refit with seeds 42 to 44 against the reused Q0 jobs of the pilot Q v2 plan
  under the pilot rule (δ = 0.01), with a predeclared parsimony reading and a seeds-43-44
  sensitivity.
- **Recommended answers to the open decisions.** Model S2g (stable with the number of
  primary capsules, R-397, R-409); the G3 frozen ranges with the learning rate widened to
  1e-4 to 1e-3, log scale, and no new axes (parity with G3; the residual stem axis stays out
  of the local setting, R-416); the three pilot-P datasets as a screen; homegpu01, the host
  of the anchor jobs. Rough cost 8 to 19 h before pruning.
- **Limits recorded.** Forking paths (the choice follows pilots Q and S on the same
  datasets), the narrower screening history of the G3 space, and the P. putida ceiling
  (R-418).
- **State.** No contract, code, release, or run.
- **Equivalence check (2026-12-01).** E15 ended with exit 0 at 11:46Z (180 of 180 fits), and
  `check` ran from 11:46:53Z to 11:48:17Z with exit 0. Arm D, rerun on fold 0, seed 13,
  reproduced the pinned stage-3 plan state exactly (`identical: true`, MCC difference 0.0):
  C. pneumoniae best epoch 8, MCC 0.8047; E. coli σ70 8, 0.7612; P. putida KT2440 6, 0.4195.
  The stage-3 reuse as arm D therefore holds. `epochs` started at 11:48:17Z; at 15:44Z, 780 of
  1,800 U inner folds were complete and 156 final fits ready.

## R-422 · 2026-12-01 · Efficient CapsProm local search approved; study contract and driver written

- **Approval (project owner, 2026-12-01, "Aprovar recomendadas").** The recommended answer to
  every open decision of R-421: D1 model S2g (`capsprom_effcaps_pool_gain`); D2 the G3 frozen
  ranges with the learning rate widened to 1e-4 to 1e-3, log scale, no new axis; D3 the three
  pilot-P datasets; D4 homegpu01.
- **Contract.** `configs/efficient_capsprom_local_study_v1.yaml` (`89b91d08…`), search gate
  closed. The search protocol and training rules are those of the local G3 study (K = 50,
  S = 10, sampler seed 20261110, fold pruning at rungs 2 and 4, seed 42, 50 epochs, patience
  15, rule B lock); the routing axes are fixed at one value because S2g does not read them.
  The refit with seeds 42 to 44 and the readout against the pilot Q v2 Q0 jobs are written
  into the contract as the plan of a later stage with its own contract.
- **Code.** `capsprom.efficient_local`: `EfficientSearchSpace` (the CapsProm space with the
  trainable-parameter count of the Efficient model, so rule B ranks S2g sizes) and
  `EfficientStudy` (the G3 `LocalStudy` with the model swapped through `ReconFit.adjust`);
  `scripts/run_efficient_local_study.py` (`search`, `report`) on `search.py`. The G3
  driver and the CapsProm space are unchanged.
- **Tests.** `tests/test_efficient_local_study_v1.py`: the protocol equals the G3 local
  study's; the space differs from the G3 frozen space only in the learning rate and the fixed
  routing axes; at both corners of the space (the largest N included) the counted parameters
  equal the built model's and the model gives finite scores; the fit swaps only the model.
- **State.** No release, snapshot, or run. The proposal records the approval.

## R-423 · 2026-12-01 · E16 targeted residual stem screening drafted (design only)

- **Request.** The owner asked for a draft of the E16 residual screening contract, the twin
  of the E15 contract required by the symmetry decision of R-416.
- **Contract.** `configs/cnn_global_recon_residual_screening_v1.yaml`, status
  `draft_pending_owner_approval`, every gate false.
  - **Twin of E15.** Values, block, folds, seed, epoch rule, control rerun, and readout rule
    are those of the E15 twin (R-419, R-420). B joins if the cluster-weighted median paired
    fold-0 difference against B = 0 is at least −0.01. The weights are divided by the number
    of members.
  - **Members.** The lean set E_lean that `scripts/analyze_e16_screening_rule_a.py` reports
    on the completed E16 stage-1 plan, each member at its stage-1 values.
  - **CNN blocks.** Width is the first layer's filters. The blocks sit after the first
    layer's ReLU and before its pooling (R-417).
  - **Size.** 90 fits per member.
- **Difference from E15.** The E16 stage-1 screening has not run (R-407). The members and the
  rule are therefore fixed before any E16 score exists. The contract has no configurations
  block yet.
- **Completion.** Once the readout exists, these are written from it:
  - the configurations;
  - the stage-1 plan hash;
  - the parameter counts;
  - the fit count.

  The owner approves the completed contract.
- **Independence.** The E16 result is read by its own rule. It does not depend on which
  values joined in E15.
- **Tests.** `tests/test_cnn_global_recon_residual_screening_v1.py` (3 tests) checks:
  - the pins, which agree with E16 v2;
  - that values and rule equal the E15 twin;
  - that the contract loads as an E16 contract without configurations and opens nothing.
- **Size (owner decision, 2026-12-01, "No cap").** Every member of E_lean is screened, as in
  E15. E_lean has at least the 8 smallest members of E, or all of E if E is smaller. With 8
  members the screening is 720 fits, about four times the E15 screening; it can be more.

## R-424 · 2026-12-01 · Efficient CapsProm search: homegpu01 run folder prepared; release drafted

- **Request (project owner, 2026-12-01, "Prepare o release do estudo Efficient").**
- **Run folder.** `/home/lauro/capsprom_runs/efficient_capsprom_local_study_v1` on homegpu01
  (11 MB): code at commit `0de0f42` (`SNAPSHOT_COMMIT`), exported as an LF git archive (no
  carriage return); the six contract-v2 training files and fold manifests of the three
  datasets copied from the workstation, SHA-256 equal to the materialization record. No test
  file is in it.
- **Dry check on the host, no training.** The study loaded (contract `89b91d08…`, 3 datasets,
  10 search dimensions), `check_materialized` passed, the space decoded, the search gate
  refused to open without a release, and `report` listed 0 trials per study. Environment
  capsprom-py313-torch2130-cu126 with Optuna 5.1.0, the Optuna version of the G3 search
  environment on bioserver03; the GPU was idle.
- **Release draft.** `configs/efficient_capsprom_local_study_v1_search_release_v1.yaml`,
  status `draft_pending_owner_authorization`, `search_enabled` false: search only, at most
  750 fits, homegpu01, launched with `setsid nohup` and an atomic exit-code file, resumable
  from the ledgers if the intermittent host stops. A test checks that it pins the study
  contract and its inherited files, lists only the search gate, and that the draft fails
  `check_release`.
- **State.** Nothing trained; no gate opened.

## R-425 · 2026-12-01 · Efficient CapsProm search release authorized; search launched on homegpu01

- **Authorization (project owner, 2026-12-01, "Autorizar o release").**
  `configs/efficient_capsprom_local_study_v1_search_release_v1.yaml` set to `authorized` with
  `search_enabled: true` in commit `ee37624` (SHA-256 `5a8d8322…`).
- **Run folder.** The committed release was copied to `configs/` of
  `/home/lauro/capsprom_runs/efficient_capsprom_local_study_v1` (same hash);
  `SNAPSHOT_COMMIT` reads `0de0f42` and `release ee37624`. `EfficientStudy.gate` accepted the
  release on the host (returned `5a8d8322…`).
- **GPU.** Before the start the GTX 1080 showed 0 % use and 623 MiB, with no compute process
  and no CapsProm process on the host.
- **Launch.** 16:02:00 UTC, `logs/run_search.sh` under `setsid nohup`
  (`CUBLAS_WORKSPACE_CONFIG=:4096:8`; the command of the release), PID 23215; log
  `logs/search.log`; atomic exit-code file `logs/exit_code`. Registered in
  `manifests/remote_jobs.json` as `efficient-capsprom-local-study-v1-search`.
- **First fits.** Trial 0 of Chlamydophila (filters 320, kernel 9, 36 primary channels of
  dimension 9, primary kernel 7 and stride 2, learning rate 6.215e-4, batch 64; 473,366
  parameters) ran as `capsprom_effcaps_pool_gain` (model name in each fold's state). Fits run
  in seconds on this dataset, faster than the release estimate; the larger datasets will take
  longer.

## R-426 · 2026-12-01 · E15 residual stem screening release drafted

- **Request.** The owner asked for a draft of the release for the E15 targeted residual
  screening (contract approved in R-420).
- **Release.** `configs/capsprom_global_recon_residual_screening_v1_release_v1.yaml`, status
  `draft_pending_owner_authorization`, every gate false. It follows the stride screening
  release (R-389, R-393).
  - **Scope.** It pins the contract (`d5313805…`), E15 v2 (`b9daf224…`), and the training
    contract.
  - **Run.** 180 fits on bioserver03, CUDA, with the same allocator, folds, seed, and epoch
    rule. The estimate is 2 to 3 h, rough.
  - **Start condition.** The GPU is free, and no process runs from the run folder. On
    2026-12-01 the E8 routing ablation holds the GPU, and the E16 screening launcher waits
    in the same folder. This release starts after both, unless the owner sets another order.
  - **Code.** The release needs a tree at or after R-417 (`b9d3bc2`). The folder holds
    `11175e8`, which lacks the residual code. The new tree can only be sent once the folder
    is idle.
  - **New check.** Before the launch, the largest arm (s20 with two blocks, 3.48 M
    parameters) gets a one-batch forward and backward on the host GPU. If it does not fit in
    memory, the run does not start.
- **Tests.** One test added to `tests/test_capsprom_global_recon_residual_screening_v1.py`,
  on the stride release pattern. It checks:
  - that the release pins this contract and E15 v2;
  - that its fit count is 180;
  - that a draft opens nothing;
  - that the release would open only the screening gate.
- **Pending.**
  - Owner authorization.
  - The readout script, needed after the return.
  - The E15 contract v3.

## R-427 · 2026-12-01 · E15 residual stem screening release authorized (not launched)

- **Authorization (project owner, 2026-12-01, "Authorize it").** The owner authorized the
  release drafted in R-426:
  - file `configs/capsprom_global_recon_residual_screening_v1_release_v1.yaml`
    (`99c41da6…`, LF), status `authorized`;
  - it opens only `screening_enabled` of the residual screening contract (`d5313805…`): 180
    fits on bioserver03.
- **Not launched.** The start condition of the release does not hold yet:
  - the E8 routing ablation (R-396) holds the GPU;
  - the E16 stage-1 screening launcher (R-407) waits in the same run folder.

  The launch needs the folder idle, a code tree at or after `b9d3bc2` sent as a verified
  LF archive, the data precheck, and the one-batch memory check of the largest arm.
- **Tests.** The release test takes its authorized branch: only the screening gate is open,
  and `ReconStudy.gate` accepts the release.
- **Pending.**
  - The launch, once E8 and the E16 screening have ended.
  - The readout script.
  - The E15 contract v3.

## R-428 · 2026-12-01 · Readout script for the E15 residual stem screening

- **Request.** The owner asked for the readout script of the E15 residual screening (contract
  R-419, R-420; release R-427).
- **Script.** `scripts/analyze_e15_residual_screening.py` applies the readout fixed in the
  contract, unchanged. It reuses `weighted_median` and δ from the stride readout (R-395) and
  `mcc_table` and `sign_test` from the G3 v3 analysis.
  - It checks the pinned stage-1 plan, the plan identity, and the E15 v2 hash, and refuses a
    plan with any job that did not complete.
  - **Controls.** It compares the 60 B = 0 controls with their stage-1 scores.
  - **Admission.** For B = 1 and 2 it takes the cluster-weighted median of the 60 paired
    differences against B = 0. A value joins at −0.01 or above, and each value is judged on
    its own.
  - **Reported, not used to choose.** The unweighted median, the change in trial score per
    base, the count of positive and zero pairs, the sign test, and the parameter ratio.
  - **Proposed space.** The approved v2 frozen space, with `stem_residual_blocks` added only
    if a value joins. `e15_v3_needed` says whether a contract v3 is needed.
  - **`--mlflow`.** With this option it reads the returned MLflow store read-only and adds the
    median best epoch and the median wall time per configuration. Only finished runs are
    read.
- **Check on real data.** `fit_costs` ran on the returned stride-screening store (R-405) and
  read 30 finished fits per configuration; for example, `s20` had a median best epoch of 6.5
  and a median of 24.4 s per fit.
- **Tests.** `tests/test_analyze_e15_residual_screening.py` (4 tests) checks:
  - admission on a synthetic plan built from the stage-1 scores;
  - the case where no value joins;
  - the refusals;
  - `fit_costs` on a small store with one failed run.

  The plan tests skip without the local stage-1 plan.
- **State.** The screening has not run. No test partition is read.

## R-429 · 2026-12-01 · E15 study contract v3 drafted (pending the residual readout)

- **Request.** The owner asked for a draft of the E15 study contract v3, which adds the
  residual stem axis (R-416) to the frozen global space.
- **Contract.** `configs/capsprom_global_recon_study_v3.yaml`, status
  `draft_pending_residual_readout`, every gate false.
  - **Source.** A copy of v2 (`b9daf224…`).
  - **Changes from v2:**
    - the header;
    - a marked place for `stem_residual_blocks` in `stage_2_search.frozen_space`;
    - a `residual` entry and an owner note in `frozen_space_source`;
    - output paths under `outputs/capsprom_global_recon_study_v3`;
    - the pending list.
  - **Unchanged.** Every other frozen range, trial 0 (the reference stays outside), K, S,
    pruning, lock, stage 3, and inference are those of v2.
- **Why it cannot be approved yet.** The admitted values come from the residual screening
  readout (R-427, R-428), which has not run. Until then, the stage-2 space in the draft is
  v2's.
- **Completion.** The readout fills in the values and their source (plan hash and medians).
  - If no value joins, v3 is not needed and stage 2 runs on v2.
- **New pending items.**
  - An E15-3 lock with blocks needs a matched CNN with the same blocks. The D3 text of the
    E16 successor must say so.
  - The E16 lock now also waits for the E16 residual screening (R-423).
- **Tests.** `tests/test_capsprom_global_recon_study_v3.py` (2 tests) checks:
  - that v3 supersedes v2 by hash and changes only the allowed blocks;
  - that any residual values are a subset of {0, 1, 2} starting at 0;
  - that the draft loads with a valid space and opens nothing.

## R-430 · 2026-12-01 · Pilot R complete, returned, and decided (F-226)

- **End.** The run started in R-381 wrote exit code 0 at 2026-12-01T10:33:39Z. The plan shows
  225 of 225 fold jobs completed, and the log has no traceback. Wall time was 1 h 43 min.
- **Decide and diagnose.** Both ran on the host at about 16:45Z (`diagnose` on CPU, so the
  GPU held by E8 was not shared). Copied to `outputs/remote_snapshots/modeling_pilot_r_v1/`
  and checked against the host's `logs/return.sha256`:
  - `plan_state.json` `233ea3ca…`;
  - `decide.json` `b89e69ad…`;
  - `diagnose.json` `2f5a53c0…`;
  - `run.log` and `exit_code`.

  Checkpoints stay on the host.
- **Result (F-226).** No arm is promoted. Values are median paired differences over seeds of
  the 5-fold mean validation MCC, listed as C. pneumoniae / E. coli / P. putida:
  - R2 − R0: −0.015 / −0.013 / +0.008. R2 has 0.71 of R0's parameters.
  - R3 − R0: −0.011 / −0.175 / −0.153.
- **Readings only.**
  - R1 (RC augmentation) − R0: −0.056 / −0.045 / −0.121.
  - R2 − R1: +0.034 / +0.024 / +0.124.
  - R3 − R2: +0.003 / −0.154 / −0.163. R3 has the lock's capacity, but two of three seeds
    fall to about 0.64 on E. coli and to 0.24 to 0.33 on P. putida. At the lock's learning
    rate and batch size the doubled stem trains poorly; nothing was re-tuned, as the contract
    says.
  - R4 (invariant head) − R2: −0.023 / −0.040 / −0.119.
- **RC diagnostic (R0 / R2).** Mean |score(x) − score(RC(x))| on validation rows:
  0.227 / 0.228, 0.162 / 0.163, 0.173 / 0.151. Positives score higher as given than as their
  RC (+0.26, +0.22, +0.12 for R0), and negatives are near zero. The labels carry orientation:
  promoters are scored as oriented windows. That fits R1 and R4 losing, since both remove
  orientation.
- **Reading.** RC weight sharing keeps MCC within about 0.015 of the lock with 29% fewer
  parameters, but by the P rule kept for this pilot (R-340) a smaller arm that is not worse
  is reported, not promoted. Pilot R is an exploratory null. Per the contract it is not
  expanded, and no E8-form ablation follows from it. These are inner-validation MCCs, never
  reported as performance.
- **Registry.** `modeling-pilot-r-v1` is now `completed`.
- **Retention.** The host copy of the three training files stays in the run tree until the
  owner decides otherwise (release retention rule).
- **State.** No test partition was read; no gate changed.

## R-431 · 2026-12-01 · E16 study contract v3 drafted with D3 updated (pending the E16 readouts)

- **Request.** The owner asked for a draft of the successor of the E16 contract with an
  updated D3.
- **Contract.** `configs/cnn_global_recon_study_v3.yaml`, status `draft_pending_e16_readouts`,
  every gate false. It is a copy of v2 (`c1e7dc5e…`) with three changes.
  - **D3 (G2a).** Layer 1 is X's stem, followed by X's `stem_residual_blocks` residual stem
    blocks, the same block as in X. Because layer 1 has no pooling, the blocks sit where they
    sit in X, so the matched CNN differs from X only in the routing and the head. The other
    fields of D3 are unchanged. For E4, where no local lock has blocks, nothing changes.
  - **Space.** It gains the residual stem axis, B ∈ {0, 1, 2}, after the first layer's ReLU
    and before its pooling (R-416, R-417). It is screened by the targeted residual screening
    (R-423), not by the stage-1 sample.
  - **Stage 2.** There is a place for the frozen CNN space, with two PENDING sources: the
    rule A readout of the E16 stage-1 screening (with the starting-trial extension) and the
    residual readout.
- **Unchanged.** The outputs go under `outputs/cnn_global_recon_study_v3`, and the v2 stage 1
  is not rerun. The stage-1 sample, K, S, the lock, stage 3, and inference are v2's.
- **Why it cannot be approved yet.** Neither the E16 stage-1 screening (queued, R-407) nor
  the E16 residual screening has run.
- **Choice made here.** D3, the axis, and the frozen space are in one successor rather than
  two. This avoids a v4 that would only add the space. If the owner wants D3 approved before
  the readouts, it can be split off.
- **New pending item.** There is no D3 builder in code yet. When one is written, it copies
  `stem_residual_blocks` from X.
- **Tests.** `tests/test_cnn_global_recon_study_v3.py` (2 tests) checks:
  - that v3 supersedes v2 by hash and changes only the allowed blocks;
  - that D3 differs from v2 only in its architecture text, which names the blocks;
  - that the draft keeps the v2 sample, has no frozen space, and opens nothing.

## R-433 · 2026-12-01 · Worker fix deployed; homegpu01 SSH at logon; pilot Q v2 checkpoint placed

- **Request (project owner, 2026-12-01).** "Resolva os itens 1 e 2", then "Item 3: Coloque no
  lugar correto. item 4: Investigar mais".
- **Worker fix deployed (item 1).** `src/capsprom/distributed/worker.py` at commit `1593676`
  (R-393; SHA-256 `806815ff…`) replaced the earlier file (`e4dc9996…`, commit `7697d68`)
  by atomic rename on both hosts: the coordinator code copy
  `/mnt/nupeb/dprom/coordinator/code/src` on bioserver03 and the editable checkout
  `/home/lauro/workspace/capsprom/src` on homegpu01. Hashes checked on both; the import of
  `returned_files` works in each host's interpreter. Only `worker.py` changed; the
  coordinator, gate, and unit modules are unchanged. The running Efficient CapsProm search
  on homegpu01 (PID 23215, R-425) does not import the worker module.
- **homegpu01 SSH at logon (item 2).** Windows forwards `10.0.0.60:22` to the WSL port
  2222; `ssh.socket` (systemd) is not enabled and `sudo` needs a password. A Windows user
  task `CapsProm WSL SSH` (trigger at logon of the desktop user; no time limit; one
  instance) runs `wsl.exe -d Ubuntu -u root --exec systemctl start ssh.socket` and then
  `wsl.exe -d Ubuntu --exec sleep infinity` in a hidden PowerShell. Started once by hand:
  the task is running, `sleep infinity` is alive, `ssh.socket` is active. Not tested across
  a reboot; the host is reachable only after the Windows user logs on. Documented in
  `docs/development_environment.md`.
- **Checkpoint placed (item 3).** The archived `best.pt` of P. putida Q2 seed 44 fold 4
  (R-391, `c2cd67f2…`) was copied, under the campaign lock, into its folder in
  `/mnt/nupeb/dprom/modeling_pilot_q_v2/out/units/…/fold-4/` and recorded in
  `file_owners.json` for that unit (1,080 entries). Its epoch (6) equals the fold's
  `best_epoch` in `result.json`. The archive copy is kept.
- **Q1 (item 4).** Already investigated by another session: R-397 found that Q1 fails through
  the unbounded vote sum over 767 to 1,764 primary capsules, which saturates class capsule 0,
  and that the attention does no routing in Q3; pilots S, S v2, and S v3 (R-398 to R-418)
  corrected both faults without promotion, and the Efficient CapsProm local search (R-422,
  R-425) is running. No new analysis was made here.

## R-432 · 2026-12-01 · D3 matched-CNN builder with residual stem blocks

- **Request.** The owner asked for the D3 builder with residual blocks (rule D3 as updated in
  the E16 v3 draft, R-431).
- **Code.** `src/capsprom/models/matched_cnn.py`.
  - **`d3_config(X, dense)`** builds two layers:
    - layer 1 is X's stem (filters, kernel, stride 1, no pooling) with X's
      `stem_residual_blocks`;
    - layer 2 is X's primary convolution as a plain ReLU convolution with
      `primary_channels × primary_dim` filters, `primary_kernel`, and `primary_stride`, no
      pooling.

    The head is the CNNProm head.
  - **`matched_cnn(X)`** is the primary D3 reading. It takes the integer dense width whose
    total trainable parameters are closest to X's, with ties going to the smaller width. The
    count is linear in the width, so the width is solved directly and its neighbours are
    checked. `matched` says whether the total is within 5% of X; if not, E15-3 or E4 for that
    pair is descriptive.
  - **`sensitivity_cnn(X)`** is the same architecture with dense 128.
  - **Not covered.** Training settings come from X and are not built here.
- **Check.** On the reference X (`configs/capsprom_basic_canonical_gpu_execution_v4.yaml`),
  the builder reproduces E16's `matched_reference` trial: dense 32, 869,986 parameters against
  X's 869,888.
- **Tests.** `tests/test_matched_cnn.py` (4 tests) checks:
  - the reference;
  - that with B = 1 and 2 the blocks are carried, and that the width is the closest one
    among its neighbours;
  - the matched flag and the dense-128 sensitivity.
- **Updated.**
  - Section 7 of `specs/g3_residual_stem_axis_proposal.md`.
  - The pending list of the E16 v3 draft (`configs/cnn_global_recon_study_v3.yaml`), which
    has no state file and no approval.
- **Not done.** No runner path for the matched CNN yet; the stage-3 contract uses the builder.

## R-434 · 2026-12-01 · Pilot R: fold collapses drive the arm differences (diagnostic, no training)

- **Request (project owner, 2026-12-01).** Investigate the pilot R results (R-430) further and
  find possible improvements to the strategy.
- **Sources (read only).** The returned `plan_state.json` (`233ea3ca…`) and `decide.json`; the
  225 fold `state.json` files on bioserver03 under
  `/mnt/nupeb/dprom/modeling_pilot_r_v1/repo-999aa5b/outputs/modeling_pilot_r_v1/units`
  (per-epoch validation MCC, class-capsule norms, training loss); the pilot Q v2 decide report
  (R-390). No training row and no test file was read, and nothing was trained. Post hoc and
  descriptive: the promotion decision of R-430 stands.
- **Collapsed folds.** 12 of 225 folds end with best validation MCC 0. The constant
  predictor's training loss never falls: about 0.37 to 0.40 on C. pneumoniae and P. putida,
  and 0.089 on E. coli. By arm: R0 1, R1 0, R2 2, R3 7, R4 2. R3 also has one partial fold
  at 0.10. Every collapse is a run that never left the constant predictor; none is a model
  that learned and then degraded.
- **Saturation at epoch 1.** In 106 of 225 folds a class capsule has a mean validation norm
  above 0.99 after epoch 1. Of those, 96 recover: MCC first exceeds 0.05 at epoch 2 to 30
  (median about 6). The other 10 stop at the patience limit still at MCC 0. This is the
  squash saturation that R-397 found for pilot Q's Q1: an unnormalized sum of about 770 to
  1,760 votes per class capsule. It appears in every arm, the anchor included.
- **Arm differences without collapses.** These are paired fold differences, keeping only folds
  where neither arm collapsed, as the median over seeds (C. pneumoniae / E. coli /
  P. putida):
  - R2 − R0: −0.021 / −0.013 / +0.008, almost unchanged from R-430;
  - R3 − R0: −0.011 / −0.007 / +0.000, against −0.011 / −0.175 / −0.153 with collapses;
  - R1 − R0: −0.065 / −0.045 / −0.121;
  - R4 − R0: −0.053 / −0.046 / −0.121.

  R3's loss in R-430 is entirely collapses. A capacity-matched RC network ties the lock. RC
  weight sharing gains nothing, but it costs little: R2 runs at 0.71 of the parameters.
- **Noise floor.** On R0's non-collapsed folds, the median SD across seeds is 0.038 on
  C. pneumoniae, 0.007 on E. coli, and 0.010 on P. putida. On C. pneumoniae, three seeds
  cannot resolve δ = 0.01.
- **Reproducibility across pilots.** R0 and pilot Q v2's Q0 share the lock, seeds, folds, and
  environment, but ran on different GPUs (RTX 3060 against GTX 1080). The C. pneumoniae seed
  means swap: Q0 0.641 / 0.805 / 0.807 against R0 0.808 / 0.642 / 0.800. A collapse fell on
  seed 42 in Q and on seed 43 in R. Whether a fold collapses is not fixed by the seed across
  hardware, and one collapse moves a seed mean by about 0.16.
- **Orientation.** R1 and R4 lose with or without collapses, and the RC diagnostic of R-430
  shows oriented positives. The labels reward orientation, so invariance and RC augmentation
  are the wrong prior for these windows.
- **Improvement options (none adopted; each needs an owner decision and, for a run, a new
  versioned contract).**
  1. Fix the shared failure first: bound the vote sum (scale by the number of primary
     capsules), or add a deterministic restart when validation MCC is still 0 after k
     epochs. This also concerns the G3 locks, since R0 collapses too.
  2. Make pilot comparisons robust to it: report the collapse rate as its own measure, use
     more seeds on small datasets, or compare on paired non-collapsed folds as a prespecified
     secondary reading.
  3. Retest R3 only after (1), or with a learning rate scaled to the doubled stem. As run, it
     confounds capacity with instability.
  4. An oriented equivariant variant, with mixed regular and irreducible (sign-flipping) RC
     channels (Mallet and Vert 2021), could keep RC sharing in the stem and still let the
     head read orientation. Exploratory only; R2 already shows no gain at this size.
- **State.** No contract, gate, run, or result changed.

## R-435 · 2026-12-01 · Readout script for the E16 residual stem screening

- **Request.** The owner asked for the readout script of the E16 residual screening (draft
  contract R-423).
- **Script.** `scripts/analyze_e16_residual_screening.py`, the E16 twin of the E15 readout
  (R-428). It reuses `readout`, `variant`, and `fit_costs` from the E15 script, so the
  admission rule is the same code.
  - **Contract check.** It refuses the contract until it is completed. A completed contract
    has a configurations block and `inherits.e16_stage_1_plan_sha256`.
  - **Plan checks.** It checks the pinned E16 stage-1 plan and the plan identity.
  - **Members.** It reruns rule A (`scripts/analyze_e16_screening_rule_a.py`) on the stage-1
    plan. The contract's configurations must then be exactly the lean set with B = 0, 1, 2.
  - **Admission.** It compares the B = 0 controls with stage 1. For B = 1 and 2 it takes the
    weighted median of the paired differences, with each dataset's cluster weight divided by
    the number of members. A value joins at −0.01 or above.
  - **Proposed space.** The rule A space with the starting-trial extension, with
    `stem_residual_blocks` added only if a value joins.
  - **Parameters.** It computes the parameter counts per member and B from the CNN space.
  - **`--mlflow`.** As for E15.
  - **`configurations(lean, sample)`** writes the configurations block that completes the
    contract.
- **Tests.** `tests/test_analyze_e16_residual_screening.py` (3 tests). They run on a
  synthetic E16 stage-1 plan in which `c05` and `c10` lead, so the lean set is those two, and
  on a completed copy of the contract written to a temporary folder. They check:
  - that the draft is refused;
  - admission (B = 1 joins, B = 2 does not), the proposed space, and 6F² + 2F per block;
  - the refusal of a wrong member list or a wrong stage-1 plan.
- **State.** Neither E16 screening has run. No test partition is read.

## R-436 · 2026-12-01 · CapsProm fold collapse: inventory and investigation proposal

- **Request (project owner, 2026-12-01).** Move toward a fix for the MCC-0 folds of R-434, and
  leave records for investigating their causes.
- **Inventory.** `scripts/inventory_mcc0_fits.py` lists every fit with best validation MCC below
  0.05 in the returned plans under `outputs/remote_snapshots`. The record
  `manifests/provenance/capsule_mcc0_inventory_v1/inventory.json` (`158c304b…`) gives, for each
  fit, its source file hash, path, and identifiers. Counts:
  - LR x batch sweep: 22 of 720;
  - G3 screenings v1, v2, v3: 8, 3, and 9;
  - G3 local final: 11 of 1,800, all on inner folds (the lock search history), on 7 datasets;
  - E15 stage-1 screening: 8 of 1,920;
  - pilot Q v2: 21 of 270;
  - pilot R: 12 of 225;
  - zero in G1 (CNNProm), pilots P, S v2, and S v3, the stride screening, and the final-fit
    strategy pilot.

  Every collapsed fit of the G3 final, the sweep, and pilot R stopped at best epoch + 15.
- **Code read.**
  - `DynamicRoutingCapsules` sums the coupled votes of all primary capsules without
    normalization before the squash.
  - While MCC ties at 0, the `improved` rule of `neural_training` counts only a lower
    validation loss, so a plateau at 0 uses up the patience.
- **Proposal.** `specs/capsule_collapse_investigation_proposal.md` sets out four hypotheses:
  - squash saturation;
  - patience spent on the plateau at 0;
  - learning rate and stem scale;
  - hardware order of floating-point sums.

  It also lists four read-only checks (A to D) and four candidate fixes:
  - F1: a bounded vote sum;
  - F2: a seeded restart;
  - F3: patience counted from the first nonzero MCC;
  - F4: learning-rate warm-up.

  A first pilot would take the collapse rate as its primary measure.
- **Test.** `tests/test_inventory_mcc0_fits.py`.
- **State.** Nothing was trained, and no contract, gate, or result changed. Each fix needs an
  owner decision and new versioned contracts.

## R-437 · 2026-12-01 · E16 residual stem screening release drafted (on a draft contract)

- **Request.** The owner asked for a draft of the release for the E16 residual screening.
- **Release.** `configs/cnn_global_recon_residual_screening_v1_release_v1.yaml`, status
  `draft_pending_owner_authorization`, every gate false. It follows the E15 residual release
  (R-426, R-427).
  - **Pins.** E16 v2 (`c1e7dc5e…`), E15 v1, and the training contract.
  - **Launch checks.** As for E15: the CUDA allocator, the code tree at or after `b9d3bc2`,
    the data precheck, and the one-batch memory check. Here the memory check is for the
    member with the widest first layer at two blocks.
  - **Readout.** `scripts/analyze_e16_residual_screening.py` (R-435).
- **Draft on a draft.** The contract (R-423) has no configurations yet and is not approved.
  The contract hash, the configurations, the fit count (90 per lean member, at least 720
  with 8 members, no cap), and the time estimate are PENDING. They are filled in once the
  contract is completed from the E16 rule A readout and approved.
- **Start condition.** The E16 stage-1 screening is returned and read, the contract is
  completed and approved, and the GPU and the run folder are free. The E15 residual
  screening is queued before it; the order between them is the owner's.
- **Tests.** One test was added to `tests/test_cnn_global_recon_residual_screening_v1.py`. It
  checks the pins against the contract and, while the contract is a draft, that the release
  is PENDING and opens nothing. Even with its gate opened, the release is refused, both
  because the contract is not approved and because it targets a different contract hash.

## R-438 · 2026-12-01 · G3 local final fits: no final model sits at the constant predictor (check, no training)

- **Request (project owner, 2026-12-01, "Verifique a perda de treino dos fits finais do G3").**
  The 360 strategy-A final fits of `configs/capsprom_g3_local_final_v1.yaml` train on all
  training rows with no validation, so a collapse like those of R-434 and R-436 would show
  only at test. This check looks for one before any test step.
- **Sources (read only, bioserver03).**
  - The 360 final `state.json` files under
    `/mnt/nupeb/dprom/capsprom_g3_local_study_v1/outputs/capsprom_g3_local_final_v1/final`.
    They hold the per-epoch training loss only.
  - The 1,800 inner-fold `state.json` files of the epochs stage, which add per-epoch
    validation MCC.
  - The returned `plan_state.json` (`2a2c588c…`).

  No test file was read, and nothing was trained or loaded on a GPU.
- **Method.** Each final fit trains for its selected epoch E, the lower median of the
  same-seed fold best epochs. At epoch E, the inner folds of the same dataset and seed are
  split into learning folds (validation MCC above 0.05 at E) and stuck folds (at most 0.05).
  The final fit's last training loss is then compared with each group's median at E, and
  with its own first-epoch loss.
- **Result.** No final fit is at the constant-predictor plateau.
  - The last loss over the median learning-fold loss at E has a median of 0.93.
  - Stuck folds sit at 0.09 to 0.40, the plateau. Every final fit is far below the stuck
    loss of its own dataset and seed.
  - The last loss over the epoch-1 loss has a median of 0.10.
  - The two largest ratios, 0.82 (iPro-MP 17, seeds 29 and 173), have E = 2 and match their
    learning folds (0.1316 against 0.1318).
  - In 31 final fits, at least one same-seed inner fold was still stuck at E, with 2 of 5 at
    most. Each of these final fits trained like the learning folds.
  - Five fits were flagged for a closer look. All are far below the plateau:
    - C. glutamicum s71: 0.0015, against learning folds at 0.0002 and stuck at 0.392;
    - CNNProm B. subtilis s13 and s101: 0.017 and 0.009, with the loss down 95% or more;
    - iPro-MP 17 s29 and s173: as above.
- **Epoch selection.** The fold best epochs of the 11 collapsed inner folds (R-436) enter
  the lower-median rule. Without them, 3 of the 360 selected epochs would change:
  - M. tuberculosis s251: 10 → 8;
  - iPro-MP 15 s71: 4 → 3;
  - iPro-MP 23 s71: 8 → 6.

  The other 8 stay. This is noted for the collapse investigation; nothing is rerun.
- **Limit.** Training loss is indirect evidence. A direct check would score the training rows
  from each final checkpoint and confirm that neither class is predicted for every row. That
  needs no release (training rows only, CPU) but loads 6.4 GB of models; not done here.
- **State.** No contract, gate, run, or result changed.

## R-439 · 2026-12-01 · Literature review: Mallet and Vert 2021 against pilot R

- **Request (project owner, 2026-12-01).** Read the paper behind improvement option 4 of
  R-434 (an oriented equivariant variant), including its appendices and code. Record what
  carries over to pilot R.
- **Sources (read only).**
  - V. Mallet and J.-P. Vert, "Reverse-Complement Equivariant Networks for DNA Sequences",
    NeurIPS 2021: the proceedings PDF and bioRxiv 10.1101/2021.06.03.446953 v2 (appendices
    A.1 to A.6).
  - The code at github.com/Vincentx15/Equi-RC, commit `556b60ff` (2022-02-24):
    `pytorch_rclayers.py` and `pytorch_example.py`, read only and never run.
  - Nothing was written to the repository beyond this entry.
- **Theory.**
  - Every RC representation decomposes into `a` channels of type "+1" (invariant up to the
    position flip) and `b` channels of type "−1" (sign flip). The RCPS of pilot R arms R2 and
    R3 is the regular representation, one "+1" and one "−1" channel per pair in another basis.
  - Every equivariant linear layer is a convolution with
    κ(−x) = ρ_out(−1) κ(x) ρ_in(−1). In the irrep basis, the +1→+1 and −1→−1 blocks are even
    in x and the cross blocks are odd (Theorem 2). A.4 gives the reg↔irrep forms.
  - Pointwise nonlinearities (Theorem 3, proof in A.5): regular and "+1" channels allow any
    function. "−1" channels allow only odd functions. A bias is allowed only where the rows of
    ρ(−1) sum to 1, so "−1" channels carry none. An even function turns a "−1" channel into a
    "+1" channel.
  - Irrep batch norm forces zero mean on "−1" channels.
- **Experiments.**
  - The tasks are three binary TF ChIP-seq sets (Max, Ctcf, Spi1; GM12878) and four BPNet
    profile sets, all treated as RC-invariant by assumption.
  - The fraction of "+1" channels was tuned on validation over {0, ¼, ½, ¾, 1}: ¾ was best and
    0 was poor. k-mers were tuned over 1 to 4, and k = 3 was best.
  - Binary task. The validation-selected "best equivariant" beat RCPS by about the margin RCPS
    holds over the augmented standard CNN. Against the standard CNN that is about 0.3 % AUROC
    on full data and about 1 % with 1,000 training sequences. The selection mixes irreps with
    k-mer input, so the irrep share of the gain is not isolated.
  - Profile task. Irrep fell below RCPS on full data and was above it in the reduced setting.
  - An ensemble of two irrep models beat everything, including post hoc strand averaging.
  - A.6.1: RC augmentation helped their non-equivariant models. A.6.2: learning curves showed
    no faster convergence for the equivariant models.
- **Code.**
  - The convolutions have no bias.
  - Activation is ReLU on "+1" channels and tanh on "−1" channels.
  - The example uses 24 "+1" and 8 "−1" filters per layer.
  - The binary head (`IrrepConcatLayer`) symmetrizes the "+1" channels and antisymmetrizes the
    "−1" channels over positions before pooling and the dense layer. The output is therefore
    strand-invariant by construction.
- **Relevance to pilot R (reading, nothing adopted).**
  - The paper and the code target invariant prediction. Every gain they report is on tasks
    assumed RC-invariant, while pilot R's windows are oriented (F-226: R1 augmentation and the
    R4 invariant head lose 0.02 to 0.12). Their head and their best ratio, ¾ "+1", both push
    toward invariance. The literature prior for a gain on oriented promoter windows is weak.
  - Capsules fit the theory well. Squash depends only on the norm, so squash(Ds) = D·squash(s)
    for any signed diagonal or orthogonal ρ: it is equivariant for any mix of "+1" and "−1"
    components. Theorem 3 does not restrict it, because it is not pointwise. Routing agreement
    u·v is invariant when both vectors carry the same orthogonal ρ. The constraint sits in the
    ReLU stem: "−1" channels there need an odd activation and no bias, or the stem stays
    regular as in R2.
  - A design that would fit the oriented labels, this project's construction and not from the
    paper: read the class logit as c(x) + g(x), with c of type "+1" and g of type "−1". Then
    logit(x) − logit(RC x) = 2g(x), which splits the strand-free evidence from the oriented
    evidence that the R-430 diagnostic measures. Its value would be interpretive. The
    published effect sizes (≤ 1 % AUROC) are below pilot R's C. pneumoniae seed SD of 0.038
    MCC (R-434).
  - If a variant were tested, the paper's own controls suggest isolating the representation
    from the input encoding (no k-mers) and fixing the a/(a+b) ratio before the run.
- **Order.** Unchanged from R-434. The capsule collapse (R-434, R-436, R-438) comes first; an
  oriented irrep arm, if any, is a later small pilot under its own contract.
- **State.** No contract, gate, run, or result changed.

## R-440 · 2026-12-01 · G3 local final fits predict both classes on their training rows (check, no training)

- **Request (project owner, 2026-12-01, "Faça a checagem").** The direct check left open in
  R-438: score the training rows with each final model, on the host.
- **Run.** `scripts/check_g3_final_training_predictions.py` (test
  `tests/test_check_g3_final_training_predictions.py`) ran on bioserver03 in
  `/mnt/nupeb/dprom/capsprom_g3_local_study_v1`, from about 17:50Z:
  - CPU only (`CUDA_VISIBLE_DEVICES` empty, `nice 10`), so the E8 GPU run was untouched;
  - environment `capsprom-py313-torch2130-cu126`;
  - lock record `50df756e…`.

  It loaded the 360 strategy-A final checkpoints and scored every row of each dataset's
  contract-v2 training file. The host copy of the script (`63e8215e…`) differs from the
  committed file only in its docstring's log number. No test file was opened, and nothing was
  trained.
- **Return.** `result.json` (`c8fa753f…`), `run.log`, and `exit_code` (0) were copied to
  `outputs/remote_snapshots/capsprom_g3_final_training_check/` and checked against the host's
  `return.sha256`. The output folder is `/mnt/nupeb/dprom/capsprom_g3_final_training_check`.
- **Result.** None of the 360 final models predicts a single class.
  - The median training MCC is 0.969.
  - The lowest are the six iPro-MP 15 seeds, at 0.39 to 0.54: s71 0.391, s251 0.503,
    s293 0.507, s13 0.522, s211 0.528, s29 0.543. They predict 0.19 to 0.30 of rows
    positive, against a prevalence of 0.33.
  - Next come iPro-MP 17 s251 at 0.558 and s137 at 0.562.
  - These are the datasets with selected epochs of 2 to 4, so they are short fits, not
    collapses. iPro-MP 15 s71 is the fit whose epoch rose from 3 to 4 because of a
    collapsed inner fold (R-438).
- **Reading.** These rows were seen in training, so the MCC describes fit, never performance.
  This confirms R-438: the collapses of R-434 and R-436 reach the G3 final models only
  through epoch selection, in three fits. The G3 final models can go to the test step as
  they are, unless the collapse investigation changes the training rule.
- **State.** No contract, gate, run, or result changed.

## R-441 · 2026-12-01 · Stem ReLU of the G3 locks: no dead filters; collapsed folds have an inflated stem (diagnostic, no training)

- **Request (project owner, 2026-12-01).** Find whether the stem ReLU contributes to the
  collapse (R-434, R-436), the inactive primary capsules (F-223, R-356), and the inactive
  routing (R-397). This adds the stem's role to the investigation in
  `specs/capsule_collapse_investigation_proposal.md` and does not repeat it.
- **Run (read only, bioserver03, CPU, `CUDA_VISIBLE_DEVICES` empty).**
  - Script: `scripts/diagnose_g3_stem_relu.py`. It reuses the checkpoint loading of
    `scripts/diagnose_g3_primary_redundancy.py`.
  - Folder: `/mnt/nupeb/dprom/capsprom_g3_stem_relu_diag/`. Its `src`, `data`, and `outputs`
    are links into `capsprom_g3_local_study_v1` (code `4c5d34d7…`), run with
    `PYTHONDONTWRITEBYTECODE=1`. Nothing was written in the study folder.
  - Inputs: `locks.json` (`50df756e…`, copied from the R-356 folder) and the R-436 inventory
    (`158c304b…`).
  - Outputs: `result.json` (`24108831…`), `run.log` (`162e0a25…`), and `analysis.py`
    (`4d32f7af…`, the summary below). The script ran as `3e560bbc…`, which differs from the
    committed file only in the R number of its docstring.
  - Checkpoints:
    - the 360 strategy-A final checkpoints;
    - all 5 inner-fold `best.pt` of the 11 dataset-seed pairs that hold a collapsed inner
      fold (55 checkpoints: 11 collapsed, 44 siblings).
  - Rows: all rows of each contract-v2 training file. No test file was read, and nothing
    was trained.
- **Measures.**
  - Stem filters:
    - dead: the ReLU output is 0 on every row and position;
    - rare: active on under 1% of row-positions.
  - Stem activations: the zero share and the mean per-position norm over the filters.
  - Primary capsules: the mean pre- and post-squash norm, and the inactive share
    (post-squash norm below 0.1, as in F-223).
  - Routing, final iteration: the median class pre-squash norm `||s_j||` and the mean
    `|c - 1/2|`.

### Observed: the 360 final checkpoints

Values are medians, with quartiles and range.

- **Q1, dead filters.** There are practically none.
  - 0% (range 0 to 1.1%). Only 7 of 360 checkpoints have any dead filter, at most 5 of 448
    (iPro-MP 15).
  - Rare filters appear in 57 checkpoints, mostly at 0.3% to 5%. The highest values are in
    iPro-MP 15 (up to 34%), iPro-MP 06 (25%), CNNProm B. subtilis (14%), and iPro-MP 08
    (12.5%).
  - The stem is sparse but alive. The zero share is 0.78 (0.71 to 0.82; range 0.53 to
    0.97).
- **Q2, scale.**
  - Stem mean norm: 1.66 (1.39 to 2.00). Per filter (RMS): 0.095.
  - Primary pre-squash norm: 0.61 (0.45 to 0.84); post-squash norm: 0.26.
  - Class `||s_j||`: 2.2 (1.3 to 3.3). No final model is saturated.
  - Coupling deviation from 1/2: 0.004 (at most 0.013). Routing is inactive in every final
    model, as R-397 found for pilot Q.
  - Spearman correlations over the 360 checkpoints:
    - The stem RMS does not depend on the stem width (rho −0.02 with the filters).
    - The inactive share grows with the number of primary capsules (rho 0.78) and falls
      with the stem norm (rho −0.57). It rises with the stem zero share (0.50).
    - The pre-squash primary norm and the inactive share are nearly the same measure (rho
      −0.95).
- **Q3, link with F-223.**
  - The inactive share reproduces F-223 on all rows: median 0.12 in both, rho 1.00 with the
    256-row values.
  - The locks with the most inactive capsules (iPro-MP 17, 08, 04, 22; 0.52 to 0.70) have
    many primary capsules (1,742 to 2,457) and an ordinary stem (zero share 0.73 to 0.84, no
    dead filters).
  - Within a lock, across seeds, the median Spearman of the inactive share is 0.41 with the
    zero share and −0.38 with the stem norm.

### Observed: the collapsed inner folds

- **Q3, collapsed folds against their siblings.** Medians, collapsed (11) against siblings
  (44):
  - stem norm: 3.50 against 1.37. It is higher in 11 of 11 pairs, by a factor of 1.7 to 4.1.
  - stem zero share: 0.61 against 0.82. It is lower in 10 of 11; M. tuberculosis s251 is
    0.81 against 0.78.
  - primary pre-squash norm: 6.7 against 0.60.
  - inactive primary capsules: 0 against 0.12. This holds in all 11.
  - class `||s_j||`: 31 against 1.7. All 11 are at 12 or more, so the squash output is at
    least 0.993; all 44 siblings are at 2.9 or less.
  - coupling deviation: 0.015 against 0.002.
  - dead filters: 0 in 10 of 11; one filter in iPro-MP 15 s251 fold 0. Rare filters: 1.4%
    against 0%.

  At the lock level (36 locks), the inner-fold collapse count does not track any stem
  measure (|rho| ≤ 0.34, 7 locks with a collapse).
- **Q4, the residual block (code and synthetic input).**
  - `StemResidualBlock` computes `ReLU(h + conv_b(ReLU(conv_a(h))))`: the ReLU comes after
    the sum, with no normalization.
  - The G3 locks have `stem_residual_blocks = 0`, so the block is absent from every
    checkpoint above.
  - Synthetic check (local HEAD, `synthetic_growth.json` `98600f95…`, also in the host
    folder). It uses default initialization, 256 filters, kernel 9, 256 random windows, 10
    seeds, and 4 blocks. Median norm relative to the block input after blocks 1 to 4:
    - as implemented: 1.02, 1.05, 1.08, 1.10;
    - pre-activation, `h + conv_b(ReLU(conv_a(ReLU(h))))`: 1.03, 1.06, 1.10, 1.12;
    - no final ReLU: 1.03, 1.06, 1.10, 1.13.

    The scale grows slowly with the unnormalized residual sum. The ReLU after the sum
    slightly reduces that growth rather than causing it. Trained block weights were not
    measured, because no E16 checkpoint exists.

### Reading (hypothesis, not tested)

- **Dead filters are not the mechanism.** The stem ReLU does not kill filters in the G3
  locks. The sparsity of the ReLU tracks the inactive primary capsules only moderately. Those
  capsules follow the number of primary capsules more closely (F-223), and they are harmless
  for the collapse: the collapsed folds have none.
- **The collapse sits at the opposite end of the scale.**
  - In every collapsed fold, the stem is about 2.5 times larger and less sparse. The
    primary pre-squash norms are about 10 times larger, and the class capsules are deep in
    squash saturation.
  - This supports hypotheses 1 and 3 of the proposal: an unnormalized scale feeding an
    unbounded vote sum.
  - It does not show the direction. The inflated stem may be a cause, or a consequence of
    training after saturation. Only the best-epoch checkpoints were read.
- **Routing stays inactive** where the votes are weak (all final models) and is barely
  active where they saturate.

### Possible changes (proposals only)

Each would need a new versioned contract and the owner's approval. Nothing is proposed for
the G3 locks as they are.

- **Normalization or scale control in the stem.** For example, a per-channel normalization
  after the first convolution, or a fixed scale on the primary input. This is the change
  that matches the observed collapse signature, so it would be the first candidate. It
  complements F1 (a bounded vote sum) rather than replacing it.
- **LeakyReLU or GELU in the stem.** This would only address the sparsity and the rare
  filters. With no dead filters and no link between dead filters and collapse, it has low
  priority.
- **A pre-activation residual block** (E16, R-416). The synthetic check shows no less
  growth than the current block. If E16 goes on, a normalized variant matters more than
  moving the ReLU.

### Limits and state

- **Limits.**
  - The rows were seen in training, so this describes model structure, not performance.
  - There are 11 collapsed folds over 7 datasets.
  - The fold checkpoints are the stored best epoch.
  - The synthetic check uses default initialization only.
- **State.** No contract, gate, dataset, or result changed. Nothing was trained.

## R-442 · 2026-12-01 · Test step waits for the collapse fix

- **Decision (project owner, 2026-12-01, "Espere a correção do colapso antes do teste").** No
  test release is drafted until the CapsProm collapse investigation
  (`specs/capsule_collapse_investigation_proposal.md`, R-434, R-436, R-441) has chosen a fix
  and its effect on the training rule is known. This holds for the local setting (G0, G1, G3)
  too, although it does not depend on the global studies.
- **Reason.** The G3 final models are sound as they are: none predicts a single class
  (R-440). But a fix that changes the training rule or the epoch selection (R-438: 3 of 360
  epochs) would call for new G3 final fits before any test.
- **Consequence.** `test_evaluation_enabled` stays closed for every group. The G0 v2 final
  models (R-385) and the G3 final models stay on their hosts.
- **State.** No contract, gate, run, or result changed.

## R-443 · 2026-12-01 · Stem normalization proposal against fold collapse (spec, no run)

- **Request (project owner, 2026-12-01, "Escreva a proposta de normalização no stem como
  spec").** This turns the first proposal of R-441 into a specification.
- **Spec.** `specs/capsule_stem_normalization_proposal.md`.
  - **Change.** Per-channel `BatchNorm` after the first stem convolution, before the ReLU
    (arm N). A fixed-scale variant (N0) is offered as an alternative. The rest of the model
    and the training rule stay the same.
  - **Evidence.** R-441: no dead ReLU filters, and an inflated stem and saturated class
    capsules in all 11 collapsed G3 inner folds.
  - **Pilot.** A 2 x 2 design: R0, N, F1, and N + F1.
    - Datasets: the 4 with the most collapses.
    - Learning rate: the lock's, plus a stress setting at twice the lock rate.
    - 10 seeds x 5 inner folds, about 1,600 fits.
    - Primary measure: the collapse rate. Secondary: MCC among the folds that did not
      collapse, and the R-441 scale measures at epoch 1.
  - **Open questions.** It also proposes a decision rule and lists three open questions for
    the owner.
- **Collapse proposal.** `specs/capsule_collapse_investigation_proposal.md` lists this as
  candidate fix F5.
- **State.** Nothing was approved, versioned, implemented, or run. No contract or gate
  changed. The test step stays closed (R-442).

## R-444 · 2026-12-01 · Stem normalization: N0 chosen, stress setting accepted

- **Decision (project owner, 2026-12-01, "Use N0 e aceite a taxa de estresse").** This
  settles the first two open questions of `specs/capsule_stem_normalization_proposal.md`
  (R-443).
  - The arm is N0: `BatchNorm` after the first stem convolution, before the ReLU, with no
    learnable scale or shift.
  - The pilot's stress setting, at twice the lock learning rate, is accepted as its main
    source of power.
- **Spec.** It is updated to match.
  - The arms are R0, N0, F1, and N0 + F1.
  - The config field values are `none` and `batch_fixed`.
  - A new secondary measure is the per-channel running variance of the stem convolution.
- **Still open.** Whether the pilot carries F2 or F3, and its decision rule.
- **State.** Nothing was versioned, implemented, or run. No contract or gate changed. The
  test step stays closed (R-442).

## R-445 · 2026-12-01 · E15 and E16 residual stem screenings wait for the collapse fix

- **Decision (project owner, 2026-12-01).** Both residual stem screenings wait for the choice
  of the collapse fix (R-436, R-443, R-444), as the test step does (R-442).
  - **E15 (R-427).** The release `configs/capsprom_global_recon_residual_screening_v1_release_v1.yaml`
    (`99c41da6…`) stays authorized but is not launched until the fix is chosen.
    - Reason: the residual block has no normalization and adds to the stem scale. R-441 ties
      an inflated stem to the collapsed folds. A stem change such as F5 or N0 would change the
      block design, and the screening would no longer describe the corrected model.
    - The direct risk to the readout was small: 8 of 1,920 E15 stage-1 fits collapsed, none in
      the stride screening, and the rule uses a weighted median.
    - If the fix changes the stem or the training rule, a new versioned contract and release
      replace this pair. The authorized release is not edited.
  - **E16 (R-437).** The draft release also waits, for symmetry with E15 (R-416). The CNN
    fits had no collapse (R-436). The concern is that a stem normalization adopted for
    CapsProm may also apply to the CNN stem. Its own conditions still hold: the E16 stage-1
    readout, a completed and approved contract, and owner authorization.
- **Cost.** None now. The E8 routing ablation and the E16 stage-1 screening hold the
  bioserver03 GPU.
- **State.** No contract, release, or gate changed. Nothing was launched.

## R-446 · 2026-12-01 · Pilot R training rows removed from bioserver03

- **Decision (project owner, 2026-12-01).** Remove only the training rows of pilot R from the
  host. This is the default retention rule of
  `configs/modeling_pilot_r_v1_release_v1.yaml`: rows are kept until the readout is logged.
  The readout is R-430 and R-434.
- **Removed.** Six files under
  `/mnt/nupeb/dprom/modeling_pilot_r_v1/repo-999aa5b/data/interim/prokaryotic_orig_common_training_v2/`:
  the contract-v2 training file and fold manifest of each of the three pilot datasets,
  including the RegulonDB-derived E. coli sigma70 file (R-152, R-172, R-175).
  - Their SHA-256 values were computed on the host just before removal. All six matched the
    `sources` block of the release.
  - No process of the pilot was running. After removal, `data/` holds only `README.md`.
  - The rows outside it under `docs/provenance` and `manifests/provenance` in the archive are
    tracked provenance files and were not touched.
- **Kept on the host.**
  - The 225 `best.pt` checkpoints under `units/` (4.7 GB): the collapse investigation is
    open (R-434, R-436), and 12 of these folds collapsed.
  - `mlflow.db`, `plan_state.json`, and `logs/`.

  A later owner decision removes them.
- **Registry.** The `modeling-pilot-r-v1` entry of `manifests/remote_jobs.json` notes the
  removal.

## R-447 · 2026-12-01 · bioserver03 reboot: E8 and the E16 launcher relaunched

- **Finding (live host check, 19:14Z).** bioserver03 rebooted at 17:24Z (same kernel). Two registered jobs died:
  - **E8 routing ablation (R-339, R-396).** Launcher PID 239270 gone, no exit code. The equivalence check had ended with exit 0 at 11:48Z. The epochs stage had 1,033 of 2,160 jobs completed, 206 ready for final fit, 154 waiting for epoch selection and 767 pending in `plan_state.json` (last write 17:23Z).
  - **E16 stage-1 screening launcher (R-407).** PID 253388 gone. It was still waiting for the E8 exit code, so E16 never started.
- **Decision (project owner, 2026-12-01).** Relaunch both, unchanged.
- **Action (19:16Z).** Attempt-1 logs and the plan state at reboot copied to `logs/attempt1_reboot_20261201/` in the E8 run folder. The same `run_e8.sh` and `run_e16_screening.sh` relaunched with `setsid nohup` (launcher PIDs 9033 and 9034). The check resumed as complete (no refit, exit 0) and the epochs stage resumed from the plan state on the GPU. No contract, release, gate, dataset or split changed.
- **Also checked.** The Efficient CapsProm local search on homegpu01 (R-425) is alive (PID 23215): 124 of 150 trials recorded.

## R-448 · 2026-12-01 · bioserver03 boot-time resume of authorized jobs

- **Decision (project owner, 2026-12-01).** After the 17:24Z reboot (R-447), add a routine that resumes the running jobs if bioserver03 reboots again.
- **Routine.** `scripts/bioserver03_resume_on_boot.sh`, installed as `/mnt/nupeb/dprom/ops/resume_on_boot.sh` (sha256 `39909f15…`) and run by an `@reboot` line in lauro's crontab. It waits for the data mount and for `nvidia-smi`. Then, for each row of `/mnt/nupeb/dprom/ops/resume_jobs.tsv`:
  - it skips the row if the job's exit-code file exists, since any exit code, including a failure, is never restarted;
  - it skips the row if the launcher is already running;
  - otherwise it copies the row's logs to `<workdir>/logs/resume_<UTC>/` and starts the same launcher with `setsid nohup`.
  - Every action is logged in `/mnt/nupeb/dprom/ops/resume.log`.
- **Scope.** The rows are the jobs the owner has already authorized: E8 (`run_e8.sh`) and the E16 stage-1 screening launcher (`run_e16_screening.sh`). Both stages are resumable from their plan state and write their exit code atomically. A new job enters the table only when its launch is authorized, and leaves it once it ends. The routine never starts a job the owner has not authorized. homegpu01 is not covered: it is a WSL host without boot-time cron.
- **Checks.**
  - A dry run on the host found both launchers running and started nothing.
  - A fake job in scratch was relaunched once, and its log was kept. On the second pass its exit code was found and it was not restarted. The fake job was then removed.
- **State.** No contract, release, gate, dataset or split changed. No real job was restarted.

## R-449 · 2026-12-01 · Residual stem feasibility pilot drafted; recon pilot trio set

- **Request.** The owner asked for a pilot of the residual stem axis before the E15 residual
  screening runs, as other sessions do before their screenings.
- **Owner decisions (2026-12-01).**
  - The pilot runs on homegpu01.
  - It checks feasibility plus the learning rate.
  - It uses the pilot P trio under recon identities.
  - The recon E. coli σ70 build is `local_only_regulondb` and cannot go to homegpu01. It is
    replaced by a medium dataset chosen by size only.
- **Recon pilot trio (owner, 2026-12-01: the new medium is the trio's standard medium for
  recon pilots).**
  - **Small:** *C. pneumoniae* (642 training rows).
  - **Medium:** *S. typhimurium* (1,570 rows). This is the primary non-RegulonDB recon
    dataset closest in training size to the recon E. coli σ70 build (1,342 rows). It is 228
    rows away, against 242 for *H. pylori* (1,100 rows). No score was read for the choice.
  - **Large:** *P. putida* KT2440 (10,972 rows).
- **Contract.** `configs/capsprom_global_recon_residual_pilot_v1.yaml`, status
  `draft_pending_owner_approval`, every gate false.
  - **Configurations, 10.** The six of the E15 residual screening (`s20` and `s47` with
    B = 0, 1, 2), plus B = 2 at half and at twice each base's learning rate.
  - **Runs.** 30 fits on fold 0 with seed 42 and the screening's epoch rule, under 1 h,
    rough.
  - **Selects nothing.** The readout rule of the screening (R-419) does not change. A
    finding that would affect the screening goes to the owner first.
- **Code.**
  - `recon_global.load_study` accepts `pilot_identities`, which restricts a contract to some
    primary identities; unknown or repeated identities are refused. Every existing contract
    is unaffected.
  - `scripts/analyze_e15_residual_pilot.py` writes a descriptive report:
    - the MCC table, plus the best epoch and wall time with `--mlflow`;
    - B = 0 against stage 1 (cross-host, so a difference is reported, not an error);
    - B > 0 against B = 0, and the learning-rate arms against B = 2;
    - flags for the owner: a failed fit, no learning, or a learning-rate arm better by more
      than 0.01 on all three datasets.
- **Tests.** `tests/test_capsprom_global_recon_residual_pilot_v1.py` (5 tests) checks:
  - the pins, the trio, and that E. coli is absent;
  - that the arms are the screening's plus the two learning rates;
  - that the contract loads on three identities and opens nothing;
  - the refusal of unknown identities;
  - the readout and its flags on a synthetic plan.
- **Pending.**
  - Owner approval.
  - A homegpu01 release covering the data transfer from the bioserver03 run folder
    (hash-checked), the one-batch memory check, and the order with the Efficient CapsProm
    search there (R-425).
  - The run and the readout, before the E15 residual screening is launched.

## R-450 · 2026-12-01 · Efficient CapsProm local search finished; rule-B locks

- **Run.** `efficient-capsprom-local-study-v1-search` (R-425) on homegpu01, PID 23215, from
  16:02Z to 21:42:46Z. `logs/exit_code` is 0, `logs/search.log` has no traceback, and the
  GPU was free at 23:25Z. All 150 trials ended and none is running.
- **Return (23:39Z).** The 3 ledgers, the MLflow store and the report were copied to
  `outputs/efficient_capsprom_local_study_v1/` on the workstation. The report came from
  `scripts/run_efficient_local_study.py report` on the host. Every SHA-256 matches the host
  copy:
  - report.json `601163c4…`;
  - mlflow.db `9f01998c…`;
  - the *C. pneumoniae* ledger `aee6e07e…`, the E. coli ledger `fce25738…` and the
    *P. putida* ledger `29ce6bb2…`.
  - Checkpoints and the host copy of the training rows stay in the run folder until the
    readout ends.
- **Trials.**

  | Dataset | Fits | Completed | Pruned |
  |---|---|---|---|
  | *C. pneumoniae* | 190 | 26 | 24 |
  | E. coli σ70 | 200 | 30 | 20 |
  | *P. putida* | 213 | 35 | 15 |

  That is 603 fits in total, against the bound of 750.
- **Rule-B locks.** Values are the mean inner-validation MCC at seed 42, which is the search
  criterion. The best value is the highest criterion of the study, with its parameter
  count. Every lock uses batch size 64, convolution kernel 9 and primary stride 2.

  | Dataset | Lock trial (rank) | Criterion | Parameters | Best trial | Best value | Best parameters | Filters / kernel | Primary channels / dim / kernel | Learning rate | Boundary axes |
  |---|---|---|---|---|---|---|---|---|---|---|
  | *C. pneumoniae* | 10 (13) | 0.7819 | 559,228 | 11 | 0.7907 | 1,163,355 | 384 / 9 | 34 / 11 / 9 | 2.753e-4 | convolution kernel, primary dim, primary stride, batch size |
  | E. coli σ70 | 23 (4) | 0.7907 | 305,964 | 48 | 0.7988 | 489,314 | 416 / 9 | 19 / 10 / 7 | 6.961e-4 | convolution kernel, primary kernel, primary stride, batch size |
  | *P. putida* | 7 (31) | 0.3836 | 235,190 | 23 | 0.3935 | 1,048,654 | 384 / 9 | 15 / 10 / 9 | 4.197e-4 | convolution kernel, primary stride, batch size |

- **Observations (descriptive).**
  - The lock learning rate is below the G3 range (5.345e-4 to 7.654e-4) in two datasets and
    inside it for E. coli.
  - Convolution kernel 9, primary stride 2 and batch size 64 sit on a boundary of the space
    in all three locks.
  - These are search criteria with selection bias. They are not compared with Q0 here. That
    comparison is the readout, which needs its own contract (seeds 42 to 44 refit, against
    the Q0 anchor) before any refit runs.
- **State.** No test partition was read. No contract, release, gate, dataset or split
  changed. `manifests/remote_jobs.json` marks the job `completed`.

## R-451 — 2026-12-01: Residual stem feasibility pilot approved

The owner approved `configs/capsprom_global_recon_residual_pilot_v1.yaml` (R-449) in chat; status `design_approved_execution_blocked`, `owner_study_approval: true`. No execution gate is open. Next: a bounded homegpu01 release covering the hash-verified transfer of the trio (C. pneumoniae, S. typhimurium, P. putida; no RegulonDB-derived data) from the bioserver03 run folder and a one-batch memory check. The pilot is descriptive only; the E15 screening stays paused (R-445).

## R-452 — 2026-12-01: Residual stem feasibility pilot release drafted

At the owner's request (relayed from the fork that drafted R-449 and R-451: this session now leads the pilot), `configs/capsprom_global_recon_residual_pilot_v1_release_v1.yaml` was drafted, status `draft_pending_owner_authorization`, all gates false.

- **Scope.** Contract `de9dadc2…` (the approved pilot), 10 configurations x 3 identities x fold 0 = 30 fits, seed 42, homegpu01 (GTX 1080) in `capsprom-py313`, run folder `/home/lauro/capsprom_runs/capsprom_global_recon_residual_pilot_v1`.
- **Transfer.** Only the training file and fold manifest of C. pneumoniae, S. typhimurium, and P. putida, from the bioserver03 run folder through the workstation, hash-checked against the materialization record (`10056b10…`) on every hop. No test file, records, or RegulonDB-derived data.
- **Memory check.** One forward and backward pass of s20-res2 (3,480,384 parameters) at batch 32 before the launch; no launch if it does not fit.
- **Test.** `tests/test_capsprom_global_recon_residual_pilot_v1.py` checks the pins, the fit count, and that the draft opens nothing while an opened copy passes `ReconStudy.gate`.
- **Next.** Owner authorization, then transfer, dry check, memory check, and launch. The E15 residual screening stays paused (R-445); the pilot selects nothing.

## R-453 · 2026-12-01 · Efficient CapsProm readout contract drafted

- **Request.** The owner asked for the readout contract of the Efficient CapsProm study
  (R-450) before any refit runs.
- **Lock record.** `manifests/provenance/efficient_capsprom_local_study_v1_locks/locks.json`
  (sha256 `761773a2…`) holds the rule-B locks from the returned `report.json`:
  - each ledger hash is checked against the returned ledger;
  - it records the five fold scores of each lock trial;
  - it records the hashes of the report and the MLflow store.
- **Contract.** `configs/efficient_capsprom_readout_v1.yaml`, status
  `draft_pending_owner_approval`, every gate false. It adds only run mechanics to the readout
  block that the study contract fixed before the search.
  - **Refit.** 45 fold jobs on homegpu01: the Efficient lock of each dataset, seeds 42 to 44,
    folds 0 to 4. Each job is the search's own fit, with the unit's seed.
  - **Anchor.** The 45 Q0 fold jobs of the pilot Q v2 plan (`85a1e788…`), not rerun.
  - **Primary rule.** The median over seeds of the paired difference E − Q0 must be at least
    +0.01 in two datasets and not below −0.01 in the third.
  - **Other readings.**
    - Sensitivity: the same rule on seeds 43 and 44 only.
    - Parsimony: the parameter ratio E / Q0 for every dataset at −0.01 or better, against
      Q0 counts of 818,479, 1,172,096 and 1,294,456.
    - Reproduction: seed 42 repeats the lock trial of the search. The largest absolute
      difference from the ledger's fold scores is reported and changes nothing.
  - **Equivalence for the release.** Two git diffs: the ReconFit and training-engine path
    between the pilot Q v2 snapshot and the release commit, and the S2g model since the
    search snapshot `0de0f42`.
- **Code.**
  - `src/capsprom/efficient_readout.py` provides the loader (pins, locks and counts), the fit,
    `with_anchor` and `readout`. `with_anchor` checks the datasets and training files; the
    locks differ by design.
  - The plan and the serial queue are reused from `capsprom.modeling_pilot_q`.
  - `scripts/run_efficient_readout.py` runs `prepare`, `run` and `decide`.
- **Tests.** `tests/test_efficient_capsprom_readout_v1.py` has 5 tests:
  - the rules match the study contract;
  - the locks and sizes load;
  - the rule, the sensitivity, the parsimony reading and the reproduction check on a
    synthetic plan;
  - the anchor;
  - the fit uses the unit's seed.
- **State.** No fit ran and no test partition was read.
- **Pending.** Owner approval, then a homegpu01 release.

## R-454 · 2026-12-01 · Confident-learning label diagnosis on low-MCC iPro-MP datasets

- **Question.** Is the low inner MCC of `ipro-mp-15-pseudomonas-putida-kt2440.orig-common-v1`
  (best classical baseline (G0) 0.230; tuned CapsProm lock (G3) 0.411; the Efficient-CapsNet
  routing pilot arms (Q0, Q3), the corrected routing pilot arms (S2g, S2c) near 0.39 to 0.41)
  a data ceiling? *P. putida* was singled out after seeing results (forking-paths risk), so the
  diagnosis also covers iPro-MP 02, 10 and 17 (lock below 0.56) and three high-MCC controls.
- **Annotation check.** The iPro-MP source files (`Benchmark Dataset/Train/15_train.txt`)
  carry only an organism header and the sequence. No sigma-factor or evidence-type field
  exists, so a per-sigma reading needs a new acquisition.
- **Method (exploratory, outside any contract).** Training files and inherited fold
  manifests of `prokaryotic_orig_common_training_v2` only; no test partition was read.
  Out-of-fold scores from the mean of logistic regression (C = 0.01) and XGBoost (300 trees,
  depth 3) on positional one-hot plus 3-mer frequencies. Confident-learning thresholds are
  the per-class mean self-confidence. A negative is suspect if its score is at least the mean
  positive score; a positive is suspect if one minus its score is at least the mean negative
  self-confidence. The script stayed in a local scratchpad; nothing was committed.
- **Result.**

  | Dataset | OOF MCC (ens.) | Suspect negatives | Suspect positives |
  |---|---|---|---|
  | iPro-MP 15 *P. putida* | 0.378 | 13.9% | 23.6% |
  | iPro-MP 02 *B. japonicum* | 0.499 | 8.5% | 12.7% |
  | iPro-MP 10 *E. coli* K-12 | 0.478 | 9.3% | 15.2% |
  | iPro-MP 17 *S. meliloti* | 0.465 | 9.4% | 20.2% |
  | iPro-MP 01 *A. baumannii* | 0.767 | 2.0% | 5.1% |
  | iPro-MP 09 *C. glutamicum* | 0.872 | 0.7% | 3.3% |
  | iPro-MP 11 *H. volcanii* | 0.897 | 0.4% | 1.7% |

- **Finding F-227.** Low-MCC datasets have 4 to 30 times more suspect labels than high-MCC
  ones, and intergenic negatives are over-represented among suspect negatives (*P. putida*:
  16.5% of intergenic against 11.3% of CDS negatives). This is consistent with label noise
  (unannotated promoters among intergenic negatives, noisy or non-target positives) capping
  the measurable MCC, but confident learning cannot separate label noise from a weak model.
  The MCC after removing suspects is circular and is not a ceiling estimate.
- **Next, not approved.** Repeat with neural out-of-fold predictions (for example the cosine-logit routing arm, S2c);
  if the pattern holds, a new exploratory contract for noise-robust training (PU learning
  with intergenic negatives as unlabeled, or label smoothing) on all 36 datasets, evaluated
  with the original labels.

## R-455 · 2026-12-02 · Efficient CapsProm readout contract approved

- **Decision (project owner, 2026-12-02 UTC).** The owner approved the readout contract
  drafted in R-453 as written ("Aprovar contrato").
- **Contract.** `configs/efficient_capsprom_readout_v1.yaml` changed only in its approval
  fields:
  - the status is now `draft_design_approved_execution_blocked`;
  - `owner_design_approval` is true;
  - `training_enabled` and `test_evaluation_enabled` stay false.
  - The design, rules, pins and counts of R-453 are unchanged.
- **Pending.**
  - Prepare the plan in the search run folder on homegpu01.
  - An owner-authorized bounded release naming the commit and the two equivalence diffs:
    - the ReconFit and training-engine path, from the pilot Q v2 snapshot to the release
      commit;
    - the S2g model, since `0de0f42`.

## R-456 — 2026-12-01: Residual stem feasibility pilot release authorized

After the draft was committed (87c316f), the owner authorized `configs/capsprom_global_recon_residual_pilot_v1_release_v1.yaml` in chat ("Commit, then authorize"). Status `authorized`; it opens `screening_enabled` alone for the pilot contract `de9dadc2…`. Not launched. Before the launch: the hash-checked transfer of the trio's training files and fold manifests, the code archive, the dry check, and the one-batch memory check on homegpu01, then the registry entry and a launch entry here.

## R-457 · 2026-12-02 · E8 routing ablation ended; inner reading "equivalent"

- **Run.** The E8 routing ablation (R-339, R-396, relaunched in R-447) ended on bioserver03 at 2026-12-02T02:02:34Z with exit code 0.
  - The epochs stage ended with exit 0 at 01:04:28Z. The final stage took 58 min.
  - The plan state holds 1,800 completed inner folds and 360 completed final fits. `test_partitions_read` is false.
  - Host files: `plan_state.json` `699b9cd1…`, `mlflow.db` `13d60037…`.
  - The equivalence check of arm D against stage 3 is identical on all three pilot datasets (same MCC and best epoch).
- **Inner reading** (`run_g3_routing_ablation.py report`). It is descriptive, uses no test data and gates nothing. The rule was fixed before execution: delta = 0.01 on the median over datasets of the per-dataset D − U MCC difference, each dataset taking the median over its 10 seeds. The report is `report.json` `3db517ad…`, returned to `outputs/remote_snapshots/capsprom_g3_routing_ablation_v1/`.
  - **Label: equivalent.** The primary median is +0.0006 over 30 of 30 datasets, with 21 of 30 positive and a range from −0.0026 to +0.0058. The sensitivity median is +0.0003 over 6 of 6.
  - Per source (primary): CDBProm +0.0009 (n = 11), CNNProm −0.0002 (n = 2), iPro-MP +0.0006 (n = 17).
  - Cost of arm U: about 11.4 GPU h of inner folds over two attempts (R-447) plus 1 GPU h of final fits.
  - Reading: on the inner folds, dynamic routing at the local G3 lock is not distinguishable from uniform routing.
  - Caveat (contract): arm D's hyperparameters were tuned with dynamic routing and arm U's were not, so an "equivalent" reading is a strong one.
- **Follow-ups.** None is authorized here.
  - The contract lists U2 (learned input-independent coupling) and U3 (uniform routing without squash) as conditional follow-ups when the reading is "equivalent". Each needs a new contract and model code.
  - The E8 test reading keeps its own gate, after the E3 test gate and the v6 `test_evaluation_enabled` successor.
- **Operations.** Row E8 was removed from `/mnt/nupeb/dprom/ops/resume_jobs.tsv` (R-448); E16 is the only row left. E16 started at 02:03:58Z and had 1,283 of 1,920 fits completed at 09:37Z.
- **State.** No contract, release, gate, dataset or split changed.

## R-458 · 2026-12-02 · homegpu01 SSH after a reboot: the logon task alone was not enough

- **Finding (live checks, 09:33Z to 09:41Z).** homegpu01 booted at 09:13:33Z. The logon task `CapsProm WSL SSH` (R-433) ran at 09:13:56Z: WSL started (`wslrelay` at 09:14:09Z) and `ssh.socket` listened on port 2222 from 09:14:13Z. Connections from the workstation to `10.0.0.60:22` still timed out at 09:33Z, 09:35Z and 09:37Z, although the host answered ping and the portproxy rule `10.0.0.60:22 → 127.0.0.1:2222` was in place.
- **Owner action (09:38Z).** The owner enabled `ssh.socket` (`systemctl enable`) and restarted WSL by hand; the logon task then ended (result `0xC000013A`). SSH worked from 09:39Z.
- **Cause.** Not established. The WSL side was ready from 09:14Z, so the block was on the Windows side (portproxy listener or firewall) or in the localhost relay of the task's WSL start. Checking it needs an elevated session on the host.
- **Consequence.** `ssh.socket` now starts with WSL; `docs/development_environment.md` is updated. After a reboot the host may still need a manual WSL restart until the cause is found.
- **State.** No job ran on homegpu01; the GPU was idle. No contract, release, gate, dataset or split changed.

## R-459 · 2026-12-02 · E8 descriptive analysis: inner folds and learning curves

- **Request (project owner, 2026-12-02).** Analyze the E8 results and the learning process over the epochs, and assess why D and U do not differ.
- **Scope.** Descriptive only. Inner folds of the 36 datasets, 10 seeds and 5 folds, 1,800 pairs. No test data is read, and nothing is gated or selected.
  - D comes from the stage-3 plan state (`2a2c588c…`) and the per-fold `state.json` histories under the G3 final run folder.
  - U comes from the E8 plan state (`699b9cd1…`) and its per-fold histories.
  - The per-dataset medians reproduce `report.json` (R-457) exactly.
  - The analysis used ad-hoc scripts outside the repository.
- **Effect size.**
  - Fold level (1,500 primary pairs): median D − U 0.0000, mean +0.0013, IQR −0.0045 to +0.0050. D wins in 50% of pairs and ties in 6%.
  - Datasets: none of the 30 primary datasets has a median beyond ±0.01, and one is beyond ±0.005. In 29 of 30 the difference is smaller than D's SD over seeds (median 0.0044).
  - The difference does not follow the dataset's MCC level (Spearman −0.03).
  - Dependency clusters (manifest v5): 27 clusters with median +0.0006 and 19 positive. The 95% cluster bootstrap of the median is +0.0001 to +0.0012, inside ±0.01 (descriptive and inner).
- **Learning curves.**
  - The paired median Δ validation MCC is 0.0000 to +0.0001 at every epoch from 1 to 30.
  - Training loss, validation loss and the separation between correct and incorrect capsule norms track each other from epoch 1.
  - The best epoch has a median of 7 in both arms, and both run 24.9 epochs per fold on average.
  - The validation-minus-training loss gap at the best epoch is +0.029 in both arms.
  - The mean |gap| between the validation MCC trajectories is 0.015 between D and U with the same seed, and 0.030 between two seeds of D. Changing the routing perturbs the trajectory about half as much as changing the seed, with no direction.
  - By lock routing setting (2 to 4 iterations, full or final-iteration gradient), the fold-level median of best-MCC D − U stays within ±0.0002.
- **Collapse.** Folds with MCC below 0.1 (a marker chosen for this analysis, not a project rule) number 12 in D and 12 in U. Only 4 are the same fold in both arms. Without them, the mean D − U is +0.0002. The collapse does not depend on routing, which is consistent with the stem diagnosis (R-441).
- **Reasons for the equivalence.** These are hypotheses, and the first is not measured.
  1. **Routing barely leaves uniform.** The locks have 416 to 2,457 primary capsules (median 854). A class-capsule norm of about 0.85 needs a summed vote of norm about 2.4, so each vote contributes about 0.006 along the output direction. The agreement update is then about 0.005 per iteration, so after 2 to 4 iterations each coupling is about 0.5 ± 0.005, close to U's 1/2.
     - This is consistent with the small epoch-1 differences: |Δ training loss| ≈ 0.007, and 42% of folds have the same validation MCC.
     - It matches the small vote norms found in pilot S (R-411).
     - The estimate assumes votes of similar size; uneven votes would widen it.
  2. **Two class capsules leave little to route.** Routing can only move each primary capsule's weight between the two classes. The per-pair transformation matrices W_ij can scale the votes directly, so U reaches the same function.
  3. **No gradient through routing in most locks.** 30 of the 36 locks use the final-iteration gradient, so the routing logits come from detached votes and learning passes through the same final weighted sum as U.
- **Pending.** Hypothesis 1 can be confirmed by measuring the coupling-coefficient entropy and the distance from 1/2 in D's kept checkpoints, by inference on training rows only. The E8 contract lists this as a conditional follow-up that needs its own contract, so it was not run.
- **State.** No contract, release, gate, dataset or split changed. Nothing was trained.

## R-460 — 2026-12-02: Residual stem feasibility pilot launched on homegpu01

On the owner's "Yes, launch it", under the release authorized in R-456 (`4514a364…`):

- **Data.** The training file and fold manifest of C. pneumoniae, S. typhimurium, and P. putida were hash-checked in the bioserver03 run folder, copied through the workstation (scratch, deleted), and placed at `data/interim/prokaryotic_recon_training_v1/<identity>/` in `/home/lauro/capsprom_runs/capsprom_global_recon_residual_pilot_v1`. All six SHA-256 values equal the materialization record at every hop. No test file and no RegulonDB-derived data were sent.
- **Code.** Commit `6b3057a` as an LF git archive; 1,091 files SHA-256-checked on the host; `SNAPSHOT_COMMIT` written.
- **Dry check.** The study loaded (contract `de9dadc2…`), the screening gate refused without the release and opened with it, and the six files matched the record.
- **Memory check.** s20-res2 (3,480,384 parameters, decoder disabled as in the runner), batch 32, one forward and backward pass: peak 71.5 MiB allocated, 88 MiB reserved of 8 GB.
- **Launch.** `logs/run_screen.sh` through `setsid nohup`, started 09:50:55Z, PID 1367, with exit code written atomically to `logs/exit_code`. A first attempt at 09:49Z ran nothing: the backgrounded ssh chain left the launcher script empty, so no fit started and no exit code was written; the script was resent (SHA-256 `5e9a1bb1…`) and launched separately.
- **Registry.** `capsprom-global-recon-residual-pilot-v1-screening` in `manifests/remote_jobs.json`, status running.

The pilot selects nothing. The E15 residual screening stays paused (R-445) until the readout is reviewed.

## R-461 · 2026-12-02 · E8 routing coupling diagnostic: dynamic routing stays near uniform

- **Decision (project owner, 2026-12-02).** The owner authorized the confirmation of hypothesis 1 of R-459 ("Faça a confirmação"). This is the conditional follow-up "coupling-coefficient entropy and vote agreement of D" of the E8 contract, given its own contract as that contract requires.
- **Contract.** `configs/capsprom_g3_routing_coupling_diagnostic_v1.yaml` (`859e0e9c…`), approved for inference only, with training and test gates false. The reading was fixed before execution.
  - Statistic: the median over the 300 primary checkpoints.
  - **Confirmed** if mean |c − 1/2| ≤ 0.01 and decision agreement ≥ 0.99.
  - **Routing moves without effect** if mean |c − 1/2| > 0.01 and decision agreement ≥ 0.99.
  - **Rejected** if decision agreement < 0.99.
- **Runner.** `src/capsprom/g3_routing_coupling.py` and `scripts/run_g3_routing_coupling_diagnostic.py`, commit 789d339.
  - It replays `DynamicRoutingCapsules.forward` with each lock's iterations, keeps the last coupling, and compares the dynamic output with the uniform one (coupling 1/2) under the same weights.
  - A unit test checks that the replay matches the model's dynamic and uniform forward passes.
- **Inputs.** The 360 fold-0 arm D checkpoints (36 datasets × 10 seeds, stage-3 `best.pt`). Each was matched to the `checkpoint_sha256` of the pinned stage-3 plan state, and its fold manifest to the checkpoint's `selection_manifest_sha256`.
  - Rows: each checkpoint's fold-0 held-out training rows. No test file was read.
- **Run.** bioserver03 CPU, in `/mnt/nupeb/dprom/capsprom_g3_routing_coupling_v1`, 10:00 to 10:04Z, exit 0.
  - Attempt 1 failed at once: the archive's `data/` folder hid the data symlink. It was fixed and relaunched.
  - The dynamic MCC reproduces the plan state's `best_validation_mcc`: median difference 0.0000, maximum 0.0006 (CPU against the training GPU).
  - Results: `results.json` `57b2bc4f…` and `summary.json` `cbcf0622…`, returned to `outputs/remote_snapshots/capsprom_g3_routing_coupling_diagnostic_v1/`.
- **Result: confirmed.** Medians over the 300 primary checkpoints:
  - Coupling: mean |c − 1/2| = 0.0037, p95 = 0.013, p99 = 0.025, maximum 0.092. 0.07% of couplings are beyond 0.05 and none beyond 0.1. Mean normalized entropy 0.9999.
  - Weighted by vote norm, mean |c − 1/2| = 0.0084: capsules with larger votes move more, but still little.
  - Routing logit gap |b₀ − b₁|: median 0.0076, p95 0.052.
  - Median vote norm 0.0064, in line with the estimate of about 0.006 in R-459.
  - Output: the cosine between the dynamic and uniform class capsules is 0.99998 (p01 0.88), and the norm ratio is 1.012.
  - Decisions: dynamic and uniform agree on 99.88% of rows. With D's own weights, uniform inference changes the validation MCC by a median of 0.0000 (mean −0.0011).
  - Sensitivity (60 checkpoints): mean |c − 1/2| = 0.0071, agreement 0.9971, the same reading.
- **Detail.**
  - 10 of 300 checkpoints have mean |c − 1/2| above 0.01, with a maximum of 0.0145.
  - 11 checkpoints have agreement below 0.99. They include the collapsed folds, where both outputs sit near the decision boundary (minimum 0.42 on a Synechococcus fold with MCC 0.08).
  - The deviation grows with the iterations (median 0.0014 at 2, 0.0038 at 3, 0.0052 at 4, with the final-iteration gradient).
  - It shrinks with more primary capsules (Spearman −0.53), as the vote-dilution mechanism predicts.
- **Reading.** At the local G3 locks, routing by agreement barely moves the couplings away from 1/2, because each of the hundreds of primary-capsule votes is small. This explains the E8 equivalence (R-457, R-459): arm U computes nearly the same function as D. A routing variant would have to change this regime, for example with fewer or stronger primary capsules or a temperature on the agreement logits, to matter. Any such variant needs its own contract.
- **State.** No lock, contract, release, gate, dataset or split changed. Nothing was trained.

## R-462 — 2026-12-02: Residual stem feasibility pilot finished and read

The pilot launched in R-460 finished on homegpu01 at 10:07:49Z with exit code 0: 30 of 30 fits completed, none failed, about 17 minutes. `plan.json` (`5cbd61c4…`) and `mlflow.db` (`5f24f397…`) were returned to `outputs/remote_snapshots/capsprom_global_recon_residual_pilot_v1/` with SHA-256 equal to the host copy. `scripts/analyze_e15_residual_pilot.py --mlflow …` wrote `readout.json` there (`a65b674c…`). Descriptive only; nothing is selected (R-449).

- **Feasibility.** Every screening arm trained: no failure, no out-of-memory, and no two-block arm at best epoch 1 or MCC 0. Peak memory of the largest arm was 72 MiB (R-460). On the GTX 1080, a two-block s20 fit took about twice the B = 0 time (P. putida 119 s against 57 s); s47 arms cost 1.1 to 2.1 times B = 0.
- **B = 0 against E15 stage 1 (cross-host).** C. pneumoniae s20 equal; the other five pairs differ by -0.014 to +0.013 (GTX 1080 against RTX 3060), so a same-host rerun of the controls stays needed for the screening, as its contract already requires.
- **Residual arms against B = 0 (fold 0, three datasets, descriptive).** Mixed. s20-res1: -0.012, +0.051, +0.008. s20-res2: -0.079, +0.030, -0.023. s47-res1: -0.123, +0.011, +0.021. s47-res2: -0.030, +0.031, +0.022. The largest drops are on C. pneumoniae, the smallest set (642 training rows, 128-row fold 0), where single fits are noisy.
- **Learning-rate arms against B = 2 at the base rate.** Half the rate: -0.003, +0.002, +0.038 (s20); -0.001, -0.026, -0.040 (s47). Twice the rate: s20 collapsed to MCC 0 on C. pneumoniae (constant prediction, best epoch 7), -0.018 and +0.019 elsewhere; s47 -0.017, -0.012, -0.058. The learning-rate hint flag (a rate arm above B = 2 by more than 0.01 on all three datasets) did not fire.
- **Flag for the owner.** One: s20-res2-lr2 did not learn on C. pneumoniae. It is a pilot-only arm, not a screening arm, and points the same way as the other doubled-rate results: no sign that the screening's base rates under-rate the axis.
- **For the E15 residual screening (R-427).** No finding from this pilot asks for a change to it: the arms fit, train, and cost about 2x per two-block s20 fit. Its launch stays the owner's decision; the pause of R-445 is unchanged.

## R-463 · 2026-12-02 · Stem normalization pilot: open questions closed, code and draft contract

- **Decision (project owner, 2026-12-02, "Aceito, implemente").** The owner accepted the answers proposed for the two open questions of `specs/capsule_stem_normalization_proposal.md` (R-443, R-444) and asked for the implementation. The owner also asked, in a side session, for the pilot to run as a campaign on homegpu01 and bioserver03: homegpu01 first, bioserver03 after its current job (the E16 screening).
  - **Question 3.** F2 and F3 stay out of the pilot as the fallback. Every fit keeps its per-epoch validation MCC, so the readout shows how many collapses were still at MCC 0 when patience stopped them.
  - **Question 4.** The decision rule is fixed before the run (`decision_rule` of the contract):
    - a candidate passes if, against R0, it has fewer collapses at twice the rate (exact one-sided McNemar on the 200 paired cells, p < 0.05), no more collapses at the lock rate, and a median paired MCC drop of at most 0.01 on every dataset at the lock rate (cells where neither arm collapsed);
    - F1 or N0F1 is adopted over N0 only if it also beats N0 at twice the rate by the same test;
    - the pilot is inconclusive if R0 has fewer than 10 collapses at twice the rate;
    - collapse is best validation MCC below 0.05 (R-436).
- **F1 definition.** The base CapsProm summed the coupled votes with no bound (`capsprom.py`), so F1 is new code. It divides the coupled sum by sqrt(N), N the number of primary capsules. The square root keeps the input of N independent votes at the scale of one vote; 1/N would shrink the Xavier initialization by about 15 to 25 at the locks. This choice, left open in R-436, is part of the contract the owner approves.
- **Code.**
  - `CapsPromConfig.stem_normalization` (`none`, `batch_fixed`) and `vote_scaling` (`none`, `inverse_sqrt`). Off, the model is the original one bit for bit, and both fields are left out of the training contract, so earlier state hashes stay valid. The RC, pilot P, Efficient, D3 matched CNN, and routing-coupling code refuse the fields instead of ignoring them.
  - `src/capsprom/stem_norm_pilot.py` (arms, adjust, readout), campaign runner `stem_norm_pilot` in `capsprom.distributed.unit`, and `scripts/run_stem_norm_pilot.py` (prepare, run, readout), on the pilot Q machinery.
  - Tests: `tests/test_capsprom_stem_normalization.py` (model) and `tests/test_capsprom_stem_norm_pilot_v1.py` (pins, sizes, gates, decision rule on synthetic plans). A synthetic-sequence smoke fit confirmed that the N0 buffers reach the checkpoint.
- **Contract.** `configs/capsprom_stem_norm_pilot_v1.yaml` (`b72acc9d…`), status `draft_pending_owner_approval`, every gate false.
  - Arms R0, N0, F1, N0F1, each at the lock rate and at twice it.
  - Datasets iPro-MP 15, B. amyloliquefaciens, iPro-MP 23, and C. pneumoniae at their G3 locks, with seeds 42 to 51 and five inner folds: 1,600 fits.
  - Every arm keeps the lock's parameter count.
  - **Cut from the spec.** The R-441 scale measures at epoch 1 are not measured: the engine keeps only the best and latest checkpoints. They are read from the best checkpoints by a separate diagnostic.
- **Release.** `configs/capsprom_stem_norm_pilot_v1_release_v1.yaml`, a draft campaign release with its training gate false.
  - It covers homegpu01 at once and bioserver03 after the E16 screening.
  - It sends only the four datasets' contract-v2 training files and fold manifests; none is RegulonDB-derived.
- **State.** Nothing was approved, authorized, committed, transferred, or run. The test step and the E15 and E16 residual screenings stay paused (R-442, R-445).

## R-464 · 2026-12-02 · Stem normalization pilot approved, authorized, and launched on homegpu01

- **Decision (project owner, 2026-12-02, "Aprovo e autorizo").** The owner approved `configs/capsprom_stem_norm_pilot_v1.yaml` and authorized `configs/capsprom_stem_norm_pilot_v1_release_v1.yaml`.
  - The contract status is now `approved_execution_by_release_only`, with `owner_design_approval: true` (`d6bbcc24…`; the draft of R-463 was `b72acc9d…`).
  - The release is `authorized` with `training_enabled: true` (`b8b11d53…`).
  - Both are in commit `62cda4e`, with the code of R-463.
- **Snapshot.** `/mnt/nupeb/dprom/capsprom_stem_norm_pilot_v1/snapshot` on bioserver03 (12 MB):
  - `src`, `configs`, `manifests`, `scripts`, and `pyproject.toml` from `git -c core.autocrlf=false archive 62cda4e`, with no carriage return;
  - for each of the four datasets, only the contract-v2 training file and fold manifest, copied from `capsprom_g3_local_study_v1` (8 files).
  - The contract and release hashes on the host equal the repository.
- **Plan.** `prepare` ran on CPU (the E16 GPU was untouched) and wrote `out/plan_state.json` (`7b53bc71…`): 320 units, 1,600 fold jobs, 40 blocks. `PilotQ.gate` accepted the release.
- **Campaign.** `capsprom-stem-norm-pilot-v1` was registered at 10:47:07Z from `register.json`:
  - pool homegpu01 and bioserver03, environment `capsprom-py313-torch2130-cu126`;
  - runner `stem_norm_pilot`, device `cuda`;
  - lease 30 min, block release 12 h.

  It was set to `paused` and then `open`. The deployed coordinator (`a2a67d81…`) and gate (`218d05d4…`) equal the repository files.
- **homegpu01 worker, attempt 1 (10:47:45Z).** Fold 0 of `…putida…--R0--s42` failed before any training: `KeyError: 'parameter_matching'`.
  - The pilot Q `make_fit` reads the contract's matching tolerance, which this contract does not have.
  - The worker stopped with exit 1, as the protocol requires, and nothing was returned.
- **Fix.** Commit `588a36f`: a pilot passes its own `adjust` to `make_fit`, and other pilots are unchanged.
  - A new test builds the arm fit from the contract.
  - A local smoke check ran one fold of `--N0F1-lr2` on CPU for 2 epochs in a temporary folder and discarded it. It confirmed `batch_fixed`, `inverse_sqrt`, a learning rate of twice the lock (0.0014046), and the per-epoch history.
  - In the snapshot, only `src/capsprom/modeling_pilot_q.py` (`b385e5d2…`) and `src/capsprom/stem_norm_pilot.py` (`6b3d638c…`) were replaced, each by an atomic rename. `SNAPSHOT_COMMIT` now names `62cda4e` and the fix `588a36f`.
  - The worker's old snapshot copy was kept as `root.attempt1-62cda4e`, so the worker fetched the new snapshot.
- **homegpu01 worker, attempt 2 (10:50Z).** It is launched by `jobs/capsprom-stem-norm-pilot-v1.sh` (`e708bcd4…`) with `setsid nohup` and `CUBLAS_WORKSPACE_CONFIG=:4096:8`.
  - PID 8089; log `jobs/capsprom-stem-norm-pilot-v1.log`; atomic exit-code file `jobs/capsprom-stem-norm-pilot-v1.exit`. Attempt 1's exit file was kept as `.exit.attempt1`.
  - The worker module (`806815ff…`) equals the repository file.
  - It resumed the same lease. Folds 0 and 1 of `…putida…--R0--s42` were accepted at 10:51:11Z and 10:52:03Z, at about 50 s per P. putida fit on the GTX 1080.
- **Registry.** `capsprom-stem-norm-pilot-v1-worker-homegpu01-1` in `manifests/remote_jobs.json`.
- **bioserver03 worker.** Not launched. The E16 screening (PID 9034, 15.5 h elapsed) still holds the GPU. It joins when E16 ends and has been returned.
- **State.** Training of the pilot has started; no test partition is read. The test step and the E15 and E16 residual screenings stay paused (R-442, R-445).

## R-465 — 2026-12-02: Revised residual stem block proposal drafted

At the owner's request ("Yes, draft it"), after a critical review of the feasibility pilot (R-462), `specs/residual_stem_block_v2_proposal.md` was drafted. It is not approved, and no code, contract, or run was made.

- **Diagnosis.** The pilot's differences against B = 0 (-0.123 to +0.051) are inside the noise: a cross-GPU difference of up to 0.014, a C. pneumoniae fold 0 of about 128 rows, and seed variance not measured. The direction follows the dataset rather than the arm. The current block does not start as the identity, adds unbounded scale to the stem (R-441, R-445), costs 6F^2 per block (s20 B = 2 is 4.88 times the base), and widens the receptive field by only 4 nt per block.
- **Variants.** `identity_start` (no post-add ReLU, second convolution zero at start, same parameters) and `bottleneck` (F/4 bottleneck, dilation 1 then 2, zero-start output; s20 B = 2 is 1.45 times the base). The current block is named `post_add`. B = 0 stays bit-identical, and the default variant leaves the payload unchanged.
- **Pilot v2.** 7 arms per base, 3 seeds, the trio, fold 0: 126 fits on homegpu01, about 75 min. It runs after the stem normalization pilot readout (R-463, R-464) and carries its stem choice. The decision rule is fixed in the spec: `identity_start` by default when eligible, `bottleneck` only if it beats `identity_start` by more than the measured seed noise. The pilot chooses the block, never the values of B.
- **Consequences.** The E15 residual screening v1 release (R-427) would be superseded by a successor contract and release, never launched. E16 and D3 would take the same variant (R-416).
- **Open questions.** Four for the owner: the pilot shape, splitting the bottleneck from the dilation, reuse of the trio, and waiting for the stem pilot.

## R-466 — 2026-12-02: Revised residual block pilot shape decided

- **Decision (project owner, 2026-12-02, "Avance com a opção B").** Question 1 of `specs/residual_stem_block_v2_proposal.md` (R-465) is closed: the block pilot runs both new variants, `identity_start` and `bottleneck`, against `post_add` and B = 0, with seeds 42 to 44: 7 arms per base and 126 fits.
- **Reason.** One pilot answers both questions: whether an identity start is enough, and whether lower capacity and wider context help beyond it. A later third pilot would cost a full contract, release, and transfer cycle, far more than the extra 36 small fits. The decision rule of section 4 keeps `identity_start` as the default; `bottleneck` replaces it only if it wins by more than the measured seed noise.
- **State.** Questions 2 to 4 are still open, and the proposal is not approved. No code, contract, or run exists. The pilot still waits for the stem normalization readout (R-463, R-464), unless question 4 is answered otherwise.

## R-467 — 2026-12-02: Revised residual block: bottleneck and dilation split

The owner answered question 2 of `specs/residual_stem_block_v2_proposal.md` (R-465): the bottleneck and the dilation are separate variants ("Separados"), so the block pilot shows which one helps.

- `bottleneck`: F/4 bottleneck with zero start and no dilation (s20 B = 2 is 1.45 times the base).
- `dilated`: `identity_start` with dilation 1, then 2 (same cost as `post_add`).
- Their combination is not in the pilot; it needs a successor if both pass.
- The pilot becomes 9 arms per base, 162 fits, about 95 min on homegpu01, rough. In decision rule 3, either variant replaces `identity_start` only if it beats it by more than the seed noise floor; if both do, the higher median wins and the owner is told.
- Questions 3 (reuse of the trio) and 4 (waiting for the stem pilot) stay open. Nothing was approved, run, or committed.

## R-468 · 2026-12-02 · Global CNN screening (E16 stage 1) returned and read out

- **Ownership.** The owner moved responsibility for the global CNN study (E16) to the session
  that ran the routing ablation (E8), and closed the session that had launched the screening
  (R-407).
- **End.** The screening of R-375 and R-407 ended on bioserver03 at 12:55:46Z with exit code 0,
  after 10 h 51 min 48 s. All 1,920 jobs completed, none failed, and the log has no traceback.
- **Return.**
  - `plan.json` (`3618ecd7…`) and `mlflow.db` (`f4ec6f43…`, `PRAGMA integrity_check` ok, 1,920
    runs) were copied to `outputs/remote_snapshots/cnn_global_recon_study_v2/`. Both hashes
    match the host.
  - Checkpoints (13 GB) stay on the host.
  - Row E16 was removed from `/mnt/nupeb/dprom/ops/resume_jobs.tsv` (backup
    `resume_jobs.tsv.bak-20261202-e16`); the table is now empty. The registry entry is
    `completed`.
- **Readout.** `scripts/analyze_e16_screening_rule_a.py` ran unchanged (with `src:.` on
  `PYTHONPATH`). The report is `outputs/e16_screening_readout/report.json` (`6e43da2b…`), kept
  local. Plan identity `ee055bb217f72132`, not provisional, 64 of 64 configurations scored.
  - **Scores.** The weighted fold-0 trial score ranges from 0.2991 to 0.7204, with a median of
    0.6484.
  - **Rule A.** The best configuration is c61 (0.7204; one layer of 43 filters, kernel 11,
    pool 4, dense 20, 16,617 parameters). Within δ = 0.01 only c10 joins (0.7125; one layer of
    245 filters, kernel 17, pool 4, dense 172, 691,663 parameters). The lean set is the same
    two configurations.
  - **Rule A space before the extension:** one layer; filters 43 to 245; kernel 11 to 17;
    pool 4; stride 1; dense units 20 to 172; learning rate 5.153e-5 to 4.275e-4; batch size
    16 or 64.
  - **Starting-trial extension** (the study contract's `frozen_space_rule`). All four starting
    trials lie outside the rule A space: the published CNNProm (`cnnprom_usual`) on kernel,
    pool, and learning rate; the two Table 2 CNNs on layers, pool, learning rate, and kernel
    or filters; the matched CNN (D3) on layers, filters, kernel, pool, and stride. The
    extension widens layers, filters, kernel, pool, stride, and learning rate.
  - **Decode check:** 4,096 points, no failure.
- **Proposed frozen space for the global CNN, for owner approval:**
  - one or two layers; filters 43 to 256; kernel 7 to 21 (odd); pool 0, 2, 4, or 12;
    stride 1 or 2; dense units 20 to 172;
  - learning rate 5.153e-5 to 1e-3; batch size 16 or 64.
- **Notes for the decision.**
  - The equivalent set has two members, so the rule A ranges rest on two points; most of the
    proposed space comes from the extension.
  - Batch size 32 is not in the space, because neither rule A member nor any starting trial
    uses it, although its median score by axis (0.6598) is close to that of 16 (0.6607).
- **State.** No successor contract is written; the search, final-fit, and test gates of
  `configs/cnn_global_recon_study_v2.yaml` stay closed. No test partition was read. The
  bioserver03 GPU is free.

## R-469 · 2026-12-02 · Stem normalization pilot (N0, F1): bioserver03 worker joins

- **Start condition (R-464 release).** The E16 stage-1 screening ended at 12:55:46Z with exit
  code 0 and was returned and read out (R-468). The bioserver03 GPU was free (0 %, 1 MiB), and
  no other approved job was queued for it: the E15 and E16 residual screenings are drafts.
- **Launch (13:00:28Z).** `jobs/capsprom-stem-norm-pilot-v1.sh` (`aa7318c4…`) under
  `/mnt/nupeb/dprom/capsprom_worker`, started with `setsid nohup` and
  `CUBLAS_WORKSPACE_CONFIG=:4096:8`.
  - Worker PID 31832, coordinator `local:/mnt/nupeb/dprom/coordinator`.
  - Log `jobs/capsprom-stem-norm-pilot-v1.log`; atomic exit-code file `jobs/capsprom-stem-norm-pilot-v1.exit`.
  - The worker module (`806815ff…`) equals the repository file.
  - The worker leased the block `…putida…`, seed 45, and started fold 0 of `--R0--s45` at
    13:00:56Z. The fold reached the GPU (about 3 GB) by 13:01:34Z.
- **Progress at launch.** 108 of 1,600 fold jobs completed, all by homegpu01 on P. putida.
  These counts are descriptive only; the decision rule waits for the full plan.
- **Registry.** `capsprom-stem-norm-pilot-v1-worker-bioserver03-1` in `manifests/remote_jobs.json`.

## R-470 · 2026-12-02 · Frozen space of the global CNN (E16) approved and written into the v3 draft

- **Decision.** The owner approved the frozen space proposed in R-468 as it stands ("Aprovar o
  espaço"), with both notes known: the equivalent set has two members (c61, c10), so most of
  the space comes from the starting-trial extension, and batch size 32 is outside it by the
  mechanics of the rule.
- **Contract.** The space is written into `stage_2_search.frozen_space` of the existing draft
  `configs/cnn_global_recon_study_v3.yaml` (R-431), in the field form of `CnnSearchSpace`:
  layers 1 or 2; filters 43 to 256; kernels 7 to 21 (odd); pools 0, 2, 4, 12; strides 1, 2;
  dense units 20 to 172; learning rate 5.153e-5 to 1e-3; batch sizes 16, 64. The rule A source
  is filled in; the residual source stays PENDING, and `stem_residual_blocks` stays at 0 until
  the E16 residual screening (R-423) is read. That screening waits for the collapse fix
  (R-445). The status moves to `draft_pending_residual_readout`; file hash `8d76b22f…`.
- **Tests.** `tests/test_cnn_global_recon_study_v3.py` checks that the space loads, that it
  holds c61, c10 and all four starting trials, and that every gate stays closed. `make check`:
  1,113 passed, 1 skipped.
- **State.** No gate opens. The contract still needs the residual readout and then the owner's
  approval of the whole contract; the search needs its own release.

## R-471 · 2026-12-02 · Median against max epoch rule: decision, contract draft, and provisional records

- **Decision (project owner, 2026-12-02, forked side session relayed to the main session).**
  The neural epoch rule is chosen between the lower median of the five fold best epochs
  (rule A, R-098) and their maximum. The owner first weighed the max and a trimmed rule
  (second largest), then kept only these two, and required that "Ao final, a metodologia
  principal deverá utilizar apenas a que garante maior ganho em MCC". The owner confirmed
  the design ("Confirmo") and, asked in the main session, that it replaces the epoch-floor
  sensitivity ("Sim, substitui").
- **Design, fixed before any measurement.**
  - Candidates and scope: lower median against max of the fold best epochs, per dataset ×
    configuration × seed, as rule A.
  - No test data: inner folds only, decided before any test gate opens.
  - Measurement, leave one fold out: for each inner fold f of a seed, each rule picks its
    epoch from the best epochs of the other four folds (the lower median of four is the
    second smallest), and fold f's validation MCC is read at both epochs. The paired
    difference MCC(max) − MCC(median) is summarized per unit and dataset by its median over
    the 50 folds (10 seeds × 5 folds).
  - Criterion: the median of those dataset medians over every unit and dataset (74 cells:
    G3 36, G1 `cnnprom_usual` 36, G1 Table 2 *E. coli* 1, G1 Table 2 *B. subtilis* 1). The
    max becomes the primary rule only if the gain is at least δ = 0.01 (equal within 1e-12
    counts, R-226); otherwise, a tie included, the median stays.
  - One global rule for the protocol, applied to every group and to both sides of every
    contrast (G1, G2a, G3, E15, E16, transfer fine-tuning). The losing rule is a
    sensitivity with no confirmatory p-value.
  - Curve extension: a fold whose curve ends before the max epoch of the other four is
    rerun without early stopping up to 50 epochs, with the stored-curve reproduction check
    of R-315.
- **Epoch-floor sensitivity replaced.** max(selected, K) (R-315 to R-327) is no longer a
  sensitivity of the protocol, and its R-327 extension to E15 and E16 lapses. Its contract,
  K records, reruns, and floor fits (R-319, R-323) stay as history. Its 950 rerun curves
  are inputs of this comparison.
- **Contract.** `configs/epoch_rule_comparison_v1.yaml`, status
  `draft_pending_owner_approval`, every gate closed. It reuses the epoch-floor units, and
  pins the four curves records and the three floor measurement plans by hash (equal to the
  returned snapshots of R-319).
- **Code.** `src/capsprom/epoch_rule_comparison.py` (`rule_epochs`, `compare_unit`,
  `decide`, `create_plan`) and `scripts/run_epoch_rule_comparison.py` (`compare`, `measure`,
  `decide`, `report`). The loader, measurement loop, equivalence check, and G1/G3 training
  paths come from `capsprom.epoch_floor`. Tests: `tests/test_epoch_rule_comparison_v1.py`.
- **Provisional records** (`manifests/provenance/epoch_rule_comparison_v1/`, inner
  validation only). Folds that need extension: G3 183 (24 datasets), G1 Table 2 *E. coli*
  0 (its record is final), G1 Table 2 *B. subtilis* 4, G1 `cnnprom_usual` 123 (13
  datasets). That is 310 reruns, about 2 h on the RTX 3060 by the per-fold times of R-319.
- **Disclosure.** While sizing the reruns, the coverage count also printed medians of the
  paired difference over the folds already covered. Those medians leave out exactly the
  folds whose max epoch lies late, so they are biased. They were not used, and the rule
  above was fixed before they were seen.
- **Next.** Owner approval of the contract, then a measurement release for the 310 reruns.

## R-476 · 2026-12-02 · Global CNN residual stem screening contract completed with c61 and c10

- **Request.** The owner asked to complete the residual stem screening contract of the
  global CNN (E16, R-423) with the lean set of the rule A readout (R-468).
- **Contract.** `configs/cnn_global_recon_residual_screening_v1.yaml` now pins the stage-1
  plan (`3618ecd7…`) and the rule A readout. It lists the members c61 and c10, and holds the
  configurations block written by `scripts/analyze_e16_residual_screening.py:configurations`:
  each member with 0, 1 and 2 residual stem blocks, six configurations. The trainable
  parameters are 16,617, 27,797 and 38,977 for c61, and 691,663, 1,052,303 and 1,412,943 for
  c10. Planned fits: 180 (6 configurations × 30 datasets × fold 0). The readout rule is
  unchanged. File hash `6a5ceee5…`; the status stays `draft_pending_owner_approval`, and every
  gate is closed.
- **Check.** Against the returned stage-1 plan, the readout script accepts the pin and the
  lean set and refuses only the missing screening plan. Tests updated; `make check`: 1,113
  passed, 1 skipped.
- **Still pending.** The choice of the collapse fix (R-445): if it changes the stem block or
  the training rule, a new versioned contract replaces this one. Then owner approval, and the
  release draft (R-437) completed with this contract's hash and 180 fits.

## R-472 · 2026-12-02 · Epoch-rule comparison approved in design; measurement release drafted

- **Approval (project owner, 2026-12-02, "Aprovo o contrato").** The owner approved
  `configs/epoch_rule_comparison_v1.yaml` as drafted in R-471, with the criterion over the
  74 unit × dataset cells. Status `design_approved_execution_blocked`;
  `owner_contract_approval` true; file hash `87168f42…`. The approval leaves the rule,
  measurement, and units blocks untouched, so the provisional records keep their rule hash.
- **Release.** `configs/epoch_rule_comparison_v1_measurement_release_v1.yaml`, status
  `draft_pending_owner_authorization`. It pins the three provisional records that list
  folds (G3 183, G1 Table 2 *B. subtilis* 4, G1 `cnnprom_usual` 123; 310 fits, about 2 h)
  on bioserver03, one unit at a time. Every gate stays closed until the owner authorizes it.
- **Tests.** `tests/test_epoch_rule_comparison_v1.py` checks the approval, the pinned records,
  the 310-fit total, and the closed gates.
- **Next.** Authorization of the release, then commit, staging, and the run.

## R-473 · 2026-12-02 · Epoch-rule measurement release authorized

- **Decision (project owner, 2026-12-02, "Autorizo o release").**
  `configs/epoch_rule_comparison_v1_measurement_release_v1.yaml` (`fee133e2…`) now has
  status `authorized` and `measurement_enabled` true; `refit_enabled` and
  `test_evaluation_enabled` stay false. It pins the approved contract (`87168f42…`) and
  the three provisional records of R-471: 310 reruns on bioserver03, one unit at a time
  (g3, g1_table2_bacillus, g1_usual).
- **Start condition.** The RTX 3060 of bioserver03 is not shared. At authorization it was
  held by the stem normalization pilot worker (N0, F1; R-469), so the start waits until
  that worker leaves the GPU or the owner orders otherwise.
- **Tests.** `tests/test_epoch_rule_comparison_v1.py` checks that the contract accepts the
  release for `measurement_enabled` and that no other gate opens.
- **State.** Nothing was sent or started. No test partition was read.

## R-474 · 2026-12-02 · Global CNN residual stem screening release completed except for the contract hash

- **Request.** The owner asked to complete the release draft of the global CNN residual stem
  screening (E16, R-437) with the contract hash and 180 fits.
- **Written.** `configs/cnn_global_recon_residual_screening_v1_release_v1.yaml` now lists the
  six configurations (c61 and c10 with 0, 1 and 2 blocks, R-476) and caps the run at
  180 fits. The GPU estimate is about 1 to 2 h, from the stage-1 rate of about 20 s per fit
  (R-468). The memory check names c10-res2 (245 filters, two blocks, batch 64). File hash
  `a8d885a7…`; status `draft_pending_owner_authorization`, every gate closed.
- **Hash not written.** The release must pin the hash of the approved contract, and the
  approval rewrites the contract (status and `owner_study_approval`). The field stays PENDING
  until the owner approves the contract. Pinning it then also requires the choice of the
  collapse fix (R-445).
- **Test.** `tests/test_cnn_global_recon_residual_screening_v1.py` checks the fit count and
  the configuration list against the contract. `make check`: 1,118 passed, 1 skipped.
- **Note.** The contract completion was first logged as a second R-472 (commit
  `c839872`), beside the epoch-rule approval; it is renumbered R-476 (owner instruction, 2026-12-02).

## R-475 · 2026-12-02 · Epoch-rule measurement staged; start waits for the stem normalization pilot

- **Instruction (project owner, 2026-12-02, "Esperar o piloto").** The release of R-473
  forbids sharing the RTX 3060. The stem normalization pilot worker (N0, F1; R-469, pid
  31832) holds it, so the start waits for that worker. bioserver04 was offered by the owner
  but is not used: it has no GPU, and a CPU rerun could not reproduce the stored GPU curves
  bit for bit, which the equivalence check requires.
- **Staging.** The LF git archive of the authorizing commit `bebe19b` (it holds the
  contract `87168f42…` and the release `fee133e2…`) was extracted into
  `/mnt/nupeb/dprom/capsprom_g3_local_study_v1` and `/mnt/nupeb/dprom/g1_local_v1`. In
  each, 1,127 files were verified by SHA-256, and `CODE_COMMIT` holds the full hash (the
  earlier one, `4c5d34d`, is kept in `logs/`). Per unit (g3, g1_table2_bacillus,
  g1_usual), on the host: the release was accepted, the curves record and the provisional
  record match their pins, and no plan existed.
- **Waiter.** `wait_then_run_epoch_rule_measure.sh` (pid 68223, `setsid nohup`, from
  16:44:31Z) polls every 120 s until pid 31832 ends. It then requires three checks 60 s
  apart with GPU memory under 100 MiB and no capsprom Python process, and only then runs
  `run_epoch_rule_measure.sh`. That launcher runs g3 (183 reruns), then
  g1_table2_bacillus (4), then g1_usual (123), stops at the first failed unit, and writes
  `logs/exit_code_epoch_rule_measure` atomically. The waiter log is
  `logs/wait_epoch_rule_measure.log`.
- **Registry.** `epoch-rule-comparison-v1-measurement` was added to
  `manifests/remote_jobs.json` as `waiting_for_gpu`. A row in the boot-resume table
  (R-448) is added once the launcher is running.
- **State.** Nothing trains yet. No test partition was read.

## R-477 — 2026-12-02: Weight decay and one-cycle pilots proposed

At the owner's request ("Desejo realizar 2 pilotos. Um para AdamW e outro para OneCycle (este com todas as 50 épocas)"), `specs/training_protocol_pilots_proposal.md` drafts two training protocol pilots.

- **Shared design.** The recon pilot trio (R-449), s20 and s47 at B = 0, inner fold 0, seeds 42 to 44, on homegpu01 after the stem normalization pilot readout (R-463, R-464), whose stem choice every arm carries.
- **Weight decay pilot (AdamW).** Adam with no decay against AdamW at 1e-4, 1e-3, and 1e-2, under the current epoch rule: 72 fits, about 40 min, rough.
- **One-cycle pilot.** `fixed-50` and `onecycle-50` (all 50 epochs, no early stop) and `fixed-es` (the current protocol as reference): 54 fits, about 50 min, rough. It chooses no epoch rule; that stays with the epoch-rule comparison (R-472, R-475).
- **Decision rules.** Fixed in the spec before any score: a change is proposed for the protocol only if it has no collapse and its median seed-mean paired difference beats the seed noise floor; validation only, no test file.
- **Open questions.** The order of the two pilots, and whether a combination pilot precedes adopting both. Nothing was approved, run, or committed.

## R-478 — 2026-12-02: Weight decay pilot runs before the one-cycle pilot

The owner answered question 1 of `specs/training_protocol_pilots_proposal.md` (R-477) with "AdamW primeiro": the weight decay pilot runs first, then the one-cycle pilot, both after the stem normalization pilot readout (R-463, R-464). Question 2 (a combination pilot before adopting both) stays open. Nothing was approved, run, or committed.

## R-479 — 2026-12-02: No combination pilot for weight decay and one-cycle

The owner answered question 2 of `specs/training_protocol_pilots_proposal.md` (R-477) with "Não": if both the weight decay pilot and the one-cycle pilot pass, each change is adopted on its own result, without a combination pilot. Both questions of the spec are now decided (R-478, R-479). Nothing was approved, run, or committed.

## R-480 — 2026-12-02: Revised residual block: reuse of the pilot trio accepted with a sensitivity readout

The owner answered question 3 of `specs/residual_stem_block_v2_proposal.md` (R-465) with "Opção B": the block pilot keeps the recon pilot trio (C. pneumoniae, S. typhimurium, P. putida), whose fold 0 is validation and never test, and the successor of the E15 residual screening contract adds a sensitivity readout without the trio (27 datasets) that reports whether the admitted values of B change. It costs no fit. The reuse can bias the screening only slightly in favor of the chosen block: rule 2 picks `identity_start` without a score, and the trio is 3 of 30 datasets. Question 4 (wait for the stem normalization pilot) stays open. Nothing was approved, run, or committed.

## R-481 — 2026-12-02: Revised residual block pilot waits for the stem normalization readout

The owner answered question 4 of `specs/residual_stem_block_v2_proposal.md` (R-465) with "Sim, esperar": the block pilot runs only after the readout of the stem normalization pilot (R-463, R-464) and carries its stem choice (N0, F1, both, or neither) in every arm, B = 0 included, so it is never rerun because of that choice. All four questions of the spec are now decided (R-466, R-467, R-480, R-481). Nothing was approved, run, or committed.

## R-482 — 2026-12-03: Residual stem feasibility pilot training rows removed from homegpu01

- **Action (project owner, 2026-12-03, "Prossiga com as sugestões de apagar").** At 2026-12-03T00:37Z the host copy of the training rows of the residual stem feasibility pilot (R-452, R-456, R-462) was deleted, as its release prescribes once the readout ends: the 6 files (training file and fold manifest of C. pneumoniae, S. typhimurium, and P. putida, 2.9 MB) under `/home/lauro/capsprom_runs/capsprom_global_recon_residual_pilot_v1/data/interim/prokaryotic_recon_training_v1/`. The originals stay on bioserver03, pinned by the materialization record (`10056b10…`).
- **Kept.** Checkpoints, per-fit results, `plan.json`, and the MLflow store in `outputs/` (1.5 GB) stay on the host until the stem normalization pilot readout (R-463, R-464), as material to diagnose the s20-res2 ×2 learning-rate collapse; the readout copies were already returned and verified (R-462). The `data/README.md` of the code archive stays.

## R-483 — 2026-12-03: SparseCapsProm pilot (pilot T): base, sparse map, and rank-2 arms decided

- **Decisions (project owner, 2026-12-02, in a forked session).** "G3 lock + entmax": the SparseCapsProm pilot runs at the S2g form of the G3 lock of each dataset (D1), as pilot S did, and does not wait for the Efficient CapsProm readout (R-450, R-455); its sparse map is entmax-1.5 (D2). "Sim, T4 e T5": the rank-2 positional arms T5 (`capsprom_effcaps_rank2`) and T4 (`sparsecapsprom_rank2`) join the 2 × 2 factorial (D6). "Código + benchmark": the current step is code and a benchmark only. The owner confirmed in this session that the spec records these decisions ("Sim, atualizar").
- **Code.** Commit `803493d`: exact entmax-1.5, shared votes, and rank-2 positional votes (`POSITIONAL_RANK = 2`, `U` initialized at zero) in `capsprom_efficient.py`, with tests.
- **CPU benchmark (reference configuration, N = 1,056, batch 64; ratios only, host load varied).** Parameters and step-time ratio against S2g: T1 350,274 and 1.00; T2 88,130 and 0.96; T3 88,130 and 1.00; T5 123,970 and 1.09; T4 123,970 and 1.19. No GPU benchmark: homegpu01 was running the Efficient CapsProm search.
- **Spec.** `specs/sparse_capsprom_proposal.md` updated: decisions in its status and section 10, the rank-2 factor (section 3.3), arms T0 to T5, 225 new fold jobs (about 2.5 to 3 h on homegpu01), and the E8 evidence (R-457, R-461) as motivation: dynamic routing stays near uniform because many small votes dilute, and sparse pooling changes that regime. D3 (gain initialization), D4 (host), and D5 (dimension sweeps) stay open.
- **State.** Nothing was approved, versioned, or run. No contract, release, gate, dataset, or split changed. No test partition was read.

## R-484 · 2026-12-02 · σ70 −10 box and TSS class of the confident-learning suspects

- **Question.** Is the low-MCC label diagnosis (R-454, F-227) tied to the type of TSS or to
  the promoter signal at the declared TSS? This was step 1 of the follow-up, asked by the
  owner after R-454.
- **Datasets.** iPro-MP 15 *P. putida*, 02 *B. japonicum*, 17 *S. meliloti* and 10 *E. coli*
  K-12, plus the high-MCC control 01 *A. baumannii*. The control 09 *C. glutamicum* was left
  out because no GFF of its assembly (NC_006958.1) is held. The choice was made after seeing
  results, so there is a forking-paths risk.
- **Method (exploratory, outside any contract).** Training files of
  `prokaryotic_orig_common_training_v2` only; no test partition was read.
  - **Suspects.** Suspect positives were recomputed with the R-454 rule (same models and
    seeds). The rates match R-454: 23.5% of the *P. putida* single-locus positives.
  - **TSS position.** For each single-locus training positive, the TSS was taken at window
    index 60 of its `loci.csv` locus from build `grouped_domain_window_v6`. Every window was
    re-extracted from the RefSeq assembly: 0 mismatches in all five datasets. The NC_002947.3
    coordinates of *P. putida* are therefore exact.
  - **TSS classes.** The classes follow Sharma et al. (2010) against the RefSeq `gene`
    features, assigned exclusively in this order: primary, internal, antisense, orphan.
  - **−10 box.** The rate of the exact hexamer `TAnnnT` was compared with the rate in the
    negatives, at −12 and at every offset.
  - The scripts stayed in the session scratchpad: `tss_class.py`, `flip.py`, `box10.py` and
    `negcls.py`.
- **Result: −10 box.** Each value is the ratio of the positive rate to the negative rate of
  `TAnnnT` starting at −12.

  | Dataset | All positives | Non-suspect | Suspect |
  |---|---|---|---|
  | 15 *P. putida* | 1.06 | 1.13 | 0.83 |
  | 02 *B. japonicum* | 11.7 | 13.2 | 0.84 |
  | 17 *S. meliloti* | 22.9 | 28.7 | 0 |
  | 10 *E. coli* | 11.8 | 13.7 | 0.98 |
  | 01 *A. baumannii* | 15.5 | 16.3 | 0 |

  - The *P. putida* positives have no peak at any offset. The largest ratio is 5.0 at +8, at
    a rate of 1.1%.
  - Datasets 02 and 17 are as GC-rich as *P. putida* and still show the box.
- **Result: TSS class.**
  - In *P. putida*, internal and primary positives are enriched among suspects (39.8%
    suspect, odds ratio 3.1; and 34.5%, 2.1). Antisense positives, 44% of the class, are
    depleted (8.9%, 0.18).
  - In 02, 17 and 10, internal positives are enriched (odds ratio 1.5 to 2.4) and primary
    ones depleted (0.4 to 0.7).
  - In control 01 no class differs (p > 0.6).
- **Result: strand flip.** The flip hypothesis is rejected. Reverse-complemented windows show
  no TSS purine or −10 signal in any class.
- **Finding F-228.** In 02, 17 and 10 the suspect positives are the positives without a σ70
  −10 box at the declared TSS. In *P. putida* no group of positives has the box at the
  declared position or at any fixed offset. This is consistent with F-198 and F-189 (no TSS
  signature, no map), and with a window convention or a positive set that is not σ70
  TSS-anchored.
  - **Limits.** The exact `TAnnnT` is a crude proxy. The TSS classes depend on index 60,
    which is the point in doubt for *P. putida*. Other sigma factors were not scanned (step
    2). Without a KT2440 TSS map with sigma or condition data this stays a hypothesis.
  - Descriptive only; it is not used for model or feature selection.

## R-485 · 2026-12-03 · Stem normalization pilot (N0, F1): complete and read out; F1 adopted

- **End.** Every fold job of the campaign `capsprom-stem-norm-pilot-v1` completed: 1,600 of
  1,600 in `plan_state.json` (`4c2c1395…`). The homegpu01 worker ended at 00:44:17Z and the
  bioserver03 worker at 01:12:06Z, both with exit code 0 and no claimable unit left.
- **Readout.** `scripts/run_stem_norm_pilot.py readout` ran on the coordinator with the
  snapshot code (`62cda4e` plus fix `588a36f`; the script and `stem_norm_pilot.py` equal the
  repository files). It read only `plan_state.json` and the job state files of validation folds
  of train(D); it trained nothing and read no test partition. Output `readout.json`
  (`df0633e7…`). Both files were returned to
  `outputs/remote_snapshots/capsprom_stem_norm_pilot_v1/` and their hashes match.
- **Collapses** (best validation MCC below 0.05; 200 folds per arm, 4 datasets x 10 seeds x 5 folds):

  | Arm | Lock rate | Twice the rate (`-lr2`) |
  | --- | --- | --- |
  | R0 (lock) | 7 | 46 |
  | N0 (fixed-scale stem normalization) | 17 | 149 |
  | F1 (vote sum over sqrt(N)) | 0 | 0 |
  | N0F1 | 0 | 0 |

  R0-lr2 has 46 collapses (at least 10 required), so the pilot is conclusive.
- **Candidate checks** (contract decision rule, R-463):
  - **N0 fails all three.** At twice the rate it adds 112 collapses and removes 9 against R0
    (one-sided McNemar p = 1.0). At the lock rate it collapses more than R0 (17 against 7;
    15 of them on P. putida). Its median paired MCC drop exceeds 0.01 on P. putida (−0.013) and
    B. amyloliquefaciens (−0.012).
  - **F1 passes.** It removes all 46 R0-lr2 collapses and adds none (p = 1.4e-14). It has no
    collapse at the lock rate. Its median paired MCC difference against R0 is +0.001 to +0.011
    on every dataset.
  - **N0F1 fails the MCC check only.** It has the same collapse counts as F1, but its median
    paired MCC difference on C. pneumoniae is −0.017.
- **Decision: adopt F1.** It is the only candidate that passes. Against N0 at twice the rate,
  it removes 149 collapses and adds none (p = 1.4e-45).
- **Collapsed fits.** None of the 219 collapsed fits ever reached MCC 0.05. In 191 of them the
  validation MCC was 0 at every epoch (16 to 50 epochs; median about 19 to 22 per arm). The
  other 28 had small nonzero values but never reached 0.05. The collapse is present from the
  first epochs until early stopping; it is not a late divergence after learning.
- **Scope.** These are validation scores of inner folds, used only for this design decision;
  no score is reported as performance. The R-441 scale diagnostic on the best checkpoints has
  not run; the checkpoints stay on the coordinator for it.
- **Unblocked.** Three pilots waited for this readout and now carry F1 as their stem choice:
  the epoch-rule measurement (R-475), the revised residual block pilot (R-481), and the weight
  decay pilot (R-478). Their contracts are not changed here.
- **Worker copies.** The snapshot and outputs on homegpu01 (16 GB, with training rows and
  checkpoints) are still there. The release removes them after the pilot unless the owner
  decides otherwise; they are not removed yet.
- **Registry.** Both worker entries in `manifests/remote_jobs.json` are marked completed.

## R-486 · 2026-12-03 · Revised residual block: batch normalization variant added; block pilot runs last

- **Decision (project owner, 2026-12-03).** After the stem normalization pilot (N0, F1) adopted F1 (R-485), the owner answered the two points left open in `specs/residual_stem_block_v2_proposal.md` (R-465):
  - **Branch normalization ("Incluir bn_branch").** A fifth block variant, `bn_branch`, joins the revised residual block pilot (residual pilot v2): `h + BN_b(Conv_b(ReLU(BN_a(Conv_a(h)))))`, with the scale of BN_b zero at start, so it starts as the identity. It follows the reviewed literature, where every residual block uses batch normalization (`d7fd598`). It costs 4F parameters per block over `identity_start` (s20 B = 2: 3,484,224, 4.88 times the base; s47: 1,720,852, 1.54 times). The pilot has 10 arms per base and 180 fits, about 105 min on homegpu01, rough. The decision rule treats it like `bottleneck` and `dilated`: it replaces `identity_start` only if it beats it by more than the seed-noise floor.
  - **Order ("Bloco por último").** The block pilot runs after the weight decay pilot and the one-cycle pilot (R-477, R-478) and carries the optimizer and schedule they adopt, so it is not rerun if either is adopted.
- **Stem choice.** Every arm, B = 0 included, carries F1 (R-485); N0 is not used.
- **Contract.** `configs/capsprom_global_recon_residual_pilot_v2.yaml` is drafted only after both training protocol readouts, so it names that protocol once. No code, contract, release, or run exists yet.

## R-487 · 2026-12-03 · Epoch-rule measurement started on bioserver03

- **Start.** The stem normalization pilot worker (pid 31832, R-475) ended at
  2026-12-03T01:12:32Z with exit code 0. After three free-GPU checks, the waiter started
  `run_epoch_rule_measure.sh` at 01:15:32Z, under commit `bebe19b`. Unit g3 (183 reruns) runs
  first, then g1_table2_bacillus (4) and g1_usual (123).
- **Equivalence check.** At 01:24Z, 9 of the 183 g3 reruns had completed. Each has 50 epochs,
  and each reproduces its stored validation curve on every stored epoch
  (`agrees_with_stored_curve` true). The driver refuses a unit with any disagreement.
- **Pace.** About one rerun per minute on g3, so the 310 reruns take about 5 h. This is a
  rough estimate, longer than the 2 h of R-475.
- **Operations.** The row `epoch-rule-measure` was added to
  `/mnt/nupeb/dprom/ops/resume_jobs.tsv` (R-448). Its backup is
  `resume_jobs.tsv.bak-20261203-epoch-rule`. A dry run found the launcher running and skipped
  it. The registry entry `epoch-rule-comparison-v1-measurement` is now `running`.
- **State.** No test partition was read.

## R-488 · 2026-12-03 · Weight decay and one-cycle pilot contracts drafted

- **Request (project owner, 2026-12-03, "Redija os contratos dos pilotos de AdamW e one-cycle").** Two draft contracts from `specs/training_protocol_pilots_proposal.md` (R-477 to R-479): the weight decay pilot (AdamW), `configs/capsprom_weight_decay_pilot_v1.yaml`, and the one-cycle pilot, `configs/capsprom_onecycle_pilot_v1.yaml`. Both are `draft`, with every gate closed; `tests/test_capsprom_training_protocol_pilots_v1.py` checks the pins, the bases, the fit counts, and the gates.
- **Shared.** The recon pilot trio, inner fold 0, seeds 42 to 44, s20 and s47 at B = 0 with F1 (vote sum over sqrt(N)) in every arm, as the stem normalization readout adopted (R-485, readout `df0633e7…`). homegpu01, one pilot at a time, weight decay first, then one-cycle, then the revised residual block pilot (R-478, R-486).
- **Weight decay pilot.** Adam (control) against AdamW at 1e-4, 1e-3, and 1e-2, decay on every trainable parameter, the current epoch rule; 72 fits. Decision rule as in the proposal, fixed in the contract.
- **One-cycle pilot.** `fixed-50`, `onecycle-50`, and `fixed-es`, all with Adam and no decay; 54 fits. Choices made in the draft for the owner to approve: OneCycleLR stepped per batch with the torch defaults and `cycle_momentum` false, so only the rate changes; no early stop through patience 50 with 50 epochs, which needs no new code. It chooses no epoch rule (R-472, R-475).
- **Change from the proposal.** The proposal assumed the trio's training rows were still on homegpu01; they were removed (R-482), so the release must copy them again from bioserver03, hash-checked against the materialization record.
- **Not done.** The code of section 5 of the proposal (the `weight_decay` field with the AdamW path, the `onecycle` schedule), the runner, the releases, and the owner's approval. No run exists.
- **Renumbered.** First written as a second R-487, at the same time as the epoch-rule measurement start (commit `ef7c80a`), which keeps R-487. This entry, both contracts, and commit `beb39c8` (whose message says R-487) refer to R-488.

## R-489 · 2026-12-03 · Weight decay and one-cycle pilot contracts approved

- **Approval (project owner, 2026-12-03, "Aprovo os dois contratos como estão").** The weight decay pilot (AdamW), `configs/capsprom_weight_decay_pilot_v1.yaml` (`187a2378…`), and the one-cycle pilot, `configs/capsprom_onecycle_pilot_v1.yaml` (`965ab6d7…`), drafted in R-488, are approved as drafted, including the three draft choices: decay on every trainable parameter, OneCycleLR stepped per batch with `cycle_momentum` false, and no early stop through patience 50 with 50 epochs.
- **State.** Status `design_approved_execution_blocked`; `owner_design_approval` is true, and training and test evaluation stay closed. Neither contract has a state file yet, so their hashes above are the approved versions.
- **Next.** The code of section 5 of `specs/training_protocol_pilots_proposal.md` (the `weight_decay` field with the AdamW path, the `onecycle` schedule, both dropped from the payload at their defaults), the runner, and one bounded release per pilot, the weight decay pilot first. No run exists.

## R-490 · 2026-12-03 · Weight decay pilot (AdamW) code implemented

- **Request (project owner, 2026-12-03, "Implemente o código do piloto de AdamW").** The code of section 5 of `specs/training_protocol_pilots_proposal.md` for the weight decay pilot (AdamW), approved in R-489.
- **Engine.** `NeuralTrainingConfig.weight_decay` (default 0.0) in `src/capsprom/neural_training.py`. At 0.0 the optimizer is `torch.optim.Adam` exactly as before and the field is dropped from the training payload, so every existing state hash stays valid; above 0.0 it is `torch.optim.AdamW` over every trainable parameter with that decay; a negative value is refused.
- **Runner.** `src/capsprom/weight_decay_pilot.py` and `scripts/run_weight_decay_pilot.py` (`run`, `readout`). `run` checks the contract pins, its arms, the training contract's epoch rule (50, patience 15), and the owner approval; `training_enabled` is closed in the contract, so it needs an authorized release that opens that gate alone. Each fit is a `ReconFit` on fold 0 (hash-checked materialized files, no test file), with F1 and the arm's decay set through `adjust`; one resumable plan per (seed, arm). `readout` applies the contract's decision rule to the plans.
- **Tests.** `tests/test_capsprom_weight_decay_pilot_v1.py`: Adam default and payload unchanged, AdamW type and decay, training with AdamW, the contract load, the arm adjustment, the refusal without a release, and the decision rule on synthetic plans. `make check`: 1,128 passed, 1 skipped.
- **Not done.** The release (data transfer to homegpu01, since the trio's rows were removed in R-482, and a one-batch check), the run, and the readout. The contract's `runner: not built` line is left as approved; this entry records the runner.

## R-491 · 2026-12-03 · Epoch-rule comparison: the lower median stays the primary rule

- **Measurement.** `run_epoch_rule_measure.sh` ended at 2026-12-03T04:27:46Z with exit code 0
  (R-487). All 310 listed folds were rerun to 50 epochs: g3 183, g1_table2_bacillus 4,
  g1_usual 123. Every rerun reproduces its stored curve on every stored epoch. There were no
  errors, and no fold needed a second attempt. The plan states and MLflow stores were copied
  to `outputs/remote_snapshots/epoch_rule_comparison_v1/<unit>/`, and their SHA-256 matches
  the host: plans g3 `182ede28…`, g1_table2_bacillus `d8647a49…`, g1_usual `88587cd4…`.
- **Inputs.** The pinned floor measurement plans were read from
  `outputs/remote_snapshots/epoch_floor_sensitivity_v1/<unit>/`, where their hashes match the
  pins (g3 `c12dd6fc…`). On the host, the g3 plan at the pinned path was later extended with the
  floor fits (now `97eb17c8…`), so the driver refused it there. That is the intended
  behaviour.
- **Final records.** They are in `manifests/provenance/epoch_rule_comparison_v1/`, and none
  lists a fold still needing extension: g3 `2a54f3f9…`, g1_table2_ecoli `a542492f…` (identical
  to its provisional record), g1_table2_bacillus `e720d392…`, g1_usual `52368f95…`.
- **Decision.** It is in `decision.json` and uses rule `ea8f2864…`, with no test data.
  - Over the 74 unit × dataset cells, the median paired difference MCC(max) − MCC(median) is
    0.0, below δ = 0.01. **The lower median of the fold-best epochs (rule A, R-098) stays the
    primary rule; the max is the sensitivity, with no p-value.**
  - Of the 74 cells, 35 are above zero, 11 are zero, and 28 are below. The cells range from
    −0.034 to 0.020 (quartiles −0.003 and 0.005, mean 0.0004).
  - The per-unit medians are: g3 −0.002, g1_table2_ecoli 0.0, g1_table2_bacillus 0.008,
    g1_usual 0.003.
  - Across the 3,700 leave-one-fold-out folds, the max is 6 epochs later than the median
    (median gap). The two rules pick the same epoch in 187 folds. The max scores higher in
    1,724 folds and lower in 1,659.
- **Consequence.** No refit and no new execution contract are needed. The strategy A refits
  under rule A stand.
- **Operations.** The row `epoch-rule-measure` was removed from
  `/mnt/nupeb/dprom/ops/resume_jobs.tsv`. Its backup is
  `resume_jobs.tsv.bak-20261203-epoch-rule-done`, and the table is empty again. The registry
  entry is `completed`.

## R-492 · 2026-12-03 · Weight decay pilot (AdamW): release drafted; a commit message mix-up recorded

- **Request (project owner, 2026-12-03, "Commit e release").** The code of R-490 was committed as `2174a7a`. The release `configs/capsprom_weight_decay_pilot_v1_release_v1.yaml` is drafted (status `draft`, `training_enabled` false); `tests/test_capsprom_weight_decay_pilot_v1.py` checks its pins and that it opens `training_enabled` alone once authorized.
- **Release.** It pins the approved contract (`187a2378…`, R-489), the training contract, the materialization record, and code commit `2174a7a`. Host homegpu01 as the contract fixes; 72 fits, under 1 GPU hour, rough. The trio's training rows are copied again from bioserver03 with hash checks on every hop (they were removed in R-482) and stay for the one-cycle pilot. No separate memory check: the larger s20-res2 arm already trained on that GPU (R-460, R-462). On 2026-12-03 at 09:41Z homegpu01 did not answer ssh ("No route to host"), so the launch waits for it.
- **Commit mix-up (no content lost).** `2174a7a` also swept in the epoch-rule entry R-491, written into the shared working copy between the diff check and the commit; `e5347d9` took it back out of the committed log. The `git commit --amend` that then fixed the message of `e5347d9` ran after the epoch-rule session had committed `2a48bdd` ("Decide the epoch-rule comparison: the lower median stays primary (R-491)"), so it amended that commit instead: `ee08c6d` holds exactly the tree and parent of `2a48bdd` (checked) under the message "Leave the epoch-rule log entry R-491 to its own session". Another session had already committed `60f5567` on top, so the history is not rewritten; `ee08c6d` is the epoch-rule decision commit of R-491. This session no longer amends in the shared checkout.
- **Not done.** The owner's authorization of the release, the transfer, the dry check, the run, and the readout.

## R-493 · 2026-12-03 · Weight decay pilot (AdamW) release authorized

- **Authorization (project owner, 2026-12-03, "Commit, then authorize").** The release `configs/capsprom_weight_decay_pilot_v1_release_v1.yaml`, drafted in R-492 and committed as `9cfb9b0`, is authorized: `training_enabled` is true, `test_evaluation_enabled` stays false. Authorized release hash `c3d36f0e…`.
- **Not launched.** The launch waits for homegpu01, which did not answer ssh at 09:41Z. Before it: the transfer of the trio's rows with hash checks, the LF code archive, and the dry check of the release.

## R-494 · 2026-12-03 · Weight decay pilot (AdamW) moved to bioserver03; contract 0.2.0 re-approved, release v2 authorized

- **Decision (project owner, 2026-12-03, "Aprovo").** homegpu01 did not answer ssh (timeout, after "No route to host" at 09:41Z), so the pilot runs on bioserver03. No state file or run of the pilot existed, so the contract was changed in place to version 0.2.0 (`6337f85a…`) and re-approved by this decision: only the host (bioserver03, RTX 3060, env `capsprom-py313`), the remote-usage policy (v3 and the storage rule of R-245), the data rule (copied on the host, nothing leaves it), and the runner line changed. Arms, data, seeds, models, epoch rule, and readout are unchanged; all arms run on the one host, so the paired comparisons are unaffected.
- **Release v2.** `configs/capsprom_weight_decay_pilot_v1_release_v2.yaml`, authorized by the same decision, targets 0.2.0 and opens `training_enabled` alone. Release v1 (R-492, R-493) targets 0.1.0, no longer matches, and is superseded unlaunched; it is not edited. The test now checks release v2.
- **Host checks (2026-12-03).** The RTX 3060 was idle (1 MiB, 0 %, no compute process); `/home/lauro/.conda/envs/capsprom-py313` exists; the six training and fold files of the trio in `/mnt/nupeb/dprom/capsprom_global_recon_v1/data/interim/prokaryotic_recon_training_v1/` match the materialization record.
- **Next.** The code archive and the copy of the six files into `/mnt/nupeb/dprom/capsprom_weight_decay_pilot_v1`, the dry check, the registry entry, and the launch.

## R-495 · 2026-12-03 · Weight decay pilot (AdamW) launched on bioserver03

- **Setup.** Run folder `/mnt/nupeb/dprom/capsprom_weight_decay_pilot_v1` (storage rule of R-245). Code commit `2aef6f1` sent as an LF git archive and verified file by file (1,141 files; `SNAPSHOT_COMMIT`). The six training and fold files of the trio were copied on the host from the E15 recon run folder; their hashes match the materialization record. Nothing left the host, and no test file was copied.
- **Dry check.** `load_pilot` passed (contract 0.2.0 `6337f85a…`, pins, arms, epoch rule); `run` refused without a release; release v2 (`1127f86a…`) opens `training_enabled` alone; CUDA saw the RTX 3060, which was idle.
- **Launch.** `run_wd.sh` (`c890ba1f…`) sent and checked before it was started with `setsid nohup`, at 2026-12-03T10:30:18Z; Python PID 151797. The first fit (seed 42, `adam`) was training two minutes later (GPU at 41 %). Registry entry `capsprom-weight-decay-pilot-v1` in `manifests/remote_jobs.json`, status running.
- **Completion.** Exit code 0 in `logs/exit_code`, 12 plans with 72 fits completed or failed, plans and MLflow store returned with hashes checked, then `scripts/run_weight_decay_pilot.py readout`.

## R-496 · 2026-12-03 · Stem normalization pilot (N0, F1): R-441 scale diagnostic on the best checkpoints

- **Request (project owner, 2026-12-03).** Run the R-441 scale diagnostic on the pilot's best
  checkpoints, as the contract's secondary measures list (R-463, R-485).
- **Run (read only, bioserver03, CPU, `CUDA_VISIBLE_DEVICES` empty, 09:45 to 10:40Z).**
  - Script: `scripts/diagnose_stem_norm_pilot_scale.py` (`30ef5333…`). It reuses `measure` of
    `scripts/diagnose_g3_stem_relu.py` (`0e72beb1…`), which now applies the stem
    normalization when an arm has it and multiplies the class sum by the vote scale. Both are
    no-ops for models without them, so the R-441 measures are unchanged.
  - Folder `/mnt/nupeb/dprom/capsprom_stem_norm_pilot_v1/scale_diag/`, run from the pilot
    snapshot (`62cda4e` plus fix `588a36f`) against `out/` (`plan_state.json` `4c2c1395…`).
  - Inputs: the 1,600 `best.pt` of the plan and all rows of each contract-v2 training file.
    No test file was read, and nothing was trained.
  - Outputs: `result.json` (`eeaff904…`) and `run.log` (`d6fddbab…`), returned to
    `outputs/remote_snapshots/capsprom_stem_norm_pilot_v1/` as `scale_diag_result.json` and
    `scale_diag_run.log`; hashes match.
  - Measures as in R-441. For N0 arms it adds the RMS of the stem normalization's running
    variance, which is the raw stem scale N0 divides out. A class capsule counts as saturated
    when its median pre-squash norm `||s_j||` is 12 or more (squash output at least 0.993).
- **Observed** (medians over the fits of each group):

  | Group | n | Stem norm | Primary pre-squash | Class `‖s_j‖` | Coupling deviation |
  | --- | --- | --- | --- | --- | --- |
  | R0, not collapsed | 193 | 1.54 | 0.66 | 1.7 | 0.003 |
  | R0, collapsed | 7 | 3.31 | 4.75 | 19.8 | 0.009 |
  | R0-lr2, not collapsed | 154 | 0.47 | 0.30 | 1.8 | 0.002 |
  | R0-lr2, collapsed | 46 | 2.81 | 6.11 | 30 | 0.015 |
  | N0, all | 200 | 12 | 21 | 1.8 | 0.004 |
  | N0-lr2, all | 200 | 12 | 43 | 29 | 0.013 |
  | F1, all | 200 | 2.53 | 4.03 | 1.6 | 0.044 |
  | F1-lr2, all | 200 | 2.21 | 5.64 | 1.7 | 0.051 |
  | N0F1, all | 200 | 11.9 | 15.4 | 1.7 | 0.047 |
  | N0F1-lr2, all | 200 | 11.9 | 29.4 | 1.7 | 0.051 |

  - **R0 reproduces R-441.** Collapsed folds have a larger and less sparse stem (zero share
    0.58 against 0.79), primary norms about 7 times larger, no inactive primary capsules, and
    saturated class capsules. Saturated fits: R0 5 of 200, all collapsed; R0-lr2 45, of which
    36 collapsed.
  - **N0 raises the stem scale instead of bounding it.** The raw stem RMS of the locks is
    about 0.26 (running variance), and N0 rescales every filter to unit variance. The stem
    norm grows from about 1.5 to 12, the zero share is fixed at 0.50, and the primary norms
    grow to 20 to 45. Class capsules saturate in 16 of 200 N0 fits and 175 of 200 N0-lr2
    fits. Saturation is not sufficient for a collapse: 36 saturated N0-lr2 fits did not
    collapse.
  - **F1 keeps the class capsules out of saturation in every fit.** No F1 or N0F1 fit, at
    either rate, has a class capsule at 12 or more; the maximum is 3.15. This holds although
    the primary norms are larger than in R0 (4 to 6 in F1, 15 to 30 in N0F1). On the 46 cells
    where R0-lr2 collapsed, the median class norm is 30 in R0-lr2 and 1.5 in F1-lr2, with a
    similar stem (2.8 against 2.3).
  - **Routing moves away from uniform with F1.** The coupling deviation from 1/2 is about 15
    times that of R0 (0.044 to 0.051 against 0.003; up to 0.108). It stays small in absolute
    terms. In R0 and N0 it stays near uniform, as in R-397 and R-441.
  - F1 also removes the inactive primary capsules (median share below 1e-5, against 0.05 in
    R0) and lowers the stem zero share (0.65 against 0.79).
  - The non-collapsed R0-lr2 fits take the opposite path: a very sparse stem (zero share
    0.96, some dead filters) and 66% inactive primary capsules.
- **Reading (hypothesis, not tested).**
  - The proximate mechanism of the collapse is saturation of the class capsules by the
    unscaled vote sum, as R-441 proposed. F1 bounds that sum, and the stem scale stops
    mattering for the head.
  - N0 failed because its fixed scale (unit variance per filter) is about 4 times the raw
    scale the locks learn. It moves every fit toward the regime of the collapsed R0 folds.
  - With F1 the routing is no longer exactly uniform. This bears on the routing ablation
    (E8) and on R-397, which found routing inactive. Whether it changes the routing
    conclusions needs E8 with F1; this diagnostic does not test it.
- **Not measured.** The epoch-1 measures (spec section 4) were not saved, as the contract
  notes. These are validation-free training-row measures of the best checkpoints. No score
  is reported as performance.

## R-497 · 2026-12-03 · Weight decay pilot (AdamW): complete and read out; Adam stays

- **End.** The run on bioserver03 ended at 11:04:26Z with exit code 0, about 34 min after launch: 72 of 72 fits completed, none failed, no collapse in any arm. The 12 plans and the MLflow store (`6815b08c…`) were returned to `outputs/remote_snapshots/capsprom_weight_decay_pilot_v1/`, and all 13 hashes match the host (`returned.sha256`). Registry entry marked completed.
- **Readout.** `scripts/run_weight_decay_pilot.py readout` on the returned plans (`readout.json`, `6ca94c63…`), with the decision rule fixed in contract 0.2.0. It reads validation scores of inner fold 0 only; no test file was read.
- **Numbers.** Noise floor (median over the six base and dataset cells of the control's standard deviation over seeds): 0.0095. Median over the cells of the seed-mean difference against Adam: 1e-4, −0.0012; 1e-3, −0.000001; 1e-2, −0.0011. Every value is eligible, and none exceeds the floor; the largest cell difference in absolute value is 0.010 (1e-4, s20, C. pneumoniae).
- **Decision: Adam with no decay stays.** No decay value is proposed for the protocol.
- **Caveat for the owner.** The decay was applied (the job payloads carry `weight_decay`, and the best epochs differ between arms), but in AdamW the per-step shrink is the learning rate times the decay: at 1e-2 and s20's rate it is about 5e-6 per step, so over a fit it shrinks the weights by roughly 0.3 % on C. pneumoniae (about 16 steps per epoch) and about 6 % on P. putida (about 270), rough. Many cell differences are exactly 0 because the fold-0 MCC takes few values on the small datasets. The pilot therefore shows no effect of weak decay; it does not test decay values of 0.05 to 0.1, which would need a successor contract if the owner wants them.
- **Host copies.** The run folder on bioserver03 keeps the checkpoints and the trio's rows; the rows may serve the one-cycle pilot.

## R-498 · 2026-12-03 · Epoch-by-epoch reading of the inner validation curves behind the epoch-rule comparison

- **Request (project owner, 2026-12-03).** Read the curves behind the epoch-rule comparison
  (R-491) epoch by epoch, to understand how the models learn. The analysis is exploratory and
  changes no decision. It uses only inner validation curves; no test file was read.
- **Data.** 3,700 inner folds (74 unit × dataset cells × 10 seeds × 5 folds):
  - Tuned CapsProm (G3): 1,800 folds.
  - CNNProm (G1), usual sets: 1,800 folds.
  - CNNProm (G1), Table 2 E. coli and Bacillus: 50 folds each.

  Each fold uses its stored curve, or its 50-epoch rerun when one exists. There are 1,260
  reruns: 950 from the epoch-floor sensitivity (R-319) and 310 from R-491. Every rerun equals
  its stored curve. The inputs are the snapshots in `outputs/remote_snapshots/` that match
  the pins and the hashes of R-491, joined to the final records of
  `manifests/provenance/epoch_rule_comparison_v1/`. Every fold has at least 16 epochs (best
  epoch plus patience 15).
- **Rise.**
  - The median fold reaches 90 % of its rise from epoch 1 to its peak by epoch 4, and 95 % by
    epoch 5. The slow decile reaches 95 % by epoch 14.
  - CNNProm starts near its ceiling. On the usual sets, the median epoch-1 MCC is 0.74
    against a median peak of 0.81, and 1,013 of 1,800 fold-best epochs are 5 or earlier.
  - Tuned CapsProm starts from MCC 0, which means one-class output, in 873 of 1,800 folds. It
    climbs between epochs 2 and 3. Nine folds never leave 0.
- **Around the fold's own best epoch.** All values are median MCC differences from the best
  epoch.
  - One epoch before the best: −0.014.
  - One epoch after the best: −0.012.
  - 15 epochs after the best: −0.014 for CNNProm (usual sets) and −0.025 for Tuned CapsProm.
  - From one epoch to the next after the best, the MCC moves 0.005 in median and 0.011 at
    the 75th percentile.

  The curves therefore form a plateau, and the best epoch is a sharp maximum on it, mostly
  selection noise. Tuned CapsProm shows mild overfitting after the peak; CNNProm does not.
- **Selected epochs.**
  - Within one seed, the five fold-best epochs span 17 epochs in median: 7 for Tuned CapsProm
    and 13 for CNNProm on the usual sets.
  - Rule A (the lower median of the other four folds) picks epoch 5 in median; the max picks
    epoch 13.
  - Both rules lose about 0.013 against the fold's own peak (median regret: rule A 0.0131,
    max 0.0129).
  - In 30 % of the folds, the two rules differ by less than 0.005.
- **Where the max gains.** Across the 74 cells, the cell gain of the max correlates with:
  - the median epoch gap between the rules: Spearman 0.56;
  - the median fold-best epoch: 0.35;
  - the median peak MCC: not at all (0.09).

  The cells most in favour of the max learn slowly: Tuned CapsProm on Chlamydophila
  pneumoniae (+0.020) and on B. subtilis (+0.020), whose fold-best epochs are near 15. The
  cell least in favour is Tuned CapsProm on P. putida KT2440 (−0.034, median peak MCC 0.39).
- **Reading.**
  - The 50-epoch ceiling with patience 15 leaves wide margin.
  - Epoch selection is limited by the noise of the validation curve, not by the choice
    between the two rules. A smoothed curve or a larger validation fold would act on that
    noise; neither was tested.
  - The one-class start of Tuned CapsProm agrees with the stem normalization pilot (N0, F1;
    R-485).
- **Artifacts.** The scripts and the three-panel figure were kept outside the repository, in
  the session scratchpad: the rise, the curve around the best epoch, and the distributions of
  the selected epochs. Every number above can be recomputed from the inputs listed under
  Data.

## R-500 · 2026-12-03 · Moving-average epoch selection tested leave one fold out; rule A stays

- **Request (project owner, 2026-12-03, "Teste a média móvel da curva na seleção da
  época").** Test whether smoothing the inner validation curve improves the epoch choice,
  following R-498. The test is exploratory: it used only inner validation curves, did no
  training, and read no test file.
- **Data.** The 3,700 inner folds of R-498 and R-491: the snapshots in
  `outputs/remote_snapshots/`, joined to the final records of
  `manifests/provenance/epoch_rule_comparison_v1/`.
- **Method.**
  - The design is the leave-one-fold-out design of R-491. For each fold, an epoch is chosen
    from the other four folds of the same seed, and the held-out fold's raw validation MCC is
    read at that epoch. The result is the paired difference from rule A (the lower median of
    the four fold-best epochs).
  - Selection sees each fold only up to its best epoch plus patience 15, which is what early
    stopping leaves. A first pass that let selection read the 50-epoch reruns leaked later
    epochs into the choice; it was discarded.
  - The raw variant uses the stored fold-best epochs, which keep the validation-loss
    tie-break of the trainer. It reproduces rule A in every fold.
  - The smoothed variants break ties at the first maximum. They are:
    - rule A on fold-best epochs taken from a trailing moving average (`trail`, windows 3,
      5, 7);
    - rule A on fold-best epochs taken from a centred moving average (`center`, windows 3, 5,
      7);
    - the argmax of the mean curve of the four folds over their common epochs, raw or with a
      centred average (`mean`, windows 1, 3, 5).
  - Each variant is summarized three ways: by the protocol criterion (the median over the 74
    unit × dataset cells of each cell's median difference), by the mean of the cell means
    with a 95 % bootstrap interval over cells, and by fold win/tie/loss counts.
  - 3,653 folds are scored by every variant. The other 47 are left out because a smoothed
    variant picks an epoch past the end of the held-out curve.
- **Results.**
  - Every variant gives exactly 0.0 by the protocol criterion, against δ = 0.01 (R-471).
  - Mean gains over rule A, with 95 % intervals and cells up/zero/down:

    | Variant | Mean gain | 95 % interval | Cells up/zero/down |
    | --- | --- | --- | --- |
    | Trailing, window 5 | +0.007 | [+0.003, +0.012] | 30/20/24 |
    | Centred, window 5 | +0.006 | [+0.002, +0.010] | 31/29/14 |
    | Mean curve | +0.008 | [+0.005, +0.013] | 17/57/0 |
    | Mean curve, centred window 3 | +0.009 | [+0.005, +0.015] | 31/37/6 |

  - The mean curve with a centred window of 3 does best on the mean.
  - Fold by fold, the smoothed variants are close to a coin flip: trailing window 5 wins
    1,563 folds and loses 1,546.
- **Where the gain comes from.**
  - In 56 folds (1.5 %; 53 of them Tuned CapsProm, G3), rule A lands on an epoch at which
    the held-out fold is still near MCC 0 (below 0.2), because it starts late.
  - Smoothing moves the choice past that start and recovers about 0.3 MCC there. Those folds
    carry 59 % to 78 % of the mean gain.
  - Without them, the best variant gains +0.004 on average and 0 in median. The cells that
    gain most are Tuned CapsProm on Corynebacterium glutamicum, Chlamydophila pneumoniae and
    E. coli σ70. The cells that lose are CNNProm (G1) on iPro-MP sets.
- **Reading.**
  - Smoothing does not broadly reduce the noise of the epoch choice. What it mostly fixes is
    the late-start failure of Tuned CapsProm.
  - Two more direct remedies, both untested, would be to refuse an epoch at which any fold is
    still near MCC 0, or to remove the one-class start itself (the stem normalization line,
    F1, R-485).
  - Rule A stays. A change would need a new contract, and this exploratory test cannot
    select one.
- **Caveats.**
  - The 47 folds left out are likely losses for the smoothed variants, so their mean gain may
    be slightly inflated.
  - The first-maximum tie-break differs from the trainer's tie-break on the validation loss.
- **Artifacts.** The scripts `smooth.py` and `smooth_sum.py` are in the session scratchpad,
  outside the repository. Every number above can be recomputed from the inputs listed under
  Data.

## R-499 · 2026-12-03 · One-cycle pilot code implemented

- **Request (project owner, 2026-12-03, "Implemente o código do piloto one-cycle").** The code of section 5 of `specs/training_protocol_pilots_proposal.md` for the one-cycle pilot, approved in R-489 (`configs/capsprom_onecycle_pilot_v1.yaml`).
- **Engine.** `learning_rate_schedule` admits `onecycle` in `src/capsprom/neural_training.py`: `torch.optim.lr_scheduler.OneCycleLR` with `max_lr` the configured rate, `total_steps` = epochs x batches per epoch, `pct_start` 0.3, cosine annealing, `div_factor` 25, `final_div_factor` 1e4, `cycle_momentum` false, stepped after every batch in both the validation and the fixed-epoch loops; the epoch-level step is skipped for it. Its state is saved in the checkpoints, so a stopped fit resumes exactly. It requires runner contract version 7 and no decay of the rate. Every other schedule, and every existing payload and state hash, is unchanged; no field is added.
- **Runner.** `src/capsprom/onecycle_pilot.py` and `scripts/run_onecycle_pilot.py` (`run`, `readout`). The loop and readout of the weight decay pilot were generalized (`run_arms`, and `readout` with the arms and control as arguments) rather than copied; the AdamW readout of R-497 is reproduced exactly from the returned plans. The arms set the schedule and the patience (50 for `fixed-50` and `onecycle-50`, 15 for `fixed-es`) with F1 and Adam with no decay. The readout decides on `onecycle-50` against `fixed-50` and reports `fixed-50` against `fixed-es` as descriptive only.
- **Tests.** `tests/test_capsprom_onecycle_pilot_v1.py`: the rate starts at max_lr / 25, rises, and anneals, stepped per batch; an interrupted and resumed fixed-epoch fit equals a continuous one; the fixed payload is unchanged; the contract loads; the arms; the refusal without a release; and the decision rule on synthetic plans. `make check`: 1,135 passed, 1 skipped.
- **Not done.** The contract still names homegpu01 and a transfer, as the weight decay contract did before R-494; a release (or a host change) is the next step.

## R-501 · 2026-12-03 · One-cycle pilot moved to bioserver03 (contract 0.2.0); release drafted

- **Decision (project owner, 2026-12-03, "Commit e release", answering the proposal to commit the code and prepare the move to bioserver03 with a release).** The code of R-499 was committed as `264cba2`. As for the weight decay pilot (R-494), no state file or run existed, so `configs/capsprom_onecycle_pilot_v1.yaml` was changed in place to version 0.2.0 (`18ea5a16…`) and re-approved by this decision: host bioserver03 (RTX 3060, env `capsprom-py313`), remote-usage policy v3 with the storage rule of R-245, data copied on the host, and the runner line. Arms, data, seeds, models, schedule, and readout are unchanged.
- **Release.** `configs/capsprom_onecycle_pilot_v1_release_v1.yaml` is drafted (status `draft`, `training_enabled` false): it pins contract 0.2.0, the training contract, the materialization record, and code commit `264cba2`; 54 fits in a new run folder `/mnt/nupeb/dprom/capsprom_onecycle_pilot_v1`, under 1 GPU hour, rough (the weight decay pilot's 72 fits took 34 min there). `tests/test_capsprom_onecycle_pilot_v1.py` checks its pins and that it opens `training_enabled` alone once authorized.
- **Not done.** The owner's authorization of the release, the setup on the host, the dry check, and the launch.

## R-502 · 2026-12-03 · One-cycle pilot release authorized

- **Authorization (project owner, 2026-12-03, "Autorizar e lançar").** The release `configs/capsprom_onecycle_pilot_v1_release_v1.yaml`, drafted in R-501, is authorized (`e6f46baf…`): `training_enabled` is true, `test_evaluation_enabled` stays false. The launch on bioserver03 follows.

## R-503 · 2026-12-03 · One-cycle pilot launched on bioserver03

- **Setup.** Run folder `/mnt/nupeb/dprom/capsprom_onecycle_pilot_v1` (storage rule of R-245). Code commit `6eb75f8` sent as an LF git archive and verified file by file (1,146 files; `SNAPSHOT_COMMIT`). The six training and fold files of the trio were copied on the host from the E15 recon run folder and match the materialization record. Nothing left the host; no test file was copied.
- **Dry check.** `load_pilot` passed (contract 0.2.0 `18ea5a16…`, pins including the epoch-rule comparison, arms, epoch rule); `run` refused without a release; the authorized release (`e6f46baf…`) opens `training_enabled` alone; CUDA saw the RTX 3060, idle before the launch.
- **Launch.** `run_oc.sh` (`1a03774a…`) checked before it was started with `setsid nohup` at 2026-12-03T11:36:24Z; Python PID 153278. Two minutes later the first arm (seed 42, `fixed-50`) was training (GPU at 74 %). Registry entry `capsprom-onecycle-pilot-v1`, status running. The local ssh that started it was held open by the detached process and was stopped from this side, as in R-495; the remote process was unaffected.
- **Completion.** Exit code 0 in `logs/exit_code`, 9 plans with 54 fits completed or failed, plans and MLflow store returned with hashes checked, then `scripts/run_onecycle_pilot.py readout`.

## R-504 · 2026-12-03 · One-cycle pilot: complete and read out; the fixed rate stays

- **End.** The run on bioserver03 ended at 12:15:02Z with exit code 0, about 39 min after launch: 54 of 54 fits completed, none failed, no collapse in any arm. The 9 plans and the MLflow store (`c7235e7d…`) were returned to `outputs/remote_snapshots/capsprom_onecycle_pilot_v1/`, and all 10 hashes match the host (`returned.sha256`). Registry entry marked completed.
- **Readout.** `scripts/run_onecycle_pilot.py readout` on the returned plans (`readout.json`, `fe21ffb2…`), with the decision rule of contract 0.2.0; validation scores of inner fold 0 only, no test file read.
- **Schedule effect (decides).** `onecycle-50` minus `fixed-50`, seed means per cell: s20 C. pneumoniae −0.026, S. typhimurium +0.003, P. putida −0.0001; s47 C. pneumoniae −0.005, S. typhimurium −0.020, P. putida −0.008. Median −0.0066 against a noise floor of 0.0095. One-cycle is eligible (no collapse) but does not beat the floor, and its sign is negative in five of six cells.
- **Decision: the fixed rate stays.** One-cycle is not proposed for the protocol.
- **Epoch-rule effect (descriptive).** `fixed-50` minus `fixed-es` is exactly 0 in every cell and seed. Checked on the host: all 18 `fixed-50` fits ran 50 epochs and 16 of 18 `fixed-es` fits stopped early (20 to 49 epochs), yet no fit found a better validation MCC after the patience-15 window (latest best epoch 39 in both). On this trio and fold, patience 15 loses nothing against running all 50 epochs. This chooses no epoch rule; that stays with the epoch-rule comparison (R-472, R-475, R-491).
- **Reproducibility.** `fixed-es` is the same configuration and seeds as the `adam` control of the weight decay pilot (R-497) and gives the same scores (same noise floor, 0.009459), on the same host.
- **Consequence.** With R-497, both training protocol pilots keep the current protocol (Adam, no decay, fixed rate, patience 15). The revised residual block pilot, which waited for both (R-486), runs on that protocol.

## R-505 · 2026-12-03 · Refusal of near-zero epochs tested leave one fold out; rule A stays

- **Request (project owner, 2026-12-03, "Teste a recusa de épocas com MCC perto de zero").**
  Test the first remedy left open by R-500: refuse an epoch at which a fold is still near
  MCC 0. The test is exploratory: it used only inner validation curves, did no training,
  and read no test file.
- **Data.** The inputs of R-500, with the same 3,653 folds scored by every variant.
- **Method.**
  - The design is the leave-one-fold-out design of R-491 and R-500, and selection sees each
    fold only up to its best epoch plus patience 15.
  - Start from the rule A epoch, computed from the other four folds. If any of those four
    has validation MCC below τ there, move to the first later epoch at which all four reach
    τ. If no such epoch exists within the visible curves, keep the rule A epoch.
  - τ ∈ {0.05, 0.1, 0.2, 0.3}. The summaries are those of R-500, with the same bootstrap
    seed.
- **Results.**
  - Every τ gives exactly 0.0 by the protocol criterion, against δ = 0.01 (R-471).
  - Mean gains over rule A, with 95 % intervals over cells:

    | Variant | Mean gain | 95 % interval | Folds moved | Moved folds won/lost |
    | --- | --- | --- | --- | --- |
    | Refusal, τ 0.05 or 0.1 | +0.0015 | [+0.0003, +0.0032] | 99 | 52/36 |
    | Refusal, τ 0.2 | +0.0017 | [+0.0004, +0.0034] | 105 | 54/38 |
    | Refusal, τ 0.3 | +0.0018 | [+0.0005, +0.0034] | 107 | 57/38 |
    | Mean curve, centred window 3 (R-500) | +0.009 | [+0.005, +0.015] | — | — |

  - At τ 0.1, 97 of the 99 moved folds are Tuned CapsProm (G3) and 2 are CNNProm (G1) on
    the usual sets. The move is 3 epochs in median and 11 at most. Moved folds gain 0.056 on
    average; the other folds change by +0.0002.
- **Why refusal misses the late starts.**
  - Of the 56 folds in which rule A lands where the held-out fold is still below MCC 0.2
    (R-500), refusal moves only 16.
  - In 34 of the 56, all four other folds had already passed 0.2 at the rule A epoch: the
    late start belongs to the held-out fold alone, so no rule that reads the other folds
    can see it. 10 of the 56 never pass 0.2.
  - Where the held-out fold does start, it passes 0.2 at epoch 9 in median, against a
    rule A epoch of 7.
  - In Tuned CapsProm, 317 of 1,800 folds pass 0.2 only after epoch 3 and 132 only after
    epoch 5. The 132 concentrate in Chlamydophila pneumoniae (21 of 50), Corynebacterium
    glutamicum (20), E. coli σ70 (16) and Bacillus subtilis (14).
- **Reading.**
  - The late start is a property of each training run, not of the seed's other folds. The
    final refit has no validation curve, so no selection rule can detect a late start
    there.
  - The mean curve of R-500 gains mainly because it picks later epochs in general, which
    insures against the delay. The direct remedy is at training: removing the one-class
    start of Tuned CapsProm, the line of the stem normalization pilot (F1, R-485).
  - Rule A stays. A change would need a new contract, and this exploratory test cannot
    select one.
- **Caveats.** The same 47 folds as in R-500 are left out. The counts differ slightly over
  all 3,700 folds (58 below 0.2, 35 with the other folds started, 12 never starting).
- **Artifacts.** The scripts `refuse.py` and `late.py` are in the session scratchpad,
  outside the repository. Every number above can be recomputed from the inputs of R-500.

## R-506 · 2026-12-03 · Late start of Tuned CapsProm: mostly the dataset, a little the initial weights

- **Request (project owner, 2026-12-03).** The owner asked whether runs stuck at MCC 0
  could be restarted with new weights. Such a restart helps only if the late start comes
  from the initial weights, so this check measures where it comes from. The check is
  exploratory: it used only the inner validation curves of R-500, did no training, and read
  no test file.
- **Design.**
  - The five inner folds of one seed share the training seed, so they start from the same
    weights; they differ only in data and batch order. The reruns of R-491 reproduced every
    stored curve with this seeding.
  - A fold of Tuned CapsProm (G3) starts late if its validation MCC first reaches 0.2 after
    epoch 3 or after epoch 5. The 1,800 G3 folds are 36 datasets × 10 seeds × 5 folds.
  - Seed clustering: the sum over datasets of the variance of late folds per seed. Fold
    clustering: the same, per fold index. Both are compared with 4,000 permutations of the
    late flags within each dataset (generator seed 0), which keep each dataset's rate.
- **Results.**

  | Statistic | Start after epoch 3 (317 folds) | Start after epoch 5 (132 folds) |
  | --- | --- | --- |
  | Seed clustering | 18.0 against 14.2 by chance, p = 0.010 | 11.2 against 9.0, p = 0.029 |
  | Fold clustering | 29.0 against 25.1, p = 0.18 | 10.6 against 16.1, p = 0.98 |

  - The dataset dominates. After epoch 3, Corynebacterium glutamicum starts late in 41 of
    50 folds and Bacillus subtilis (CNNProm set) in 36; most datasets almost never do. After epoch 5,
    Chlamydophila pneumoniae leads with 21 of 50 (R-505).
  - The initial weights add a small, real effect: late folds cluster by seed beyond each
    dataset's rate. The same start is still late in some folds and on time in others, so
    data and batch order also decide.
  - No fold index is late consistently across seeds.
- **Reading.**
  - A restart with a new seed would be close to a fresh draw at the dataset's rate. Where
    late starts are rare, it would remove them. In Chlamydophila (42 % after epoch 5), one
    restart would leave about 18 %. In Corynebacterium (82 % after epoch 3), it would barely
    help.
  - A restart also needs a trigger epoch and a record of every restart and its seed, under
    a new contract.
  - The evidence points to something in these datasets that holds Tuned CapsProm at the
    one-class start. This favours removing that start at training (stem normalization, F1,
    R-485) over restarts. No change is proposed here.
- **Caveats.** The restart estimate assumes independent draws at the dataset's rate; it was
  not tested. The 0.2 threshold and the epoch cuts are descriptive choices.
- **Artifacts.** The script `cluster.py` is in the session scratchpad, outside the
  repository. Every number above can be recomputed from the inputs of R-500.

## R-507 · 2026-12-03 · Restart with another batch order estimated: no better than a new seed

- **Request (project owner, 2026-12-03, "E se reiniciarmos alterando as ordens dos
  lotes?").** Following R-506, estimate whether restarting a late run with the same
  initial weights and another batch order would avoid the late start. The estimate is
  exploratory: it used only the inner validation curves of R-500, did no training, and read
  no test file.
- **Proxy.**
  - The other folds of the same seed start from the same weights and differ in batch order
    and in a fifth of the training data. They stand for "same weights, other batch order".
  - Folds of other seeds of the same dataset stand for "new seed".
  - For every late fold of Tuned CapsProm (G3), the share of each group that is late too is
    taken, pooled over the datasets with at least 8 late folds. Late is defined as in R-506.
- **Results.**

  | Late again | Same weights, other batches | Other seed |
  | --- | --- | --- |
  | Start after epoch 3 (12 datasets) | 0.58 | 0.55 |
  | Start after epoch 5 (6 datasets) | 0.35 | 0.31 |

  - After epoch 5, per dataset (same weights / other seed): Chlamydophila pneumoniae
    0.36 / 0.41, Corynebacterium glutamicum 0.47 / 0.38, E. coli σ70 0.34 / 0.30, Bacillus
    subtilis (CNNProm set) 0.36 / 0.26.
- **Reading.**
  - Keeping the weights is slightly worse than a new seed, as the small initialization
    effect of R-506 implies. Neither restart escapes the dataset's own rate.
  - The proxy is optimistic for a pure reshuffle: here the data also change. With identical
    data, a reshuffled run should resemble the first one more.
  - Separating batch order from data would need training, such as a small G3 pilot with
    fixed weights and several batch orders on two or three late-start datasets, under its
    own contract. It is not proposed ahead of the stem normalization pilot (F1, R-485),
    which targets the cause.
- **Artifacts.** The script `reshuffle.py` is in the session scratchpad, outside the
  repository. Every number above can be recomputed from the inputs of R-500.

## R-508 · 2026-12-03 · Late start of Tuned CapsProm tracks training size

- **Request (project owner, 2026-12-03).** Check whether the late start of Tuned CapsProm
  (G3, R-506) follows training set size: late start is counted in epochs, and a small set
  makes few optimizer steps per epoch. The check is exploratory: it used the inner curves of
  R-500, the training-file sizes, and the locked configurations; it did no training and read
  no test file.
- **Data.** For each of the 36 G3 datasets: positives plus negatives from the name of its
  training file in `data/interim/prokaryotic_orig_common_training_v2/`; batch size and
  learning rate from `manifests/provenance/capsprom_g3_local_study_v1_locks/locks.json`;
  steps per epoch = ceil(0.8 × training size / batch size). Late is defined as in R-506.
- **Results.** Spearman correlations of the per-dataset late rate:

  | Against | Start after epoch 3 | Start after epoch 5 |
  | --- | --- | --- |
  | Training size | −0.72 (p < 0.0001) | −0.67 |
  | Steps per epoch | −0.73 | −0.66 |
  | Batch size | −0.04 (p = 0.80) | −0.08 |
  | Learning rate | +0.40 (p = 0.017) | +0.42 |

  - The late datasets are the smallest: Chlamydophila pneumoniae (646 rows, 17 steps per
    epoch), Corynebacterium glutamicum (906, 23), Bacillus subtilis of CNNProm (1,098, 28).
    Above about 5,000 rows only Pseudomonas putida KT2440 starts late (24 % after epoch 3).
  - In steps, late datasets start after about 85 to 156 updates (median start epoch × steps
    per epoch); large datasets start at epoch 1, which holds 50 to 450 steps.
- **Reading.**
  - The late start appears largely to be a matter of counting time in epochs: Tuned
    CapsProm seems to need on the order of 100 updates to leave the one-class start,
    whatever the dataset. This explains why new seeds or batch orders keep each dataset's
    rate (R-506, R-507).
  - Cheap remedies to test: a smaller batch on small sets, or a minimum number of steps,
    not epochs, before early stopping and epoch selection. Stem normalization (F1, R-485)
    could shorten the start itself. No change is proposed here.
- **Caveats.**
  - Epochs give no resolution on large sets: start at epoch 1 means at most one epoch, so
    the step comparison is indicative only.
  - Size is confounded with noise and source; small sets are mostly CDBProm. The learning
    rate correlation may come from tuning.
  - Exceptions: Klebsiella pneumoniae (2,124 rows) never starts late; Helicobacter pylori
    (1,130 rows) rarely, starting at about 45 steps; P. putida is late despite its size.
- **Artifacts.** The script `size.py` is in the session scratchpad, outside the repository.
  Every number above can be recomputed from the inputs listed under Data.

## R-509 · 2026-12-03 · Late start under F1: saturation without it, symmetric capsules with it

- **Request (project owner, 2026-12-03).** Diagnose what Tuned CapsProm (G3) does while its
  validation MCC stays at 0 (R-506 to R-508). An instrumented retraining under its own
  contract was proposed; before drafting it, the stored histories of the stem normalization
  pilot (R-485) were found to answer most of the question. The check is exploratory: it
  read only those histories, did no training, and read no test file.
- **Data.** The 1,600 fold `state.json` files of `capsprom-stem-norm-pilot-v1` on bioserver03
  (`/mnt/nupeb/dprom/capsprom_stem_norm_pilot_v1/out/units/`): 8 arms × 4 datasets
  (P. putida KT2440, B. amyloliquefaciens, B. subtilis 168 of iPro-MP, C. pneumoniae;
  orig-common-v1, locked configurations) × seeds 42 to 51 × 5 inner folds. Each epoch records
  the validation mean length of each output capsule and the predicted positive fraction.
  Late is defined as in R-506.
- **Mechanism without F1 (arm R0, the lock).** Medians over folds:

  | R0 | Epoch 1 | Epoch 3 | Epoch 5 | Epoch 8 |
  | --- | --- | --- | --- | --- |
  | Late folds (50): capsule 0 / 1 length | 0.98 / 0.98 | 0.99 / 0.92 | 0.99 / 0.98 | 0.71 / 0.59 |
  | Late folds: predicted positive fraction | 0 | 0 | 0 | 0.36 |
  | On-time folds (99): capsule 0 / 1 length | 0.91 / 0.65 | 0.71 / 0.47 | 0.68 / 0.44 | 0.66 / 0.43 |

  Late folds start with both output capsules saturated near length 1 and one predicted
  class; they leave it only once the lengths fall. The 7 folds that never start stay
  saturated. With R-461 (coupling near uniform), this points to saturation of the output
  squash, not to a vanishing signal.
- **With F1 (vote sum over sqrt(N), adopted in R-485).** Folds of 50 that pass MCC 0.2 only
  after epoch 5:

  | Dataset | R0 | F1 | F1, twice the rate | N0F1 | N0F1, twice the rate |
  | --- | --- | --- | --- | --- | --- |
  | C. pneumoniae | 21 | 46 | 33 | 0 | 0 |
  | B. amyloliquefaciens | 22 | 36 | 1 | 0 | 0 |
  | B. subtilis 168 | 7 | 0 | 0 | 0 | 0 |
  | P. putida KT2440 | 7 | 0 | 0 | 0 | 0 |

  F1 removes the saturation (lengths near 0.7), but in its late folds both capsules have the
  same length (gap 0.0001 at epoch 3) and do not separate the classes for several epochs.
  At the lock rate F1 starts late more often than R0 on the two smallest datasets; at twice
  the rate much less. N0F1 has almost no late start, but failed the MCC check of R-485
  (−0.017 on C. pneumoniae).
- **Reading.**
  - R-498 to R-508 describe G3 without F1. Under the current protocol (F1) the late start
    differs: worse at the lock rate on the small datasets, absent on the two larger ones.
    This agrees with R-508: the small sets make too few updates per epoch.
  - R-485 found F1's best MCC no worse than R0's, since patience 15 lets the curve rise, but a
    late start raises the rule A epoch and makes the final refit riskier.
  - The instrumented retraining is no longer needed for the mechanism; only per-layer
    gradient norms are unmeasured. A learning-rate check under F1 on small datasets, and a
    second look at N0F1, are the candidates. Nothing is proposed here.
- **Caveats.** Lengths are validation means. The pilot's seeds (42 to 51) differ from the G3
  seeds. The 0.2 threshold is descriptive.
- **Artifacts.** The script `stem_late.py` is in the session scratchpad, outside the
  repository, with a copy in `/tmp` on bioserver03.

## R-510 · 2026-12-03 · F1 learning-rate pilot contract drafted and approved

- **Request and approval (project owner, 2026-12-03).** "Rascunhe o contrato da taxa com F1",
  then "Approve it" for the design and decision rule as drafted. It follows R-509: under F1 at
  the lock rate, the small datasets start late more often than without F1, and at twice the
  rate much less.
- **Contract.** `configs/capsprom_f1_rate_pilot_v1.yaml` 0.1.0, status
  design_approved_execution_blocked; training and test gates closed.
  - Arms: F1 at 1, 2 and 4 times each lock's learning rate; nothing else changes.
  - Datasets: C. pneumoniae, C. glutamicum, B. subtilis of CNNProm and B. amyloliquefaciens
    (late start), B. subtilis 168 and P. putida KT2440 (controls); none RegulonDB-derived.
  - New seeds 52 to 61, 5 inner folds: 900 fits, about 5 to 10 h on bioserver03.
  - Primary measure: late starts (validation MCC first reaching 0.2 after epoch 5, or never).
  - A factor passes if it reduces late starts on the four late datasets (exact one-sided
    McNemar, p < 0.05), adds no collapse, and keeps every dataset's median paired MCC drop
    within 0.01. The smallest passing factor is proposed; otherwise the lock rate stays. A
    change needs its own contract.
- **Pending.** The runner and its tests, then a bounded release for bioserver03.

## R-511 · 2026-12-03 · F1 learning-rate pilot code implemented

- **Request (project owner, 2026-12-03, "Yes, write it").** Runner and tests for the
  approved contract `configs/capsprom_f1_rate_pilot_v1.yaml` (R-510).
- **Code.**
  - `src/capsprom/f1_rate_pilot.py`, on the pilot Q machinery as the stem normalization
    pilot: `load_pilot` checks the pins (and the stem choice readout), the arms, the lock
    trials, and that F1 keeps each lock's parameter count. `adjust_for` sets vote_scaling
    inverse_sqrt and multiplies the lock's learning rate by 1, 2 or 4.
  - `readout` applies the contract's decision rule: late start (validation MCC first at 0.2
    after epoch 5, or never) per arm and dataset; for each raised rate, an exact one-sided
    McNemar on the late datasets' paired cells, the collapse count over all datasets, and the
    per-dataset median paired MCC difference; the smallest passing factor is proposed. The
    late datasets come from the contract's dataset roles. It reads only the plan and each
    job's `state.json`.
  - `scripts/run_f1_rate_pilot.py` with `prepare`, `run` (blocked without a release) and
    `readout`, as the stem normalization pilot's script.
  - `tests/test_capsprom_f1_rate_pilot_v1.py`: 9 tests (pins, gates, adjust, fit build,
    decision rule on synthetic plans).
- **Validation.** `make check`: 1,145 passed, 1 skipped.
- **Pending.** A bounded release for bioserver03.

## R-512 · 2026-12-03 · Early curves of pilot Q: Q4 has no late start, Q0 does

- **Request (project owner, 2026-12-03, "Compare o início das curvas do Q4 e do Q0").**
  Following the late-start analyses (R-505 to R-509), compare the start of the inner
  validation curves of the lock (Q0) and the reference-code Efficient-CapsNet arm (Q4) of
  pilot Q v2 (R-332, R-390). Q4 is the only arm that used the exponential squash. The
  comparison is exploratory: no training, no test file read.
- **Data.** The 270 per-fold `state.json` files (field `history`) under
  `/mnt/nupeb/dprom/modeling_pilot_q_v2/out/units/` on bioserver03, read only; the pilot's
  MLflow stores hold only per-fold summaries. Q0 and Q4: 3 datasets × seeds 42 to 44 ×
  5 inner folds, 15 folds per cell.
- **Results.** Start is the first epoch with validation MCC ≥ 0.2, as in R-506.

  | Dataset | Arm | MCC 0 at epoch 1 | Start, median / max | Start after 3 | After 5 | Median MCC, epochs 1–6 |
  | --- | --- | --- | --- | --- | --- | --- |
  | Chlamydophila pneumoniae | Q0 | 15/15 | 5 / never | 11 | 7 | 0, 0, 0, 0, 0, 0.56 |
  | | Q4 | 0/15 | 1 / 3 | 0 | 0 | 0.27, 0.42, 0.62, 0.69, 0.68, 0.69 |
  | E. coli σ70 | Q0 | 14/15 | 5 / 12 | 9 | 6 | 0, 0, 0, 0, 0.61, 0.73 |
  | | Q4 | 15/15 | 3 / 3 | 0 | 0 | 0, 0, 0.38, 0.59, 0.66, 0.66 |
  | Pseudomonas putida | Q0 | 10/15 | 2 / 8 | 3 | 3 | 0, 0.33, 0.38, 0.38, 0.36, 0.36 |
  | | Q4 | 0/15 | 2 / 2 | 0 | 0 | 0.19, 0.35, 0.36, 0.36, 0.37, 0.37 |

  - No Q4 fold starts after epoch 3; 23 of 45 Q0 folds do.
- **Reading.**
  - Q4 removes the late start in these three datasets, but it changes four things at once:
    the exponential squash, the primary capsules, `he_normal` routing weights, and capacity
    (7 % of the lock's parameters). The squash and the routing initialization are both
    candidates under the small-gradient hypothesis; this comparison cannot separate them.
  - The early gain did not become a final gain: Q4's final MCC stayed below Q0 (R-390).
  - A follow-up would be single-change arms at the G3 lock (exponential squash only;
    routing initialization only) on late-start datasets, including Corynebacterium
    glutamicum and Bacillus subtilis, under their own contract. None is proposed here.
- **Caveats.** Three datasets and 15 folds per cell; the arms were not capacity matched.
- **Artifacts.** The extraction (`qcurves.json`) is in the session scratchpad, outside the
  repository; it can be recomputed from the `state.json` files listed under Data.
- **Note (added 2026-12-03, after reading R-508 to R-510).** The reading above names the
  exponential squash and the routing initialization as candidates under a small-gradient
  hypothesis. R-509 found another mechanism: without F1, late folds start with both output
  capsules saturated near length 1; with F1, the two capsules have equal lengths. The
  exponential squash saturates even faster at large norms, so it is an unlikely cause of
  Q4's early start; the `he_normal` routing weights, the smaller primary capsule structure
  (fewer summed votes), or more updates per parameter are more plausible. Q4 was trained
  without F1, so this comparison says nothing about the current protocol. The F1 rate pilot
  (R-510) tests the simplest explanation, too few updates per epoch (R-508); single-change
  arms from Q4 would matter only if it fails. The entry was first committed as R-511, a
  number also taken by the F1 rate pilot code entry, and was renumbered to R-512.

## R-513 · 2026-12-03 · F1 learning-rate pilot release authorized

- **Authorization (project owner, 2026-12-03, "Authorize and launch").** Release
  `configs/capsprom_f1_rate_pilot_v1_release_v1.yaml` opens only the training gate of the F1
  learning-rate pilot (contract `affd4175…`, R-510; code `8dddbf7`, R-511): 900 fits of
  validation folds of train(D) on bioserver03, no test evaluation. The launch follows the
  release's dry check and is logged separately.

## R-514 · 2026-12-03 · F1 learning-rate pilot launched on bioserver03

- **Snapshot.** Commit `8f74858` (release authorized, R-513) exported as an LF git archive to
  `/mnt/nupeb/dprom/capsprom_f1_rate_pilot_v1` and verified file by file (1,151 files).
- **Data.** The training file and fold manifest of the 6 datasets copied on the host from the
  G3 study run folder; no test file. The contract's stem choice readout pin is not in git, so
  it was copied from the stem normalization pilot's run folder; its hash matched (`df0633e7…`).
- **Dry check.** `load_pilot` passed; `prepare` wrote `plan_state.json` (`5658d9c6…`) with 180
  units; `run` refused without a release. The GPU was idle.
- **Launch.** `run_f1.sh` (`a7f8cbfc…`) checked by hash and started with `setsid nohup` at
  2026-12-03T14:01:05Z; Python PID 161164. Four minutes later it was on the second unit (C.
  pneumoniae, F1-x1, seed 53). Registry entry `capsprom-f1-rate-pilot-v1`, status running.
  The local ssh that started it was held open by the detached process and was stopped from
  this side, as in R-495 and R-503; the remote process was unaffected.
- **Next.** On completion: exit code, 900 of 900 fold jobs, `readout` on the host, and return
  of the plan, the MLflow store and the readout with hashes checked.

## R-517 · 2026-12-03 · Training loss does not flag a late start under F1

- **Request (project owner, 2026-12-03).** Check whether the training loss, which the final
  refit records, separates the late starts, as a detector for a refit with no validation
  curve (R-505). Exploratory; it changes no decision.
- **Data.** The `history` of the 1,600 per-fold `state.json` of the stem normalization pilot
  (N0, F1) on bioserver03 (`/mnt/nupeb/dprom/capsprom_stem_norm_pilot_v1/out/units/`), read
  only: training loss and validation MCC per epoch. No test file was read; nothing was
  trained. A late start is as in R-510 (validation MCC first reaching 0.2 after epoch 5, or
  never): 541 of 1,600 fits. The F1 counts match R-509 (C. pneumoniae 79 of 100,
  B. amyloliquefaciens 37 of 100, both rates together).
- **Measure.** ROC AUC of the ratio of the training loss at epoch k to epoch 1 for a late
  start, per dataset and stem choice (both rates together).
  - Without F1 (R0, N0) it separates: AUC 0.82 to 1.00 at epoch 3, 0.90 to 0.99 at epoch 5.
  - With F1 it does not: B. amyloliquefaciens 0.15 at epoch 3 and 0.54 at epoch 5;
    C. pneumoniae 0.30 and 0.33.
  - Over the F1 fits, for a validation MCC below 0.2 at epoch k: epoch 3, AUC 0.22 (median
    ratio 0.59 in one-class fits against 0.80 in learning ones; the ranges overlap, one-class
    minimum 0.48, learning 95th percentile 0.83); epoch 5, AUC 0.49 (0.525 against 0.529).
- **Reading.** Without F1 a one-class fit has a flat loss. Under F1 the loss falls while
  both class capsules keep one common length (R-509), so a late start does not show in it. A
  refit detector cannot use the recorded loss; it needs new instrumentation, such as the gap
  between the two capsule lengths on the training rows or a per-epoch training MCC, with its
  own contract.
- **Caveats.** Only this ratio was tested, only in this pilot (seeds 42 to 51); other loss
  features and the F1 learning-rate pilot (R-514, running) were not checked.
- **Artifacts.** The script `loss_late.py` is in the session scratchpad, outside the
  repository, with a copy in `/tmp` on bioserver03.

## R-515 · 2026-12-03 · Revised residual block code: the stem_residual_variant field

- **What.** The five block variants of `specs/residual_stem_block_v2_proposal.md` (R-465 to
  R-486) are built by `stem_residual_blocks(filters, count, variant)` in
  `src/capsprom/models/residual.py`: `post_add` (the R-417 block, unchanged), `identity_start`
  (no post-add ReLU, Conv_b zero at start), `bottleneck` (1 x 1 down to F/4, kernel 3, 1 x 1 up
  zero at start), `dilated` (`identity_start` at dilation 2^(i-1) in block i), and `bn_branch`
  (batch normalization after each branch convolution, the last one with gamma zero at start).
- **Wiring.** A `stem_residual_variant` field in `CapsPromConfig` and `CnnPromLayeredConfig`,
  default `post_add`, dropped from the state payload at the default, so every existing contract
  and state hash stays valid. A variant other than `post_add` needs B > 0, so every model that
  refuses B > 0 refuses it too. The D3 matched CNN copies the variant of its CapsProm
  configuration; the recon runner path (`model_contract`, `_canonical_training_config`) carries
  it when a base configuration names it.
- **Checks.** `tests/test_residual_stem_variants.py`: the s20 and s47 totals at B = 2 equal
  section 2 of the proposal for all five variants, the four new variants return their input at
  start and still get gradients, the dilations, B = 0 and `post_add` bit for bit, the refusals,
  and the payload. `make check`: 1159 passed, 1 skipped.
- **Next.** The contract of the residual pilot v2
  (`configs/capsprom_global_recon_residual_pilot_v2.yaml`), on the protocol kept by R-497 and
  R-504 with F1, once the owner asks.

## R-520 · 2026-12-03 · Routing diagnostic: coupling stays soft and routing does not shrink the gradient

- **Question.** Before any pilot of a shortcut around routing (`v_j = squash(s_j + λ·W_j·ū)`,
  λ starting at 0, after ReZero), check its premise. Does dynamic routing harden the coupling
  `c_ij`, and does it shrink the gradient reaching the primary capsules, in s20 and s47 with
  F1? Exploratory and descriptive; no contract, no release; it selects nothing.
- **Procedure.** On bioserver03 (RTX 3060, GPU idle), using the code snapshot and the hash-pinned
  training rows of the one-cycle pilot folder (read only). Scratch folder
  `/mnt/nupeb/dprom/capsprom_routing_diagnostic_scratch`. Bases s20 and s47 of
  `configs/capsprom_onecycle_pilot_v1.yaml`, with F1, on the recon pilot trio. Training used
  folds 1 to 4, with Adam at the base's fixed rate and batch 32, for 50 epochs, seed 42.
  After each epoch (and at initialization), on fold 0 only, it measured:
  - the final-iteration coupling: max, entropy, the share above 0.9, and the share of the
    true class below 0.1;
  - the per-sample norm of ∂L/∂u at the squashed primaries.
  The gradient was also measured with uniform coupling on the same weights. No test file was
  read.
- **Findings.**
  - **The coupling stays soft.** At epoch 50 the mean max coupling is 0.60 to 0.63 for s20
    and 0.54 for s47. At most 3.9 % of primaries exceed 0.9, and at most 1.4 % give the true
    class below 0.1. Normalized entropy stays between 0.91 and 0.99. s47 (2 iterations,
    `final_iteration`) is practically uniform routing.
  - **Routing does not shrink the gradient.** The mean gradient at the primaries is of the
    same order under dynamic and uniform coupling. For s20 on Pseudomonas it is larger under
    dynamic (0.48 against 0.29). Lower dynamic medians late in training come from samples
    that already meet the margin, with zero loss. They are not a coupling effect.
  - **A small gradient appears only at initialization, and it comes from the squash.** The
    output norm is about 1e-6 and ∂L/∂u about 1e-5, with identical values under uniform
    coupling, since the squash gradient vanishes as ‖s‖ → 0. Adam leaves this region within
    the first epoch. Every one of the six fits then holds validation MCC at 0 (a single
    class predicted) for the first epochs.
- **Reading.** The vanishing-gradient premise from stacked capsule layers (Ren et al.,
  arXiv 1911.08119) does not hold for these single-routing-layer bases with two output
  capsules. The proposed shortcut also enters the same squash, so it would not bypass the
  only small-gradient region observed. No pilot of the shortcut is proposed. The early
  plateau (squash input scale or initialization) is a separate question, left open.
- **Limits.** The study used one seed and no inference. The uniform-coupling gradient was
  read on weights trained with dynamic routing. The scores are not performance.
- **Artifacts.** `routing_diag.py` and `rows.json` (306 rows) are in the scratch folder above
  and in the session scratchpad, outside the repository. There is no entry in
  `manifests/remote_jobs.json` (a short interactive job).

## R-519 · 2026-12-03 · homegpu01 cleared of old campaign copies

- **Decision (project owner, 2026-12-03, "pode apagar se estiverem lá", then "pode apagar as
  outras também").** Old run copies on homegpu01 were deleted; no project process was running.
  - `~/capsprom_worker/capsprom-stem-norm-pilot-v1` (16 GB: snapshot, training rows,
    checkpoints), left after the stem normalization pilot (N0, F1) readout (R-485).
  - `~/capsprom_runs/efficient_capsprom_local_study_v1` (10 GB; R-450).
  - `~/capsprom_runs/capsprom_global_recon_residual_pilot_v1` (1.5 GB; R-460, R-462).
  - `~/capsprom_worker/modeling-pilot-s-v1`, `-v2`, `-v3` (1.7 GB together).
- **Basis.** Each campaign is complete and its results were returned to the coordinator or the
  workstation, as recorded in the cited entries; no copy was compared file by file before
  deletion. Free space on the WSL disk went from 911 GB to 940 GB.
- **Kept.** `~/capsprom_worker/jobs`, `~/capsprom_worker/synthetic-check-1`, `~/install`
  (wheels and frozen list), and the Conda environment. A later pilot on homegpu01 copies the
  rows it needs again, hash-checked, in its release.

## R-516 · 2026-12-03 · Strong weight decay pilot (AdamW, v2) contract drafted

- **Request (project owner, 2026-12-03, "Decay forte").** A successor to the weight decay pilot
  (AdamW) for the decay values R-497 left untested.
- **Contract.** `configs/capsprom_weight_decay_pilot_v2.yaml` 0.1.0, status `draft`, every gate
  closed; `tests/test_capsprom_weight_decay_pilot_v2.py` checks the pins, that only the decay
  values and the host change from v1, and the closed gates.
  - Arms: Adam (control) against AdamW at 0.03, 0.1, and 0.3, decay on every trainable
    parameter; 72 fits. The values are a draft choice for the owner: half-decade steps above
    v1's largest value, through the usual AdamW range and one value past it.
  - Unchanged from v1: the recon pilot trio, fold 0, seeds 42 to 44, s20 and s47 at B = 0 with
    F1, the epoch rule (50, patience 15), and the decision rule.
  - Host: homegpu01, about 45 min, rough. The control is rerun there, so every pair shares one
    host and no v1 fit is reused. The trio's rows (none RegulonDB-derived) are copied there
    again from bioserver03, hash-checked.
- **Expected effect, rough.** At s20's rate over 25 epochs, decay alone shrinks the weights by
  about 65 % on P. putida at 0.3, but only about 6 % on C. pneumoniae, which makes about 16
  updates per epoch. The small datasets stay weakly decayed at every value; a decay scaled to
  the number of updates is not part of this draft.
- **Pending.** The owner's approval, the runner change (it fixes v1's arms; v2 needs the arms
  read from the contract) with its test, and a bounded release for homegpu01. No run exists.

## R-518 · 2026-12-03 · Strong weight decay pilot (AdamW, v2) contract approved

- **Approval (project owner, 2026-12-03, "Aprovo").** The strong weight decay pilot (AdamW,
  v2), `configs/capsprom_weight_decay_pilot_v2.yaml` (`f8ead1c7…`), drafted in R-516, is
  approved as drafted, including the three decay values (0.03, 0.1, 0.3) and homegpu01 as host.
- **State.** Status `design_approved_execution_blocked`; `owner_design_approval` is true, and
  training and test evaluation stay closed. No state file exists, so the hash above is the
  approved version.
- **Next.** The runner change (arms read from the contract) with its test, then a bounded
  release for homegpu01 with the copy of the trio's rows and a dry check. No run exists.

## R-521 · 2026-12-03 · Strong weight decay pilot (AdamW, v2): runner reads the arms from the contract

- **Request (project owner, 2026-12-03, "Sim, implemente").** The runner change that R-518 left
  pending.
- **Runner.** `src/capsprom/weight_decay_pilot.py`: `load_pilot` reads the arms from the
  contract and accepts only the two approved lists, v1's (`ARMS`) and v2's (`STRONG_ARMS`:
  Adam, AdamW 0.03, 0.1, 0.3); `run` trains those arms. `scripts/run_weight_decay_pilot.py`
  takes `--contract` (default v1, so its commands are unchanged) and the readout uses the
  contract's arms. The training engine, the fit, and the decision rule are unchanged.
- **Tests.** `tests/test_capsprom_weight_decay_pilot_v2.py`: the v2 contract loads with
  `STRONG_ARMS`, `run` refuses without a release, an arm list no contract approved is
  refused, and the readout works on the v2 arms. The v1 and one-cycle tests pass unchanged.
- **Note.** The approved contract (`f8ead1c7…`) still says under `execution.runner` that the
  change is needed; it is not edited, and this entry records the change.
- **Next.** A bounded release for homegpu01 with the copy of the trio's rows from bioserver03
  (they were deleted there, R-519), hash-checked, and a dry check. No run exists.

## R-523 · 2026-12-03 · Pilot R: two corrections to the R-430 RC diagnostic (check, no training)

- **Request (project owner, 2026-12-03, "Corrija esses dois pontos no research log").** A
  recheck of R-430 and R-434 against `outputs/remote_snapshots/modeling_pilot_r_v1/` found two
  small errors in the R-430 RC diagnostic. R-430 is not edited; this entry corrects it.
- **Check.** The SHA-256 of the five snapshot files match the host's `return.sha256`. Every
  arm difference of R-430 and R-434, the parameter ratios, the R3 seed MCCs, and the mean
  |score(x) − score(RC(x))| per arm recompute as logged from `decide.json`, `diagnose.json`,
  and `plan_state.json`. R4 − R0 without collapses on P. putida recomputes as −0.120, against
  −0.121 in R-434, within rounding of the collapse threshold.
- **Correction 1.** The E. coli positives of R0 score higher as given than as their RC by
  +0.23, not +0.22: the mean over seeds is 0.2250 (0.231 / 0.234 / 0.210). C. pneumoniae
  (+0.26) and P. putida (+0.12) stand.
- **Correction 2.** "Negatives are near zero" holds for C. pneumoniae (+0.01) and E. coli
  (−0.02) but not quite for P. putida, where R0 negatives score lower as given than as their
  RC by −0.04 (−0.052 / −0.037 / −0.039; R2 −0.040). The gap is small against the positives'
  +0.12, so the reading of R-430 stands: the labels carry orientation, mainly through the
  positives.
- **State.** No contract, gate, run, or result changed; F-226 stands.

## R-524 · 2026-12-03 · Strong weight decay pilot (AdamW, v2): release drafted

- **Request (project owner, 2026-12-03, "Commit e release").** The bounded release of the
  strong weight decay pilot (AdamW, v2), after the contract (R-516, R-518) and the runner
  change (R-521, commit `a1356f5`).
- **Release.** `configs/capsprom_weight_decay_pilot_v2_release_v1.yaml`, status `draft`,
  `training_enabled` still false. It targets contract `f8ead1c7…` and code `a1356f5`, homegpu01
  (GTX 1080, env `capsprom-py313`), run folder
  `/home/lauro/capsprom_runs/capsprom_weight_decay_pilot_v2`, 72 fits, about 0.75 GPU h, rough.
  - Transfer as in the residual feasibility pilot release: the trio's six training and fold
    files from the E15 recon run folder on bioserver03 through the workstation to homegpu01,
    hash-checked against the materialization record on every hop; no test file; no
    RegulonDB-derived rows. The copies on homegpu01 were deleted in R-519.
  - Dry check on the host before launch: `load_pilot` with the v2 arms, the six file hashes,
    refusal without a release, CUDA on the GTX 1080.
  - Start condition: the dropout pilot (R-522), drafted for the same host and data, never runs
    at the same time.
- **Test.** `tests/test_capsprom_weight_decay_pilot_v2.py` checks the release pins, the host and
  command, that the draft opens nothing, and that an authorized copy opens `training_enabled`
  alone.
- **Pending.** The owner's authorization; then the transfer, the dry check, the registry entry,
  and the launch. No run exists.

## R-526 · 2026-12-03 · Strong weight decay pilot (AdamW, v2): release authorized and launched on homegpu01

- **Authorization (project owner, 2026-12-03, "Autorizo e lance").** Release
  `configs/capsprom_weight_decay_pilot_v2_release_v1.yaml` (`49a98c49…`, commit `ead7cd6`),
  drafted in R-524, opens only `training_enabled` of contract `f8ead1c7…` (R-518).
- **Checks before the launch.** The homegpu01 GPU was idle (0 %, no compute process); the dropout
  pilot (R-522, R-525) was not running.
- **Data.** The six training and fold files of the trio were copied from the E15 recon run folder
  on bioserver03 through the workstation to
  `/home/lauro/capsprom_runs/capsprom_weight_decay_pilot_v2`; their hashes matched the
  materialization record at the source, on the workstation, and on homegpu01. The workstation
  copy was deleted. No test file was copied; no row is RegulonDB-derived.
- **Code.** Commit `ead7cd6` sent as an LF git archive and verified file by file (1,155 files;
  `SNAPSHOT_COMMIT`).
- **Dry check.** `load_pilot` passed (contract `f8ead1c7…`, pins, the v2 arms, epoch rule); the
  six files matched; `run` refused without a release; the release opens `training_enabled`;
  CUDA saw the GTX 1080.
- **Launch.** `run_wd2.sh` (`8ebb162b…`) checked by hash and started with `setsid nohup` at
  2026-12-03T17:09:38Z; Python PID 2090. At 17:10Z the first plan (seed 42, `adam`) existed and
  the GPU was in use. Registry entry `capsprom-weight-decay-pilot-v2`, status running. The
  local ssh that started it was held open by the detached process and stopped by its timeout,
  as in R-514; the remote process was unaffected.
- **Completion.** Exit code 0 in `logs/exit_code`, 12 plans with 72 fits completed or failed,
  plans and MLflow store returned with hashes checked, then
  `scripts/run_weight_decay_pilot.py --contract configs/capsprom_weight_decay_pilot_v2.yaml readout`.

## R-527 · 2026-12-03 · Strong weight decay pilot (AdamW, v2): complete and read out; Adam stays

- **End.** The run on homegpu01 ended at 17:47:19Z with exit code 0, about 38 min after launch: 72 of 72 fits completed, none failed, no collapse in any arm. The 12 plans and the MLflow store (`44545bcc…`) were returned to `outputs/remote_snapshots/capsprom_weight_decay_pilot_v2/`, and all 13 hashes match the host (`returned.sha256`). Registry entry marked completed.
- **Readout.** `scripts/run_weight_decay_pilot.py --contract configs/capsprom_weight_decay_pilot_v2.yaml readout` on the returned plans (`readout.json`, `9b565e32…`), with the decision rule fixed in contract 0.1.0 (`f8ead1c7…`). It reads validation scores of inner fold 0 only; no test file was read.
- **Numbers.** Noise floor: 0.0098. Median over the six base and dataset cells of the seed-mean difference against Adam: 0.03, +0.0007; 0.1, −0.0007; 0.3, +0.0005. Every value is eligible, and none exceeds the floor.
- **Decision: Adam with no decay stays.** No decay value is proposed for the protocol. Together with the weight decay pilot (R-497), decay from 1e-4 to 0.3 shows no effect beyond seed noise on this trio.
- **Pattern, exploratory.** The cell differences grow with the decay but change sign with the dataset: at 0.3, C. pneumoniae loses (s20 −0.015, s47 −0.008), while S. typhimurium at s47 (+0.008) and P. putida (+0.001 to +0.003) gain. Strong decay seems to hurt the smallest set (321 + 321 rows) more than it helps the larger ones. Three seeds on fold 0 cannot separate this from noise.
- **Host copies.** The run folder on homegpu01 keeps the checkpoints and the trio's rows; the rows may serve the dropout pilot, which may now start on that host.

## R-522 · 2026-12-03 · Dropout pilot contract drafted

- **Request (project owner, 2026-12-03, "Rascunhe um piloto de dropout").** No model in the
  project uses dropout (no match in `src/capsprom/`; `dropout: none` in the CNN global studies;
  CNNProm decision D6). The only regularization is early stopping and, under test, AdamW decay.
- **Contract.** `configs/capsprom_dropout_pilot_v1.yaml` 0.1.0, status `draft`, every gate
  closed; `tests/test_capsprom_dropout_pilot_v1.py` checks the pins, that the design matches the
  strong weight decay pilot (v2) except the arms, and the closed gates.
  - Arms: no dropout (control) against `Dropout2d` on the stem output at 0.1, 0.2, and 0.3;
    72 fits on the recon pilot trio, fold 0, seeds 42 to 44, s20 and s47 at B = 0 with F1.
  - Draft choices for the owner: the placement (whole filter maps dropped before the primary
    capsules; none on the capsules, whose lengths carry the class score) and the three values.
  - Decision rule of the weight decay pilots. Also reported: the MCC drop 15 epochs after the
    best epoch (the mild overfitting of R-498) and the late starts per arm (R-509).
  - Host homegpu01, about 45 min, rough. It runs after the strong weight decay pilot; if that
    pilot's value is adopted, this contract is redrafted on it before approval.
- **Pending.** The owner's approval, the code (a `stem_dropout` field dropped from the payload
  at 0.0, the layer, a runner) with tests, and a release. No run exists.

## R-525 · 2026-12-03 · Dropout pilot contract approved

- **Approval (project owner, 2026-12-03, "Aprovo").** The dropout pilot,
  `configs/capsprom_dropout_pilot_v1.yaml` (`7cd9a6c3…`), drafted in R-522, is approved as
  drafted, including the placement (`Dropout2d` on the stem output, none on the capsules) and
  the three values (0.1, 0.2, 0.3).
- **State.** Status `design_approved_execution_blocked`; `owner_design_approval` is true, and
  training and test evaluation stay closed. No state file exists. The contract's order still
  holds: it runs after the strong weight decay pilot (v2), and is redrafted, with a new
  approval, if that pilot's decay value is adopted.
- **Next.** The code (`stem_dropout` field, the layer, a runner) with tests, then a release
  for homegpu01. No run exists.

## R-528 · 2026-12-03 · Dropout pilot code implemented

- **Request (project owner, 2026-12-03, "Implemente o código do piloto de dropout").** The code
  of the dropout pilot, approved in R-525. With R-527 (Adam stays), the contract keeps Adam with
  no decay and needs no redraft.
- **Model.** `CapsPromConfig.stem_dropout` (default 0.0) in `src/capsprom/models/capsprom.py`:
  `F.dropout2d` on the stem output (after the ReLU and the residual blocks, before the primary
  capsules), active in training only. It adds no parameter, so the initial weights equal those
  of the model without dropout. Values outside [0, 1) are refused, and
  `require_original_stem_and_votes` refuses it in the models that build their own stem.
- **Payload.** `stem_dropout` is dropped from the training payload at 0.0
  (`src/capsprom/neural_training.py`), so every existing state hash stays valid.
- **Runner.** `src/capsprom/dropout_pilot.py` and `scripts/run_dropout_pilot.py` (`run`,
  `readout`), on the loop and decision rule of the weight decay pilots. `run` checks the pins
  (with the strong weight decay contract), the arms, the epoch rule, F1, and the approval, and
  refuses without a release. `readout` adds, per arm and dataset, the late starts and the
  median MCC drop 15 epochs after the best epoch, from each fit's `state.json` history.
- **Tests.** `tests/test_capsprom_dropout_pilot_code.py`: payload and weights unchanged at 0.0,
  the refusals, dropout active in training and off in evaluation, the arm adjustment, the
  refusal without a release, and the curve facts.
- **Not done.** The release for homegpu01 (the trio's rows are still there from the strong
  weight decay pilot, R-527) and the run.

## R-529 · 2026-12-03 · Dropout pilot release drafted

- **Request (project owner, 2026-12-03, "Sim, redija").** The release of the dropout pilot,
  `configs/capsprom_dropout_pilot_v1_release_v1.yaml`, status `draft`, `training_enabled`
  false. It targets contract 0.1.0 (`7cd9a6c3…`, R-525) and opens `training_enabled` alone
  once authorized; `tests/test_capsprom_dropout_pilot_code.py` checks its pins and that.
- **Scope.** 72 fits on homegpu01 (about 45 min, rough), Adam with no decay (R-527 proposed no
  value, so the contract stands), validation of inner fold 0 only.
- **Data.** The trio's training files and fold manifests are copied on homegpu01 from the
  strong weight decay pilot's run folder, which kept them (R-527), hash-checked against the
  materialization record; if they are gone, they come again from bioserver03 through the
  workstation.
- **Return.** The 12 plans, the MLflow store, and the 72 per-fit `state.json` files, because
  the readout reads their validation histories (late starts, drop after the best epoch).
- **Pending.** A commit holding the dropout code (R-528) and this release, then the owner's
  authorization, the dry check, and the launch. No run exists.

## R-530 · 2026-12-03 · Strand-swapped label augmentation proposal (pilot V; spec, no run)

- **Request (project owner, 2026-12-03, "Rascunhe a proposta desse piloto de dados").** Draft the
  data option set aside in R-533: the RC of a positive labeled as a promoter on the opposite
  strand.
- **Proposal.** `specs/strand_label_augmentation_proposal.md`, nothing approved. Training rows
  of `train(D)` gain the RC of each positive as a negative for the given strand; evaluation is
  unchanged. Arms V0 lock, V1 augmented, V2 augmented on the RC-equivariant oriented head, V3
  that head alone. Positives with an opposite-strand TSS within 25 bp (Warman et al. 2021)
  are proposed for exclusion from the augmentation.
- **Glossary.** Pilot V added.
- **State.** No contract, build, gate, run, or result changed.

## R-531 · 2026-12-03 · Oriented RC capsule head proposal (pilot U; spec, no run)

- **Request (project owner, 2026-12-03, "Vamos desenvolver esta ideia").** Develop improvement
  option 4 of R-434, the oriented RC-equivariant arm read in R-439. Its prerequisite, a fix for
  the fold collapse, is met by F1 (R-485).
- **Proposal.** `specs/oriented_rc_capsule_proposal.md`, status proposal, nothing approved or
  versioned. The body is that of R2. The class capsule pose splits into "+1" and "−1"
  components, the routing weights of mirrored capsules are tied with a sign,
  `W[(−, c, T−1−t)] = D · W[(+, c, t)]`, and one vector `β_j` per class in the "−1" components
  is added after the last routing iteration. Then `||s_j + β_j||²` splits into an invariant
  part and an antisymmetric part `2⟨s_j⁻, β_j⟩`, which is additive over primary capsules and
  so maps oriented evidence to positions. Any score has a post hoc split (the R-430
  diagnostic), so the design is justified only by the restriction to one strand-breaking
  direction per class and by the exact positional map; the spec says so.
- **Arms.** U0 lock, U1 R2, U2 the signed head with `β`, U3 U2 with `β = 0`; all with F1.
  Primary reading U2 − U1; U2 is kept as an interpretive variant if it is within δ = 0.01 of U1
  on all three datasets and `||β||` is not near 0. Nothing is promoted to the lock.
- **Check.** On random weights of the current `CapsPromRC` with the sign added to the tied
  head (`b = 8` of 16, three routing iterations, double precision), `max |s(RC x) − D s(x)|` was
  1.7e-17 and the score-gap identity `||s + β||² − ||D s + β||² = 4⟨s⁻, β⟩` held to 3.8e-15. The
  script stayed in the session scratchpad; no repository code changed.
- **Open for the owner.** Datasets (pilot R trio recommended), seeds (5 recommended), the
  number of "−1" components (8 of 16 recommended), the decision rule, and the order against
  the approved pilots.
- **Glossary.** Pilot U added.
- **State.** No contract, gate, run, or result changed.

## R-532 · 2026-12-03 · Oriented RC capsule head (pilot U): literature check and reformulations

- **Request (project owner, 2026-12-03, "Confira a literatura primeiro para estratégias afins e
  verifique se há necessidade de reformulações").** Check the literature for strategies related
  to the U2 head of R-531 and for reasons to reformulate it.
- **Sources.** Web search, not systematic. Read in part: Zhou, Shrikumar and Kundaje (bioRxiv
  2020.11.04.368803 v2; the MLCB 2022 PDF was password-protected); Ma (arXiv 2509.18529 v1);
  Cochran et al. 2024 (ProCapNet, PMC11160661). By abstract only: Wang, Walters and Yu (ICML
  2022); Smidt, Geiger and Miller (Phys. Rev. Research 2021); Lenssen, Fey and Libuschewski
  (NeurIPS 2018). Mallet and Vert 2021 as read in R-439.
- **Findings.**
  - The RC literature targets invariant or strand-mirrored outputs. Zhou et al. recommend
    post-hoc conjoining as the default, which gives invariant scores and is excluded here for
    that reason.
  - Ma 2025 treats promoter classification as RC-invariant (human 300 bp windows); pilot R is
    evidence against that for TSS-oriented windows.
  - ProCapNet finds orientation carried by position-fixed core elements (initiator, TCT, TATA
    spacing), with most motifs symmetric: support for a low-rank, localized breaking.
  - U2 is an instance of relaxed equivariance (learned symmetry breaking; Wang et al., Smidt
    et al.) and U3 of equivariant capsules (Lenssen et al.). The breaking vector is the bias on
    "−1" channels that Mallet and Vert's Theorem 3 forbids.
  - No source found tests a learned low-rank strand-breaking parameter on oriented promoter
    windows or reads oriented evidence as an exact positional map.
- **Reformulations (spec section 10).** The model and the arms are unchanged. The question is
  restated as relaxed RC equivariance; post-hoc conjoining is excluded with its reason; the
  initiation site joins the expected position maps; the width of the RC arms (halved filters,
  which Zhou et al. report as harmful) becomes owner question 6, with the lock's widths
  recommended. Input-dependent breaking, a residual non-equivariant path, and an
  RC-consistency penalty were considered and not adopted.
- **State.** No contract, gate, run, or result changed.

## R-533 · 2026-12-03 · Oriented RC capsule head (pilot U): deeper literature review

- **Request (project owner, 2026-12-03, "Aprofunde mais a pesquisa antes").** Deepen the check
  of R-532 before any decision on pilot U.
- **Sources read in part (first part verbatim).** Wu et al., "Relaxed Rotational Equivariance
  via G-Biases in Vision" (arXiv 2408.12454 v3); Warman et al. 2021, Nature Microbiology
  (PMC7612053 author manuscript; the Nature page required a login); Kaba and Ravanbakhsh
  (arXiv 2312.09016 v2); Petrache and Trivedi (arXiv 2305.17592 v2). By abstract: Brown and
  Lunter 2019; Finzi, Benton and Wilson 2021; van der Ouderaa, Romero and van der Wilk 2022;
  iPromoter-CLA and a cascaded capsule network. Not confirmed: Borzoi's strand handling.
- **Findings.**
  - Closest mechanism: G-Biases, input-independent zero-initialized biases on every
    group-convolution filter (C2 to C8, vision, single runs, +0.5 to +1.4 points), never
    interpreted. U2 differs in place (readout only) and purpose (an exact positional map).
  - Kaba and Ravanbakhsh's relaxed equivariance concerns symmetric inputs; for a label on
    which RC acts trivially it reduces to invariance. R-532's wording "relaxed RC
    equivariance" was wrong; U2 is an approximately invariant score with a learned invariance
    error, the quantity Petrache and Trivedi's bounds relate to the data's.
  - Warman et al.: 19% of E. coli TSSs have a divergent partner, mostly 18 bp away, because
    the σ70 −10 reads the same on both strands at that offset; the −35 is directional.
  - No RC-equivariant capsule network for DNA and no learned strand-breaking parameter on
    oriented promoter windows were found.
- **Spec changes (`specs/oriented_rc_capsule_proposal.md`).** Section 1 reframed and
  motivated by promoter symmetry; `β` initialized at zero (U2 starts as U3); expected
  position map refined (−35 and initiation site over −10); new diagnostic: −10 strand symmetry
  of each positive against its oriented term, with the PWM fixed from training rows; section
  10 rewritten (10.1 to 10.5). Not adopted: breaking inside the network, a penalty on `β`, an
  RC-consistency penalty, and an opposite-strand label for the RC of positives. The arms and
  the model's mechanism are unchanged.
- **State.** No contract, gate, run, or result changed.

## R-543 · 2026-12-03 · Pilot V: owner decisions on the design

- **Decision (project owner, 2026-12-03, "Aceito as recomendações da seção 8").** For
  `specs/strand_label_augmentation_proposal.md`: datasets, the pilot R trio; seeds 42 to 46;
  the divergent-TSS exclusion as drafted; arms V0 to V3 as drafted (confirmed by the owner: "Mantenha os
  quatro braços"); order, after pilot U.
- **Next.** Code (RC-with-label transform, exclusion lists, tests) and a versioned contract,
  after pilot U.
- **State.** No contract, build, gate, run, or result changed.
- **Renumbered.** First committed as a second R-534 (commit `6ee83ad`, whose message says
  R-534), at the same time as the dropout pilot launch (commit `67b0e79`). The launch keeps
  R-534, because its authorized release and `manifests/remote_jobs.json` cite that number.
  This entry, R-535 and both pilot specs refer to R-543.

## R-534 · 2026-12-03 · Dropout pilot: release authorized and launched on homegpu01

- **Authorization.** The owner asked, in the weight decay session, to authorize the dropout pilot release, run its dry check and launch it ("Prossiga com estes pontos"). `configs/capsprom_dropout_pilot_v1_release_v1.yaml` is now authorized (`ce06a939…`; commit `111fc70` on top of the dropout code `bd555c3`). It opens `training_enabled` only. The session that drafted the release was archived, so no parallel launch was possible.
- **Transfer.** The tree of `111fc70` was sent to `/home/lauro/capsprom_runs/capsprom_dropout_pilot_v1` as an LF git archive and verified file by file (1,161 files; `SNAPSHOT_COMMIT`). The six trio files were copied on the host from the strong weight decay pilot's run folder and match the materialization record. No test file, no RegulonDB-derived row.
- **Dry check.** On the host, without training: `load_pilot` passes (contract `7cd9a6c3…`), `run` refuses to start without a release, and CUDA sees the GTX 1080. The GPU held no other process.
- **Launch.** The launch script `run_dp.sh` (`3047db15…`) was checked by hash on the host and started with `setsid nohup` at 19:10:22Z (PID 3136); the exit code goes to `logs/exit_code`. A first attempt at 19:10:09Z stopped at the hash check, because the expected value had a stray prefix, and started nothing. 72 fits; about 40 min expected. Registry entry `capsprom-dropout-pilot-v1`.

## R-535 · 2026-12-03 · Pilot U: owner decisions on the design

- **Decision (project owner, 2026-12-03, "Aceito as recomendações das seis perguntas").** The
  recommendations of section 9 of `specs/oriented_rc_capsule_proposal.md` are accepted:
  1. datasets: the pilot R trio (C. pneumoniae, E. coli σ70, P. putida; orig-common-v1);
  2. seeds 42 to 46 (300 fits, about 2.3 h, rough);
  3. `b = 8` of the 16 class-pose components of type "−1";
  4. the decision rule of section 6 (U2 kept as the interpretive variant if U2 − U1 ≥ −0.01
     on all three datasets and `||β||` is not near 0; nothing promoted to the lock);
  5. order: after the approved strong weight decay, dropout, and revised residual block
     pilots, and before pilot V (R-543);
  6. the lock's widths for the RC arms, with sizes reported.
- **Recorded.** Spec Status section; glossary row now "design approved".
- **Next.** Code and tests (spec section 7: F1 in `CapsPromRC`, the `signed` head with `β` at
  zero, the diagnose step), then a versioned contract and a release.
- **State.** No code, contract, gate, run, or result changed.

## R-537 · 2026-12-03 · Pilot U: model code and tests

- **Request (project owner, 2026-12-03, "Implemente o código e os testes da seção 7").**
- **Code.**
  - `DynamicRoutingCapsules` (`models/capsprom.py`): an optional `readout_bias`, added to the
    final sum only after routing, and a `record_routing` switch that keeps the final coupling,
    votes, and sum for analysis. Both default off; the layer is unchanged otherwise.
  - `CapsPromRC` (`models/capsprom_rc.py`): applies F1 (N0 and stem dropout still refused); head
    `signed` with `rc_minus_dims` (b) ties mirrored routing weights with the pose sign
    `D = diag(+1 × a, −1 × b)`; `oriented_bias` adds `β` in the "−1" components, initialized
    at zero; `oriented_contributions` returns the per-primary-capsule oriented term
    `[batch, class, strand, type, position]`. The sign buffer is not saved, so pilot R
    checkpoints still load.
- **Tests.** `tests/test_capsprom_rc.py`: `s(RC x) = D s(x)` at strides 1 and 2 with invariant
  scores; `β = 0` at start gives invariant scores; with random `β`, the squared-norm gap equals
  4 times the summed contributions, the contributions sum to `⟨s⁻, β⟩`, the score order follows
  the gap's sign, and `β` gets a gradient; F1 scales the sum by `N^(−1/2)`; the base layer is
  unchanged by the new switches; config refusals. `tests/test_capsprom_stem_normalization.py`
  now expects the RC model to accept F1 and refuse N0. `make check`: 1,187 passed, 1 skipped.
- **Not yet.** The `diagnose` step and the −10 symmetry diagnostic of spec section 5 belong
  to the pilot U runner, which follows the contract; neither the runner nor the contract
  exists.
- **State.** No contract, gate, run, or result changed.

## R-538 · 2026-12-03 · F1 learning-rate pilot: complete and read out; twice the rate is proposed

- **End.** The run on bioserver03 ended at 19:49:09Z with exit code 0, about 5 h 48 min after
  launch (R-514): 900 of 900 fold jobs completed in 180 units, none failed.
- **Readout.** `scripts/run_f1_rate_pilot.py readout` on the host, with the decision rule of
  contract 0.1.0 (R-510); validation folds of train(D) only, no test file. The plan
  (`f71fa1dc…`), MLflow store (`33ae0f14…`), readout (`04ebc213…`), log (`72d6ab7f…`) and the
  1,800 fold state files were returned to `outputs/remote_snapshots/capsprom_f1_rate_pilot_v1/`
  with hashes checked; the checkpoints stay on the host. Registry entry
  `capsprom-f1-rate-pilot-v1`, status completed.
- **Late starts (validation MCC first reaches 0.2 after epoch 5), folds of 50.**

  | Dataset | F1 × 1 | F1 × 2 | F1 × 4 |
  | --- | --- | --- | --- |
  | C. pneumoniae | 40 | 30 | 30 |
  | C. glutamicum | 44 | 13 | 2 |
  | B. amyloliquefaciens | 44 | 3 | 0 |
  | B. subtilis (CNNProm set) | 0 | 0 | 0 |
  | B. subtilis 168, P. putida (controls) | 0 | 0 | 0 |

  No collapse in any arm.
- **Decision rule.**
  - F1 × 2 against F1 × 1: 90 late starts removed, 8 added, exact one-sided McNemar
    p = 5.4e-19; no added collapse; the median paired MCC difference is at worst −0.0075
    (B. subtilis 168), within −0.01. It passes.
  - F1 × 4: 102 removed, 6 added, p = 6.3e-24, but the median MCC drops by more than 0.01 on
    C. pneumoniae (−0.032) and B. subtilis 168 (−0.021). It fails.
  - **Proposed: F1 × 2**, the smallest passing factor.
- **Other readings.**
  - The median best epoch falls with the rate: on C. pneumoniae 42.5, 29 and 25 at × 1, × 2
    and × 4. At × 2 it is 29 or less everywhere, so the 50-epoch ceiling noted after R-509 no
    longer binds there.
  - C. pneumoniae, the smallest set, still starts late in 30 of 50 folds at × 2 and × 4.
  - B. subtilis of the CNNProm set does not start late under F1 even at the lock rate,
    unlike G3 without F1 (R-506).
- **Consequence (contract).** The proposal changes the G3 training rate. The owner chooses
  between a refit at the locks and a new search under a new contract; the test step stays
  closed until those fits exist (R-442). Nothing has been changed in the protocol yet.

## R-536 · 2026-12-03 · Revised residual block: no dropout in the branch

- **Decision (project owner, 2026-12-03, after the question "Faz sentido usar dropout no bloco
  residual?").** The block pilot (residual pilot v2) has no dropout inside the residual branch.
  Recorded as question 6 of `specs/residual_stem_block_v2_proposal.md` and in its section 2.
- **Why.** Dropout before batch normalization shifts the variance that `bn_branch` learns; the
  zero-start variants pass almost nothing through the branch early on; stochastic depth needs
  many more blocks than B = 2; and with a noise floor near 0.01 and three seeds, a dropout axis
  would multiply the arms without the resolution to read it.
- **Relation to the dropout pilot.** Dropout of the stem output (`Dropout2d` at 0.1 to 0.3,
  B = 0) is tested apart by the dropout pilot (R-522 to R-534), launched on homegpu01. If it
  adopts stem dropout, the block pilot carries it in every arm, as it carries the training
  protocol. Branch dropout returns only in a successor, and only if the block pilot shows the
  larger variants losing on the small datasets while neither the strong weight decay pilot nor
  the dropout pilot fixes it.
- **Order.** The block pilot contract is drafted after the strong weight decay pilot readout
  and, by this decision, after the dropout pilot readout too.

## R-540 · 2026-12-03 · Dropout pilot: complete and read out; no dropout stays

- **End.** The run on homegpu01 ended at 19:47:10Z with exit code 0, about 37 min after launch
  (R-534): 72 of 72 fits completed, none failed, no collapse in any arm. Found at 20:32Z by the
  residual block session at the owner's request ("Sim, trazer e ler"); the registry entry was
  still `running` and is now marked completed.
- **Readout.** `scripts/run_dropout_pilot.py readout` on the host (`readout.json`, `263bf9bc…`),
  with the decision rule of the contract (`7cd9a6c3…`); validation of inner fold 0 only, no test
  file read. The 12 plans, the 72 per-fit `state.json` files, the MLflow store (`aef9e222…`) and
  the readout were returned to `outputs/remote_snapshots/capsprom_dropout_pilot_v1/`; all 86
  hashes of `returned.sha256` match. A local readout on the returned files is identical. The
  checkpoints stay on the host.
- **Numbers.** Noise floor 0.0098. Median over the six base and dataset cells of the seed-mean
  difference against no dropout: 0.1, −0.0008; 0.2, −0.0009; 0.3, +0.0006. Every value is
  eligible, none exceeds the floor.
- **Decision: the model stays without dropout.** No stem dropout value is proposed.
- **Reported, exploratory.**
  - The cells move most on C. pneumoniae, in both directions (s20 −0.015, +0.011, −0.015;
    s47 −0.024, −0.015, +0.0003 at 0.1, 0.2, 0.3); the other cells stay within ±0.007.
  - Late starts per arm (of 18 fits): 8, 9, 9, 8 for none, 0.1, 0.2, 0.3; C. pneumoniae starts
    late in every fit of every arm but one at 0.3. Dropout neither causes nor cures them.
  - Median MCC drop 15 epochs after the best epoch, P. putida: −0.120 without dropout,
    −0.109, −0.109, −0.096 with it; on the other two datasets the drop does not fall with the
    rate. Dropout does not visibly reduce the overfitting of R-498.
- **Consequence.** With R-527, neither strong decay nor stem dropout changes the protocol. The
  residual block pilot v2 carries no dropout (R-536). Its protocol question left open is the
  F1 learning-rate proposal (R-538, R-539), an owner decision.

## R-539 · 2026-12-03 · G3 refit at the locks under F1 at twice the rate: contract drafted

- **Decision (project owner, 2026-12-03, "Refit at the locks").** After the F1 learning-rate
  pilot proposed twice the lock rate (R-538), the owner chose a refit of the 36 G3 locks over
  a new search under F1.
- **Contract.** `configs/capsprom_g3_local_final_v2.yaml`, version 0.1.0, drafted and awaiting
  approval. It repeats the epoch selection and final fits of
  `configs/capsprom_g3_local_final_v1.yaml` (R-305, R-306) with two changes in every inner
  and final fit: vote_scaling inverse_sqrt (F1, R-485) and twice each lock's learning rate
  (R-538). Locks, other hyperparameters, data, inner folds, run seeds, rule A, 50 epochs,
  patience 15 and final-fit strategy A stay as in v1. It pins both pilot contracts and
  readouts and supersedes v1, whose final models are not evaluated on test.
- **Plan.** 1,800 inner fits and 360 final fits on bioserver03 in a new run folder, about 10
  to 15 h, rough. A descriptive comparison with v1 (late starts, collapses, median best
  epoch) is reported; nothing is selected from it.
- **Open questions for the owner.** (1) Keep the v1 run seeds or use new ones. (2) Confirm
  that the refit does not wait for the pilots of the global line (dropout, revised residual
  block, U, V). (3) Keep the superseded v1 final models on bioserver03 or remove them once
  v2 exists.
- **State.** Every gate is closed. No code, release or run exists. The test step stays
  closed (R-442).

## R-541 · 2026-12-03 · Twice the learning rate adopted for the global base configurations s20 and s47

- **Decision (project owner, 2026-12-03, "Adotar a taxa dobrada também para s20 e s47").**
  Under F1, the learning rate of the two base configurations of the global line, s20 and s47
  of the E15 study (0.0005345 and 0.0007654 at B = 0), is doubled, as for the G3 locks
  (R-538, R-539).
- **Scope.**
  - Pilots of the global line not yet run carry F1 at twice the s20 and s47 rates: the revised
    residual block pilot (residual pilot v2, R-486), and pilots U and V. Their contracts name it
    when drafted or revised. As for the optimizer and schedule (R-486), every arm carries it,
    so no pilot is rerun because of it.
  - Pilots already read out at the lock rate keep their decisions: weight decay (R-497, R-527),
    one-cycle (R-504) and dropout (R-540). They compared arms at one common rate; the rate
    change is not tested against them.
  - Approved contracts and the E15 records are not edited; a new contract version names the
    new rate.
- **Evidence and its limit.** The F1 learning-rate pilot measured the G3 locks on six local
  datasets (R-538). No fit of s20 or s47 has run at twice the rate under F1. Their pilots fit
  the recon pilot trio (R-449), which includes C. pneumoniae (642 training rows), the smallest
  late-start set, so the late start of R-506 and R-508 can occur there too. The first pilot
  that runs s20 and s47 at the new rate reports its collapse and late-start counts against
  the earlier F1 fits at the lock rate (dropout pilot, no-dropout arm, R-540), descriptively.
- **State.** No file other than this log changed. The test step stays closed (R-442).

## R-542 · 2026-12-03 · G3 refit contract: owner answers on seeds, waiting and v1 models

- **Answers (project owner, 2026-12-03)** to the three open questions of
  `configs/capsprom_g3_local_final_v2.yaml` (R-539), now under `owner_answers`:
  - **Seeds.** The owner asked whether reusing the v1 seeds is a problem. It is not: they are
    the run_seeds of the training contract, which new seeds would depart from; a seed fixes
    only initial weights and batch order, never a partition or a test row. Seed 42 also
    served the lock search and the stem normalization pilot, on inner validation folds only,
    as in v1. The v1 seeds stay.
  - **Waiting ("Confirme").** The refit does not wait for the global-line pilots (dropout,
    revised residual block, U, V), which tune s20 and s47 of E15, not the local locks. An
    outcome later adopted for local G3 needs another successor contract.
  - **v1 models ("Pode manter o v1").** The v1 final models and checkpoints stay on
    bioserver03, marked superseded.
- **State.** The contract is still at 0.1.0 and not approved; every gate is closed.

## R-544 · 2026-12-03 · G3 refit contract approved

- **Approval (project owner, 2026-12-03, "Approve it").**
  `configs/capsprom_g3_local_final_v2.yaml` (R-539, with the answers of R-542) is approved in
  design. Its status is `design_approved_execution_blocked`, and `owner_contract_approval`
  is true.
- **What it runs.** Epoch selection and final fits of the 36 G3 locks, with F1 and twice each
  lock's learning rate in every fit. Everything else follows v1: run seeds, rule A, 50
  epochs, patience 15, strategy A. That is 1,800 inner fits and 360 final fits on
  bioserver03.
- **Next.** First the driver: the v1 final-stage driver, with an engine-config adjust that
  sets F1 and doubles the rate, plus tests. Then a bounded release for each gate.
- **State.** No code, release or run exists. `epoch_selection_enabled`,
  `final_fits_enabled` and `test_evaluation_enabled` stay false. The test step stays closed
  (R-442).

## R-546 · 2026-12-03 · G3 refit driver implemented

- **What.** `configs/capsprom_g3_local_final_v2.yaml` (R-544) runs through the stage-3
  driver of v1: `scripts/run_g3_local_study.py final --contract
  configs/capsprom_g3_local_final_v2.yaml --stage epochs|final|report`.
- **Code.**
  - `capsprom.g3_final.training_adjust` reads `changes_from_v1` from the contract. For v2 it
    returns the engine-config change of the F1-x2 arm of the F1 learning-rate pilot:
    vote_scaling inverse_sqrt and twice the lock's learning rate. For v1, which has no such
    block, it returns none.
  - The driver passes that adjust to every inner fit (`ReconFit.adjust`) and every final
    fit.
  - `load_final_stage` now checks every pin of the contract: the five of v1, plus the
    predecessor, the stem choice and the rate choice of v2, with their two readouts.
  - Under v2, `report` omits the seed-42 comparison with the search fits, because the fits
    differ from the search by design. The two test stages refuse to run, because their
    predictor does not yet apply the adjust; that waits for the test step's own contract.
- **Host note.** The two pinned readouts are under `outputs/remote_snapshots/`, outside git.
  The release must copy them to the run folder and check their hashes.
- **Tests.** `tests/test_g3_local_final_v2.py` checks:
  - the pins, and the refusal of a changed pin;
  - that v2 equals v1 except for the declared changes;
  - that only the approval gate is open;
  - the adjust, which equals the pilot's `adjust_for("F1-x2")`;
  - the refusal of an unreadable change;
  - the driver wiring under v1 and v2, and the refusal of test scoring under v2.
  `make check` passed: 1,211 tests, 1 skipped.
- **State.** No release and no run exist. The epoch selection, final-fit and test gates
  stay closed (R-442).

## R-545 · 2026-12-03 · Pilot U: contract drafted

- **Request (project owner, 2026-12-03, "Redija o contrato do piloto U").**
  `configs/modeling_pilot_u_v1.yaml`, version 0.1.0, drafted from
  `specs/oriented_rc_capsule_proposal.md` with the owner decisions of R-535, on the form of
  the pilot R contract. Status `drafted_awaiting_owner_approval`; every gate is closed.
- **Design.** The pilot R trio at its G3 locks (trials 34, 33, 28); arms U0 (lock), U1 (pilot
  R's R2), U2 (signed head, `b = 8`, oriented bias) and U3 (U2 with `β = 0`); seeds 42 to 46;
  300 fits on bioserver03, about 2.3 h, rough. Odd primary channels are rounded up for the RC
  arms, as in pilot R. Sizes are reported, not matched: U2 has 0.50 to 0.54 of the lock's
  parameters, 16 more than U3.
- **Training changes in every arm.** F1 (R-485) and twice each lock's learning rate, as in the
  G3 refit v2 (R-538, R-544): 0.0014046, 0.0013024 and 0.0012018.
- **Readings and rule.** Primary U2 − U1; secondary U2 − U3, U1 − U0, collapses and late
  starts per arm. The diagnostics of spec section 5, including the −10 symmetry diagnostic,
  whose PWM is built from training rows before any validation label is read. Decision rule of
  spec section 6 with δ = 0.01; nothing is promoted to the lock.
- **Open questions for the owner.**
  1. Rate. R-541 lists pilots U and V with the global line (s20, s47), but pilot U runs the
     local locks; the draft doubles each lock's rate instead.
  2. The threshold for "`||β||` near 0", left open in the spec; the draft sets a median
     below 0.05.
  3. The order against the G3 refit v2 on the same host. The draft forbids sharing the GPU.
- **Checks.** `tests/test_modeling_pilot_u_v1.py` covers the pins, the doubled rates, the arm
  sizes against the models and the closed gates.
- **State.** No runner, release or run exists. The test step stays closed (R-442).
