# Capsule Head on a Frozen Pretrained DNA Encoder (proposal)

## Status

Drafted 2026-12-07 at the owner's request ("rascunhe a proposta da ablação DNABERT-2
congelado com cápsulas"). It has no contract, code, or run. On 2026-12-07 the owner chose
DNABERT-6 as the encoder ("Vamos usar DNABERT-6"), against the draft's recommendation of
DNABERT-2. M-2 was decided on 2026-12-07 (R-805): DNABERT-6 on the prokaryotic trio is
tier B (label-free pretraining on another species' genome), so the ablation may go ahead.
Contract `configs/frozen_encoder_capsule_head_pilot_v1.yaml` approved on 2026-12-07 (R-808),
with every recommended answer of section 8; execution waits for the code and a release.

## 1. Question

With the input representation held fixed, does a capsule head add anything over a
non-capsule head of similar size? The encoder is a frozen DNABERT-6: its weights do not
change, and every arm reads the same per-token embeddings. So any difference between arms
comes from the head alone, not from pretraining.

This is the clean version of the question "do transformers and capsules combine well?"
A capsule head on a *fine-tuned* encoder would mix the head's effect with the encoder's
adaptation. A comparison with the retrained iPro-MP baseline (`ipro_mp_retrained`, G4),
a fine-tuned DNABERT-6 with an MLP head, would mix it with pretraining.

The ablation is descriptive. It selects nothing for G3 or any confirmatory model, and it
reads inner validation folds only.

## 2. What is known

- **Attention inside CapsProm did not help.** Self-attention routing over the lock's
  primary capsules barely learned and never became active (pilot Q, arm Q1; pilot S, S2g).
  Sparse attention pooling added nothing over W3 (pilot T). Those arms put attention in
  the routing. This proposal puts a transformer *before* the capsules, which was not tested.
- **The window is short.** At 81 nt, the CapsProm stem's receptive field already covers the
  −35/−10 spacing. So a pretrained encoder could add context learned from genomes, but not
  a longer reach.
- **Pretraining exposure.** DNABERT-6 was pretrained, without labels, on the human genome
  only (`specs/external_baselines_proposal.md` section 3), so no prokaryotic record of this
  project can be in it. Every arm shares the encoder, so the comparison between heads is
  unaffected either way. Against the CapsProm lock (reading R2), the encoder still brings
  human-genome pretraining that the lock does not have.
- **Position alignment.** DNABERT-6 reads overlapping 6-mers, so an 81-nt window gives 76
  tokens, and token *i* covers window positions *i* to *i* + 5. The token axis is therefore
  the window axis shifted by the k-mer, with a fixed length and no padding, which is the
  layout the CapsProm primary convolution expects.

## 3. Arms

All arms read the last hidden layer of `zhihan1996/DNA_bert_6` (768 dimensions per 6-mer
token), computed once per sequence and cached. The `[CLS]` and `[SEP]` tokens are dropped,
so every sequence gives a 76 × 768 matrix and no head needs a mask. The existing encoder
(`src/capsprom/features/dna_bert.py`) returns only pooled vectors (`mean` or `cls`); a
per-token output is the one change it needs.

| Arm | Head |
| --- | --- |
| `linear_probe` | Mean of the token embeddings, then one linear layer. The floor. |
| `cnn_head` | The primary convolution of the original CapsProm over the token axis, ReLU, global max pooling, one hidden dense layer of 1,024 units with ReLU, one dense output. |
| `capsule_head` | The original CapsProm with its stem and its decoder removed (`decoder_mode: disabled`): the same primary convolution, squash, dynamic routing to two class capsules, margin loss only. |

"Original CapsProm" means the defaults of `CapsPromConfig` (`src/capsprom/models/capsprom.py`),
with F1 (`vote_scaling: inverse_sqrt`, M-20). It is not a per-dataset G3 lock: those were
searched over a one-hot stem, so their primary layer does not transfer to 768-dimensional
inputs.

`cnn_head` and `capsule_head` share the primary convolution and differ only in what follows
it, so they differ in the capsule machinery alone. The decoder is off because reconstructing
the one-hot window from frozen embeddings is a different task, and its 874 k parameters
(32 → 512 → 1,024 → 324) would leave the heads about 50 % apart.

Parameter counts, at those defaults (32 primary channels × 8 dimensions, kernel 9,
stride 2, two class capsules of 16 dimensions) over 76 tokens, which leave 34 primary
positions:

| Part | `cnn_head` | `capsule_head` |
| --- | --- | --- |
| Primary convolution, 768 → 256 channels, kernel 9 | 1,769,728 | 1,769,728 |
| After it | 264,193 (256 → 1,024 → 1) | 278,528 (1,088 × 2 × 8 × 16 vote weights) |
| Total | 2,033,921 | 2,048,256 |

The two totals are 0.7 % apart. Without the hidden layer, `cnn_head` would have 1,769,985
parameters, 14 % fewer than `capsule_head`, so the hidden layer is what matches them.

Beside the arms, not rerun here: the one-hot CapsProm controls `b0` of bases s20 and s47
from the primary-scale pilot, on the same trio, fold and seeds; and `ipro_mp_retrained` if
G4 has run by then.

## 4. Data and training

- **Datasets.** The recon pilot trio, as in the recent pilots, under
  `configs/prokaryotic_recon_training_v1.yaml`: training folds 1 to 4, validation fold 0,
  as in the primary-scale pilot, so that its `b0` scores serve R2 without a rerun.
- **Seeds.** 42 to 44.
- **Training.** Maximum 50 epochs, patience 15, best fold-0 validation MCC at threshold 0.5,
  with the F3 patience floor (0.05). Only the head trains. Adam with no decay at 0.002 for
  every arm: twice the base rate of 0.001, as M-20 asks for a dynamic-routing head under
  F1. The same rate for all three arms keeps the comparison to the head alone. Batch 32.
- **Embedding cache.** Derived data: it is not committed, and it is stored with the hash of
  its input build and of the model weights. Embeddings are computed in evaluation mode, with
  no dropout, so each sequence has one embedding.
- **Size.** 3 arms × 3 datasets × 3 seeds on fold 0 = 27 head fits. Embedding extraction
  runs once per dataset, over the training rows of all five folds; no test row is embedded.

## 5. Readings (fixed before any run)

- **R1, capsule head.** Per dataset, the seed-mean difference in mean inner validation MCC,
  `capsule_head` minus `cnn_head`. The capsule head is read as adding something under the
  pilot rule (`specs/consolidation_pilot_proposal.md`, δ = 0.01): at least +δ on two of the
  three datasets, none below −δ, and no more collapses than `cnn_head`.
- **R2, representation.** `capsule_head` against the one-hot `b0` controls (s20, s47) of
  the primary-scale pilot on the same dataset, fold and seed. Descriptive only: the encoder
  brings human-genome pretraining and about 89 M frozen parameters that the one-hot models
  do not have (section 2), and the runs come from different hosts.
- **R3, floor.** `cnn_head` and `capsule_head` against `linear_probe`. If neither beats the
  probe, the frozen embeddings already carry what the heads can use, and R1 is reported but
  not read.
- **R4, collapse.** The rate of degenerate fits (best validation MCC below 0.05) per arm.
  768-dimensional inputs may saturate the squash more than the stem's outputs do.
- If R1 fails, the reading is that, on a fixed pretrained representation, capsules add
  nothing over a convolutional head. No fine-tuned capsule variant is then proposed.

## 6. Cost and execution

- **Host.** homegpu01 (GTX 1080), for extraction and head training. The trio holds no
  RegulonDB-derived rows.
- **Order.** M-2 is decided (R-805). Before any run: the contract's approval, DNABERT-6 in
  the external-resource register, the code, and a release.
- **Dry run (done 2026-12-07, homegpu01, synthetic windows only).** `transformers` 5.14.1,
  `torch` 2.13.0+cu126 on the GTX 1080, Python 3.13. DNABERT-6 is a standard BERT, so the
  Triton risk of DNABERT-2 does not apply.
  - **Tokens.** Every one of 2,003 synthetic 81-nt windows gives 78 tokens, 76 6-mers plus
    `[CLS]` and `[SEP]`, with no `[UNK]`. The tokenizer needs the k-mers split by spaces, as
    `src/capsprom/features/dna_bert.py` does; an unsplit window gives 3 tokens.
  - **Weights.** `AutoModel` loads 89,190,912 parameters in 10 s (686 MB in the Hugging Face
    cache). The only unused keys are the masked-language-model head (`cls.predictions.*`),
    as expected for an encoder.
  - **Extraction.** 4,096 random windows, batches of 256: output 76 × 768 per row, all
    finite, 186 rows/s in fp32 with a 1.1 GB peak on the GPU. fp16 is no faster on this
    Pascal card (179 rows/s) and differs from fp32 by up to 0.13 against a standard
    deviation of 0.99, so extraction runs in fp32.
  - **Determinism.** Two passes over the same batch give bit-identical outputs.
- **Cost.**
  - **Extraction (measured rate).** The trio has about 13,200 rows (642 + 1,570 + 10,972):
    about 71 s at 186 rows/s, plus model loading. The cache is about 3.1 GB in fp32
    (76 × 768 per row).
  - **Heads.** The primary convolution over 34 positions is about 60 M multiply-adds per
    sequence, against about 20 M for a whole one-hot CapsProm fit (stem and primary
    convolution over 33 positions). So each `cnn_head` or `capsule_head` fit costs about
    three one-hot fits in compute; the 9 `linear_probe` fits are negligible. The 18 other
    fits come to about 54 one-hot-fit equivalents, under half the primary-scale pilot's 126
    fits.

## 7. Out of scope

- Fine-tuning the encoder together with the capsule head.
- The 251-nt eukaryotic arm.
- The test partitions, and any use of these results for G3 selection.

## 8. Questions for the owner

1. **Encoder.** Decided by the owner on 2026-12-07: DNABERT-6 (`zhihan1996/DNA_bert_6`),
   for its position-aligned tokens and its human-only pretraining.
2. **Datasets and seeds.** Approved (R-808): the recon pilot trio, seeds 42 to 44, as a
   pilot. Extending to the 36 datasets only if R1 holds.
3. **Rule for R1.** Approved (R-808): the pilot rule with δ = 0.01, as in section 5.
4. **Dependence on M-2.** Answered: M-2 decided (R-805); the ablation is tier B.
5. **Contract.** Approved (R-808): `configs/frozen_encoder_capsule_head_pilot_v1.yaml`,
   fixing sections 3 to 5 before any embedding is extracted.
6. **Fold and rate.** Approved (R-808): fold 0 only, as in the primary-scale pilot, so R2 needs
   no rerun; and one rate, 0.002, for all three arms (section 4).
