# External Baselines: iPro-MP Retrained, Fine-Tuned DNABERT-2, and DeePromoter (proposal, decision M-2)

## Status

Drafted 2026-12-04 at the owner's request ("Sim, redigir M-2"), as the proposal for open
decision M-2 of `specs/modeling_methodology.md` (R-574; primary readout R-577). Nothing here is approved,
versioned, implemented, or run. Every gate stays closed until the owner answers section 9.

**Decided 2026-12-07 (R-805).** The owner approved every recommended answer of section 9a
("aprovo as respostas recomendadas da seção 9a"). Implementation follows section 9a,
"What approval changes", and section 10; no contract exists yet.

The source review behind this draft (papers and repositories read on 2026-12-03 and
2026-12-04) is summarized in section 8. Facts marked *unverified* there were not read in a
primary source.

## 1. Question and placement

M-2 asks, for each baseline listed in `specs/project_spec.md` without a design (fine-tuned
DNA-BERT, iPro-MP, EDEN), whether to keep it with a design, defer it to a named later stage,
or drop it. This draft proposes:

| Listed baseline | Proposal |
| --- | --- |
| iPro-MP | **Keep, retrained** under the common protocol (`ipro_mp_retrained`) |
| Fine-tuned DNA-BERT | **Keep as fine-tuned DNABERT-2** (`dnabert2_ft`). The `zhihan1996/DNA_bert_6` classifier is dropped as a separate baseline, because `ipro_mp_retrained` already is a fine-tuned DNABERT-6 |
| EDEN | **Drop** from the project spec: no design, and no source was reviewed |
| (new) DeePromoter | **Add** (`deepromoter`), reimplemented from the article |

The three kept models form a new model group, **G4, external baselines**. The question G4
answers is E14's (`specs/modeling_methodology.md`, experiment matrix): *how do contextual and
later models compare?* G4 is descriptive: outside every Holm family of M-16, no p-value,
and never used to select a model, a threshold, or a configuration of any other group.

iPromoter-CLA (Zhang et al., 2022) stays related work only (section 8.4).

## 2. Common rules for G4

- **Data.** The 36 prokaryotic `orig-common-v1` identities, partitions, inner folds, and
  dependency clusters of the active manifests (protocol v6), local setting only. The 251-nt
  eukaryotic arm (section 6) waits for DEP-5.
- **Training from scratch or from label-free weights only.** No released supervised
  checkpoint is used: iPro-MP's released weights have seen about 80% of every build-v6 test
  partition (F-185), and GUE-fine-tuned checkpoints overlap CNNProm Human and Mouse test
  records (F-109).
- **No search.** Like G1 ("as published, not tuned"), each model keeps its published
  hyperparameters. A value the source does not state is fixed here, before any run, and
  reported as a project choice (sections 3 to 5).
- **Epoch and final-fit rule.** The common neural rule (best inner-validation MCC per fold,
  lower median of the five fold-best epochs, final-fit strategy A), with the ceiling and
  patience of section 9, question 3.
- **Seeds.** The ten run seeds of the final fits (`specs/seed_policy.md`).
- **Threshold and metrics.** 0.5 on the positive score; MCC primary, AUROC beside it, as in
  protocol v6.

## 3. iPro-MP retrained (`ipro_mp_retrained`)

- **Source.** Su et al., *Genome Biology* 26:353 (2025), DOI 10.1186/s13059-025-03819-9;
  code https://github.com/Jackie-Suv/iPro-MP (no license stated); weights
  10.5281/zenodo.15180139 (CC BY 4.0, not used).
- **Model, as released.** DNABERT with overlapping 6-mers (`./DNABERT-6`, so
  `zhihan1996/DNA_bert_6`), `[CLS]` pooling, then an MLP 768 → 512 → 256 → 2 with GELU,
  LayerNorm, and dropout 0.3; AdamW, learning rate 1e-5, batch size 64, padding to 128
  tokens (an 81-nt window gives 76 tokens).
