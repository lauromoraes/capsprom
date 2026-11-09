# CNNProm Baseline for the E. coli Pilot

## Status and scope

Design approved by the project owner on 2026-11-06 (logs R-088, R-089). Execution is blocked:
the contracts `configs/cnnprom_ecoli_pilot_cnnprom_native_v1.yaml` and
`configs/cnnprom_ecoli_pilot_cnnprom_genomic_v1.yaml` have every job gate closed. Their
inner-fold releases were authorized for bioserver03 (log R-091) and open nothing else.
Final fits and test evaluation are not released.

This is a reimplementation of the architecture published by Umarov and Solovyev (2017,
PLOS One 12(2):e0171410), evaluated under the pilot protocol. It is not a replication
of the article's results. The model is `cnnprom_ecoli` in
`src/capsprom/models/cnnprom.py`.

The CNN matched to CapsProm in parameters and stem
(`specs/substitution_sensitivity_protocol.md`) is a different model and is not
implemented here.

The use of the other Table 2 architectures beyond the pilot is in
`specs/cnnprom_published_architecture_baseline.md`.

## Sources

| Source | Identity |
| --- | --- |
| Article, JATS XML | PLOS, SHA-256 `ce25287238c409cb9321627a835ff91e0f69352c31449769b41688c1610f1c8a` |
| Article, PDF | PLOS, SHA-256 `d50d24abc803b82bb4e492a204c1ef073dc46d6f7bd4bb4a1a3baeeca508a423` |
| Preprint | arXiv 1610.00121, PDF SHA-256 `0ffb5320f89155c7878a0b2ce88ec6e639c4ad072f9ccef681ef8c99f809b65b` |
| Keras 1.1.0 | Tag `1.1.0`: `theano_backend.py`, `convolutional.py`, `pooling.py`, `optimizers.py` |

The article names `learnCNN.py` but publishes no code. `solovictor/CNNPromoterData`
holds only sequences and a README, and a GitHub search found no other copy. The
Softberry page cited by the article returned 404 behind a certificate for another
domain, so its content was not verified. Crossref lists no correction. Table 2 agrees
in the XML, the PDF, and the preprint. The Keras version is an inference from the
article's date, because the article states none.

## Architecture from the source

| Item | Value in the article | Source | Status |
| --- | --- | --- | --- |
| Encoding | One-hot A, T, G, C | Text after Fig 1 | `published` |
| Window | 81 nt, -60 to +20 | Table 1 | `published` |
| Convolutional layers | 2, stacked | Table 2; Methods | `published` |
| Layer 1 | 100 filters, length 7 | Table 2 | `published` |
| Layer 1 pooling | "0", unexplained | Table 2 | `published` |
| Layer 2 | 150 filters, length 21 | Table 2 | `published` |
| Layer 2 pooling | Max pooling, size 12 | Table 2 | `published` |
| Padding and stride | Not given | Methods define stride only | `not_specified` |
| Convolution activation | Not given | Keras 1.1.0 default is `linear` | `not_specified` |
| Dense layer | One ReLU layer, 128 units | Methods | `published` |
| Output | Two sigmoid units | Methods | `published` |
| Loss | Categorical cross-entropy | Methods | `published` |
| Optimizer | Adam | Methods | `published` |
| Learning rate | Not given | Keras 1.1.0 default is 0.001 | `not_specified` |
| Batch size | 16 | Methods | `published` |
| Epochs | Chosen on validation data | Training data section; Fig 2 shows 5 for mouse | `not_specified` for E. coli |
| Early stopping | Not described | None | `not_specified` |
| Dropout, regularization | Not mentioned | Full-text search | `not_specified` |
| Class imbalance | No method described; 839 versus 3,000 | Table 1 | `not_specified` |
| Decision threshold | Not given | None | `not_specified` |
| Initialization | Not given | None | `not_specified` |

The article describes 200 filters of length 21 as the usual architecture, but its
Table 2 gives a different one per organism. This baseline uses the E. coli row.

No `published_code` status appears, because no code was found.

## Fixed choices

Each choice is fixed. There is no hyperparameter search.