- **What is not reused.** The released `iPro-MP_train.py` runs 5-fold `KFold(shuffle=True)`
  on each species' training file and both picks the checkpoint and reports metrics on the
  same validation fold. Its folds also ignore homology groups. The reimplementation uses
  the architecture and optimizer only; folds, epoch rule, and evaluation come from
  section 2.
- **Pretraining exposure.** DNABERT-6 was pretrained, without labels, on the human genome
  only. No prokaryotic record of this project can be in it.
- **Role.** iPro-MP is the source study of 23 of the 36 datasets, so this is the natural
  "published method on its own data" baseline under the common protocol.

## 4. Fine-tuned DNABERT-2 (`dnabert2_ft`)

- **Source.** Zhou et al., ICLR 2024, arXiv 2306.15006; code
  https://github.com/MAGICS-LAB/DNABERT_2 (Apache-2.0); weights
  `zhihan1996/DNABERT-2-117M` (license *unverified*).
- **Model.** 117M parameters, BPE vocabulary 4,096, ALiBi positions (no fixed length
  limit), with a sequence-classification head.
- **Published fine-tuning recipe.** Full fine-tuning (LoRA was used only for Nucleotide
  Transformer baselines), AdamW, learning rate 3e-5, batch size 32, 50 warm-up steps,
  weight decay 0.01, fp16; the paper selects by lowest validation loss every 200 steps. Here
  selection follows section 2 instead.
- **Pretraining exposure.** A multi-species corpus of 135 species (32.49 billion nt); the
  paper states bacteria are among them (Table 11, *species list unverified*). Before any
  run, the external-resource register of `docs/external_resource_leakage_finding.md`
  (section 4, item 1) gets an entry, and the 36 assemblies are matched by accession
  against Table 11.
- **Proposed reading of the pretrained-weights rule** (open in M-2): label-free genome
  pretraining is allowed if registered. The argument is that it saw no label, and that it
  covers positives and controls alike, since `recon` controls come from the same replicon
  as their positive (negative-control protocol v2, section 3.1). This argument is not
  measured. A dataset whose assembly is in the corpus is flagged in every report.
- **Install risk.** The README targets Python 3.8 and an optional Triton build for flash
  attention. The project runs Python 3.13; the plain-PyTorch attention path must be
  checked in a dry run.

## 5. DeePromoter (`deepromoter`)

- **Source.** Oubounyt et al., *Front. Genet.* 10:286 (2019), DOI 10.3389/fgene.2019.00286.
  No official code and no data-availability statement. An unofficial PyTorch reimplementation
  (https://github.com/egochao/DeePromoter, MIT, last change 2021) is a cross-check only.
- **Architecture, from the article.** Parallel convolution branches of window 27, 14, and 7
  (non-TATA model; the TATA model drops the 7), each with ReLU, max pooling of window 6, and
  dropout 0.5; branches concatenated; one bidirectional LSTM of 32 units; flatten, dropout
  0.5, dense 128 with ReLU, dropout 0.5, one sigmoid output. Adam, learning rate 0.001,
  batch size 32, 50 epochs with early stopping. Input one-hot, 300 nt.
- **Gaps fixed here (project choices, section 9 question 4).** Filter count per branch,
  pooling stride, padding, whether 32 units are per direction, and the loss
  (binary cross-entropy assumed). The draft proposes: the egochao values where its code
  states them, otherwise 'same' padding, pooling stride equal to its window, and 32 units
  per direction.
- **81-nt adaptation.** With 'same' padding and pooling 6, each branch leaves 13 positions
  for the LSTM. The non-TATA (three-branch) model is used for every prokaryotic dataset.
- **Why it is in G4.** The article is the reference argument that easy negatives inflate
  promoter predictors. With negatives made from positives (each cut into 20 fragments, 12
  replaced at random, 8 kept), it reports CNNProm at MCC 0.26 (Human non-TATA) and 0.17
  (Mouse non-TATA) against 0.92 and 0.82 for DeePromoter (Table 2). Those negatives are
  **not** adopted here (section 7).

## 6. Negative controls

Every G4 model is read under the same negative-control design as G1 and G3:

- **Training.** On the `orig-common-v1` training partition with its source negatives. For
  the 23 iPro-MP datasets these are iPro-MP's own CDS and convergent negatives, so
  `ipro_mp_retrained` is trained on the negative definition it was designed for.
- **Test panels** (negative-control protocol v2, section 6):
  - `orig-common-v1` test panel;
  - `recon` panel with `genomic_gc_matched` controls, compared with the `orig` panel only on
    the positives with a valid pair in both. MCC is per panel, never on concatenated panels.
- **References beside every model.** The GC-only reference (R-052) and the CDS-only
  reference (R-211), with a paired bootstrap on shared test indices.
- **Coding strata (R-223).** MCC and AUROC on the coding and non-coding strata, and AUROC
  and recall on intragenic and intergenic positives, on both panels.
- **Primary readout, fixed before any run.** Per model and dataset, on the positives with a
  valid pair in both panels:
  - **Panel shift.** ΔAUROC and ΔMCC at prevalence 0.5, from `orig` to `recon`. The
    positives are the same in both panels, so recall does not move and the shift measures
    the negative definition alone. MCC at prevalence 0.5 is the same operating point
    rescaled with `mcc_at_balanced_prevalence` (`src/capsprom/pilot_inference.py`), because
    `recon` is 1:1 and `orig` is not (about 1:2 in iPro-MP, R-185). Raw per-panel MCC is
    still reported, but never compared across panels.
  - **Margin over the CDS-only reference** on each panel, beside the panel shift. A model is
    read as learning promoter signal beyond composition and coding status only by its
    margin over both references on `recon`. A model that keeps its margin on `orig` and
    loses it on `recon` is reported as fitting the source negative definition.
  The same readout is computed for G1, G3, and the reference configuration on the same
  shared positives, so G4 is placed against the project's own models.
- **Secondary readouts.**
  - Recall on intragenic positives, against intergenic ones (R-223): the direct test of a
    "non-coding means promoter" shortcut, expected mainly in the two pretrained models.
  - Rank stability: per dataset, whether the order of G1, G3, and the G4 models by AUROC
    is the same on `orig` and `recon`, reported as a count of inversions.
- **Status of the readouts.** Descriptive, with no p-value; bootstrap intervals as in
  protocol v6. The GC-only reference is a sanity check on `recon`, where GC is matched by
  construction and the reference should sit near chance.
- **251-nt arm (later, DEP-5).** `dnabert2_ft` and `deepromoter` on the reconstructed v3
  eukaryotic builds with the R-225 references, under `specs/eukaryotic_protocol.md`.
  `ipro_mp_retrained` is prokaryotic only.

## 7. Out of scope

- **DeePromoter's fragment-substitution negatives.** A new negative condition needs a new
  version of the negative-control protocol. Each such negative keeps about 40% of its
  positive, so a pair would have to share one homology group. Recorded as a candidate
  condition, not proposed.
- **Released supervised weights** of iPro-MP and GUE checkpoints (section 2).
- **The DNA-BERT feature encoder** (`specs/feature_architecture.md`) is unchanged; this
  draft covers only the classifier role.
- **Transfer and zero-shot settings** (E6, E7) for G4.

## 8. Source review

### 8.1 iPro-MP

Positives come from PPD; negatives are 81-bp CDS windows (from CDS over 2,000 bp) and
convergent intergenic windows, CD-HIT filtered, split 4:1
(`docs/dataset_reconstruction_sources.md`). 171 sequences occur under both labels (F-163).
The repository releases training and prediction scripts and the benchmark files.

### 8.2 DNABERT-2

Read: the arXiv v2 text and the repository README. Corpus size and tokenizer are from the
paper; the bacterial species list (Table 11) and the weights license were not checked.

### 8.3 DeePromoter

Read: the full Frontiers text and Europe PMC XML. Datasets: EPDnew human and mouse, TATA and
non-TATA, 3,065 to 26,532 positives each, one negative per positive; 5-fold cross-validation
(3 train, 1 validation, 1 test), precision, recall, MCC. Not stated: filter counts, EPDnew
version, whether a negative stays in its positive's fold, homology reduction.

### 8.4 iPromoter-CLA (not proposed)

*Comput. Methods Programs Biomed.* 226:107087 (2022), DOI 10.1016/j.cmpb.2022.107087,
PMID 36099675. Full text read on 2026-12-11 (literature check, commit 81c35b0d; owner-approved
update). One-hot 81 x 4 input, three 1-D convolutions, 1-D primary capsules and digit capsules
with dynamic routing, then a BiLSTM (32) and self-attention (32); a two-layer predictor (its
section 2.2, Fig. 2). Cross-entropy loss and Adam, no decoder (section 2.3); no reverse-complement
handling. First layer: accuracy 0.86 and MCC 0.7211 in 5-fold cross-validation on the
iPSW(2L)-PseKNC benchmark (CD-HIT 0.85), with no independent test (sections 2.1, 3.1). The
article gives no code or data availability statement, and no public code was found (checked
2026-12-11). A reimplementation could not be checked against the original, so it stays related
work.

### 8.5 Promotech (not proposed)

*Genome Biol.* 22:318 (2021). Retrained on 81-nt one-hot windows it is a random forest close
to G0's XGBoost; its released models were trained on bacteria that overlap this project.

## 9. Questions for the owner

1. **M-2 outcome.** Accept the table of section 1: keep `ipro_mp_retrained` and `dnabert2_ft`,
   add `deepromoter`, drop EDEN and the separate DNA_bert_6 classifier?
2. **Pretrained-weights rule.** Accept the reading of section 4 (label-free pretraining
   allowed if registered and flagged)?
3. **Epoch budget.** The common ceiling 50 and patience 15 for `deepromoter`; for the two
   transformers, which take many steps per epoch on the iPro-MP datasets, the draft proposes
   ceiling 10 and patience 3, to be confirmed by a measured dry run.
4. **DeePromoter gaps.** Accept the project choices of section 5?
5. **Order and host.** The draft proposes `deepromoter` first (cheapest, CPU or GTX 1080),
   then `ipro_mp_retrained`, then `dnabert2_ft`, after the G1 and G3 final fits, on
   homegpu01. Cost is not estimated; a dry run per model measures it.

## 9a. Decision proposal (2026-12-07)

Drafted at the owner's request ("redija a proposta de decisão do M-2"), three days after
section 9. It recommends one answer per question and takes in what changed since: the
frozen-encoder capsule head ablation (`specs/pretrained_encoder_capsule_head_proposal.md`)
also waits for question 2, and the DNABERT-6 dry run on homegpu01 measured that model
(R-799). Nothing is decided until the owner answers.

### What changed since section 9

- **A second use of pretrained weights.** The ablation reads a frozen DNABERT-6 encoder. So
  the rule of question 2 must cover frozen encoders in ablations, not only fine-tuned
  baselines.
- **DNABERT-6 is measured.** 89.2 M parameters; an 81-nt window gives 76 6-mer tokens plus
  `[CLS]` and `[SEP]`; forward extraction at 186 rows/s in fp32 on the GTX 1080, with a
  1.1 GB peak (R-799). It loads under Python 3.13 with `transformers` 5.14.1.
- **Table 11 read (2026-12-07).** See "Table 11 against the 36 datasets" below.
- **Unchanged.** DNABERT-2's weights license is still *unverified*. Neither the Triton path nor plain-PyTorch attention of DNABERT-2 has been
  tried on the GTX 1080.

### The rule as it stands

Protocol v6 (`configs/evaluation_protocol_v6.yaml`, `external_pretrained_weights`) says only:
released pretrained weights are never evaluated on a test partition their training data
overlap (F-108, F-109, F-185). Read literally, "training data" includes the unlabeled genome
of a self-supervised pretraining. Then DNABERT-2 is barred from every dataset whose assembly
is in its corpus, and DNABERT-6 from every human dataset of the 251-nt arm, because those
windows are re-read from hg38 (`specs/eukaryotic_protocol.md`). The leakage finding left
this exposure open on purpose: "Unsupervised DNABERT pretraining on the human genome is a
separate exposure, not measured here" (`docs/external_resource_leakage_finding.md`,
section 3, item 5).