| ID | Item | Choice | Reason |
| --- | --- | --- | --- |
| D1 | Pooling "0" | No pooling after layer 1 | Direct reading of the value |
| D2 | Padding, stride | `valid`, stride 1; pooling stride 12 | Keras 1.1.0 defaults; the CapsProm stem is also unpadded |
| D3 | Convolution activation | ReLU | Used by CapsProm. This is an assumption, since the Keras default is `linear` |
| D4 | Output and loss | Sigmoid per output, scaled to sum to one, then log-likelihood | Keras 1.1.0 scales outputs this way for this loss. Computed in log space to avoid 0/0 |
| D5 | Learning rate | 0.001, fixed | Owner decision. It is the likely original value, while 0.0001 was fixed for capsule saturation |
| D6 | Dropout, regularization | None | CapsProm uses none |
| D7 | Initialization | PyTorch defaults | As the CapsProm convolutions |
| D8 | Class imbalance | No weighting | CapsProm uses none |
| D9 | Epochs | Maximum 50, patience 15, inner-validation MCC, lower-median epoch, full refit | Pilot contract |
| D10 | Decision | Argmax, exact tie goes to class 0; score is promoter sigmoid over the sum | The CapsProm rule |

D5 is the one place that departs from the task rule of adopting the CapsProm value first.

Output shapes are 81×4, 75×100, 55×150, 4×150, 600, 128, 2. The model has 395,236
parameters: 2,900, 315,150, 76,928, and 258 by layer.

## Deviations from the article

| Topic | Article | This baseline |
| --- | --- | --- |
| Partitions | Random 70/10/20 | Inherited homology-grouped partitions and five folds |
| Selection | Validation accuracy shown | Inner-validation MCC, lower-median epoch |
| Final model | Trained on the training split | Refit on all training rows at the selected epoch |
| Replication | One reported run | Ten seeds |
| Channel order | A, T, G, C | A, C, G, T, a permutation of the inputs |
| Output order | Promoter first | Non-promoter first, so index 1 is the promoter |
| Framework | Keras on Theano | PyTorch |
| Probability clipping | Keras clips at its epsilon | None, because the loss is in log space |
| Test panels | One | Native and genomic, scored apart |

## Differences from the CapsProm contracts

The panels, inherited folds, ten seeds, epoch rule, device, runner version, and gates
pattern match. These items differ on purpose:

- batch size 16, from the article, against 64;
- learning rate 0.001, by D5, against 0.0001;
- model, loss, and prediction blocks;
- output directories `outputs/cnnprom_ecoli_pilot_v3/cnnprom_native` and
  `cnnprom_genomic`;
- MLflow experiment `capsprom-cnnprom-ecoli-pilot-v3-cnnprom-baseline`. Job keys name
  the dataset, seed, and fold but not the model, so one shared experiment would reuse
  CapsProm runs;
- `canonical_jobs_enabled: false`. A fold of a closed contract runs only with
  `--release`, and the release must open that fold and no other gate.

Adding the architecture leaves the state payload of every other model unchanged, so
runner version 7 stands and CapsProm state stays resumable.

## What the comparison can and cannot claim

It can describe how this architecture behaves on both test panels under the pilot
contract, next to CapsProm and the classical models.

It cannot claim:

- a replication of Sn 0.90, Sp 0.96, or CC 0.84. Partitions, negatives, and metrics
  differ, so those numbers are not comparable;
- that a difference from CapsProm comes from capsules alone. Parameters, stem, batch
  size, and learning rate all differ, and the matched CNN exists for that question;
- an independent choice of architecture. The authors chose Table 2 on the CNNProm
  E. coli data, by a procedure they do not report, and those data contain the pilot's
  positives and native negatives, test records included. The native panel may therefore
  favor this architecture;
- a result from the original software, which was not available;
- genomic promoter detection, as the pilot contract already states.

## Hypotheses

The owner decided on 2026-11-06, before any test result, to include this model (log
R-089). It enters H1 and H2 as one more model. H3 keeps its approved wording and covers
the classical baselines only. Training contract v4 adds H4: CapsProm has a smaller
specificity gap than CNNProm under the same training condition.

H4 does not attribute a difference to capsules, for the reason given above. That
question belongs to the matched CNN.

`configs/cnnprom_ecoli_pilot_training_v4.yaml` carries these changes. Contract v3 is
unchanged, and the CapsProm and classical runner contracts keep pinning it.
`configs/cnnprom_ecoli_pilot_evaluation_v2.yaml` adds `inputs.cnnprom` with its test gate
closed, and evaluation v1 is unchanged. Both CNNProm runner contracts pin v4. In
`pilot_inference.py`, CNNProm against CapsProm is reported as H4, never as H3, and a
positive value favors CapsProm.

## Epoch ceiling

The ceiling stays at 50 (log R-098). Training contract v5 and the v2 execution contracts
would have raised it to 100 (log R-096), but they were not adopted after F-150. They stay
in `configs/` as unused records, with no state and with closed gates.