### Recommended answers

1. **Outcome (question 1).** Accept section 1 as drafted: keep `ipro_mp_retrained` and
   `dnabert2_ft`, add `deepromoter`, drop EDEN and the separate DNA_bert_6 classifier. G4
   stays descriptive.

2. **Pretrained weights (question 2): a rule in three tiers.** It separates what the weights
   saw *with labels* from what they saw *without labels*:
   - **Tier A, label-bearing overlap: barred.** Weights that were fine-tuned or trained
     with labels on data that overlap a test partition are never evaluated there. This is
     the v6 rule unchanged (released iPro-MP weights, GUE checkpoints).
   - **Tier B, label-free pretraining on another species' genome: allowed, registered.**
     The pretraining corpus cannot hold a record of the test set. Example: DNABERT-6
     (human only) on the 36 prokaryotic datasets. The weights' corpus goes into the
     external-resource register, and reports name the pretraining.
   - **Tier C, label-free pretraining on a corpus that contains the test set's own
     assembly: allowed only as a flagged, separate reading.** The model has seen the test
     windows as unlabeled sequence, both classes alike. That cannot teach it the label, but
     it can make the test windows familiar. Results on such datasets are reported apart,
     never pooled with tier-B datasets in any summary, and never used to rank G4 against
     G1 or G3. Examples: DNABERT-2 on any dataset whose assembly is in Table 11; DNABERT-6
     on the human sets of the 251-nt arm.
   - **Tiers of `dnabert2_ft`.** Table 11 gives no accession, so the tier is fixed by name
     (see "Table 11 against the 36 datasets" below): a dataset is tier C when the corpus has
     an entry of its genus whose species or strain is not given or is close to it, and tier
     B otherwise. The owner kept this by-genus rule on 2026-12-07 ("mantenha a regra por
     gênero"), because the corpus cannot be checked (below).
   - **Out of scope.** The project's own pretraining on the recon pools (E6, E7, X6) uses
     no external weights and stays under M-8.

   Under this rule, the frozen-encoder ablation is tier B on the recon pilot trio and can
   go ahead; `ipro_mp_retrained` is tier B on all 36 prokaryotic datasets.

   *Alternatives.* **Strict:** the literal reading above. It drops `dnabert2_ft` on the
   flagged datasets and DNABERT-6 from the human 251-nt sets, and keeps tier B. **Permissive:**
   section 4 as drafted, with label-free pretraining allowed everywhere and only a flag. The
   tiers sit between the two. They keep every run the permissive reading allows, but stop a
   tier-C result from entering a comparison.

3. **Epoch budget (question 3).** Ceiling 50 and patience 15 for `deepromoter`; ceiling 10
   and patience 3 for the two transformers, confirmed by a fine-tuning dry run per model. A
   backward pass costs about twice the forward, so DNABERT-6 should train at roughly 60
   rows/s on the GTX 1080, about 3 minutes per 10,000 rows per epoch. That figure is an
   estimate from R-799; it is not measured.

4. **DeePromoter gaps (question 4).** Accept section 5 as drafted.

5. **Order and host (question 5).** On homegpu01:
   1. the frozen-encoder ablation, as soon as M-2 is decided: it reads inner validation
      folds only, so it need not wait for the final fits (tier B, smallest, encoder already
      measured);
   2. after the G1 and G3 final fits, `deepromoter`;
   3. `ipro_mp_retrained`;
   4. `dnabert2_ft`, last, after its license and its install on the GTX 1080 are checked.

### Table 11 against the 36 datasets

Read on 2026-12-07 from the arXiv v2 PDF (ICLR 2024 version, appendix B.1). The table lists
135 species: 100 bacteria, 11 fungi, 2 protozoa, 7 mammals (human and mouse among them), 10
invertebrates and 5 vertebrates, with nucleotide counts. It has no archaea. It gives no
accession or assembly, and the paper does not say where the genomes came from.

No strain of the 36 datasets is named in the table. Eight groups share a genus with an
entry whose species or strain is not given, or is close:

| Datasets | Table 11 entries | Reading |
| --- | --- | --- |
| *S. meliloti* 1021 | Sinorhizobium (genus only) | could be *S. meliloti* itself |
| *S.* Typhimurium (CDBProm) | Salmonella S096 02912, Salmonella Zj-F75 | strains, very likely *S. enterica* |
| *P. putida* KT2440, *P. aeruginosa* (CDBProm) | four *Pseudomonas*, among them *P. promysalinigenes* | *P. promysalinigenes* is in the *P. putida* group |
| *B. subtilis* 168, *B. amyloliquefaciens*, CNNProm Bacillus | Bacillus Bc15, Bacillus Bs3 2021 | species not given |
| *S. aureus* MW2, *S. epidermidis* | Staphylococcus Gdq20D1P, Staphylococcus M0911 | species not given |
| *S. coelicolor* | five *Streptomyces*, other strains or species | same genus |
| *E. coli* (CNNProm, iPro-MP), *S. flexneri*, *K. pneumoniae* | Enterobacteriaceae Bacterium | family only |
| *X. campestris* | Xanthomonadales Bacterium | order only |

These are tier C. The other datasets have no corpus entry of their genus and are tier B:
*Campylobacter* (four strains), *Helicobacter* (two), *Corynebacterium* (three),
*Chlamydophila*, *Acinetobacter*, *Bradyrhizobium*, *Burkholderia*, *Mycobacterium*,
*Nostoc* and *Anabaena*, *Synechocistis*, *Synechococcus*, *Paenibacillus*, and the archaea
*Haloferax* and *Thermococcus*. Related genera in the corpus (*Mycolicibacter*,
*Paraburkholderia*, *Agrobacterium*, *Mesorhizobium*, *Cyanobium*, *Prochlorococcus*) do not
change this: their genomes cannot hold the project's windows, though they share
composition.

**Why the tiers are by genus, not by alignment.** An alignment of the tier-C test windows
against the corpus would settle each case without accessions, since a window with a
neighbour in the corpus was seen whatever its species. The corpus cannot be read:

- The repository README (section 5) and the maintainer's reply in issue #100 (July 2024)
  link it as a Google Drive file (`1dSXJfwGpDSJ59ry9KAp8SugQLK35V83f`).
- On 2026-12-07 its view page answered HTTP 401 without a sign-in, and its download link
  redirected to the Google sign-in page, so neither its size nor its contents could be
  seen.
- An open issue (#153, April 2026, no maintainer reply) says the file holds raw sequences
  without species labels.
- No accession list exists in the repository, its issues, or Hugging Face.

The tiers above therefore stay by genus. A dataset may be put in tier B by alignment only if
the corpus becomes readable.

   The ablation goes first because it needs no fine-tuning and its result tells whether a
   capsule head on DNABERT-6 is worth reporting next to `ipro_mp_retrained`.

### What approval changes

- **Protocol.** `external_pretrained_weights` gets tiers A to C in a new evaluation protocol
  version (v6 stays immutable), with the register as a precondition for tiers B and C.
- **Register.** DNABERT-6 (hg38) and DNABERT-2 (135 species) enter the external-resource
  register of `docs/external_resource_leakage_finding.md`.
- **Decision row.** M-2 of `specs/modeling_methodology.md` becomes decided, and
  `specs/project_spec.md` changes as in section 10.

## 10. Next steps after approval

1. Update `specs/project_spec.md` (baseline list) and the M-2 row.
2. Register DNABERT-2's corpus in the external-resource register.
3. One versioned contract per model, with its own state path, then code in the model and
   runner modules (not in `experiment.py`).
