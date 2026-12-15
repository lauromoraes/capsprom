# The decoder in capsule networks: a verified literature review

Date: 2026-12-10. Scope: panorama only. This document answers three questions
about reconstruction decoders and auxiliary heads in capsule networks and in DNA
sequence models. It makes no recommendation about the CapsProm decoder and
proposes no experiment. Research log entries: R-874, R-876 (tables checked) and
R-955 (second pass, §5.3).

## 1. How the review was done

- **Search.** Web and arXiv searches, Europe PMC (`"capsule network" AND (DNA OR
  promoter OR enhancer OR methylation OR RNA)`, 278 hits, first 100 titles
  screened), GitHub code searches for genomic capsule models. The queries are
  listed in §8.
- **Verification.** Each paper was opened at a primary source: the arXiv
  abstract and PDF, the proceedings page, PubMed Central or the publisher page.
  The decoder, loss and ablation passages were read in the full text. Where only
  the abstract or the code could be opened, the source table (§7) says so, and
  claims resting on it are marked **not verified**.
- **Labels.** Each claim carries one of:
  - **[M]** measured: a number or result the paper reports, with its table or
    section;
  - **[A]** the authors' interpretation or stated purpose;
  - **[R]** the reviewer's own reading, not stated by the authors.
- **Tables checked against the rendered PDF.** The tables first rebuilt from PDF
  text extraction (Efficient-CapsNet Tables 2 and 4, Gu et al. 2021 Tables 2
  and 4, VideoCapsuleNet Table 2, Qin et al. 2020 Tables 1 and 2) were checked
  against images of the arXiv PDF pages. Every number quoted here matched the
  rendered table.
- **AI assistance.** The search, reading and drafting were done with Claude
  (Anthropic), using the ARS deep-research skill in literature-review mode, with
  three parallel search-and-verification passes. The project owner has not yet
  read the sources.

## 2. Project context (read only, nothing changed)

- `src/capsprom/models/capsprom.py` implements a class-conditional dense
  decoder with hidden layers of 512 and 1,024 ReLU units and sigmoid outputs
  that reconstruct the `L x 4` one-hot input. `decoder_mode` is
  `selected_vector` (only the selected 16-D capsule), `masked_flatten` (the
  class-masked two-capsule tensor, flattened) or `disabled`.
- The decoder has been off in the experiments since decision D6, where the
  search space fixes it as disabled (R-151; `src/capsprom/search_spaces.py`).
  Two guards differ in what they refuse:
  - `NeuralTrainingConfig` refuses a nonzero `reconstruction_weight` with a
    disabled decoder (`src/capsprom/neural_training.py:231`).
  - The model variants refuse an enabled decoder (`capsprom_efficient.py`,
    `capsprom_rc.py`, `capsprom_variants.py`).
- `specs/capsprom_reproduction.md`, "Predeclared decoder and reconstruction
  ablation": both `selected_vector` arms left single-class collapse, and
  neither `masked_flatten` arm did. The reconstruction gradient was 4 to 7
  orders of magnitude below the margin-loss gradient. The spec reads this as
  fragile optimization near a single-class solution, not as domination by the
  reconstruction term.
- The published CapsProm (Moraes et al., 2022; arXiv full text checked) has no
  decoder. Its digit capsules feed a 128-unit dense layer and one sigmoid
  output, trained with margin loss (§3.3 of the preprint). The decoder in this
  repository comes from aligning the reimplementation with the seminal CapsNet
  (`specs/capsprom_reproduction.md`, "Seminal-alignment contract version 3").

## 3. Question 1: where the decoder is used, for what, and who removes it

### 3.1 The original decoder

Sabour, Frosst and Hinton (2017) attach three fully connected layers to the
digit capsules. During training, every capsule except the true-class one is
masked to zero. The loss is the sum of squared pixel errors scaled by 0.0005, so
that it does not dominate the margin loss [A, §4.1]. The layer sizes
512-1024-784 appear in their Fig. 2.

- **Purpose.** Regularization: make the class capsule encode instantiation
  parameters [A, §4.1].
- **Interpretability.** Perturbing one capsule dimension at a time and decoding
  the result shows dimensions tied to stroke width, skew and similar attributes
  [M qualitative, Fig. 4; A for the attribute names].
- **Segmentation of overlapping digits.** On MultiMNIST, each of the two top
  capsules is decoded separately [M, §6].
- **Evidence for regularization.** MNIST test error, 3 trials [M, Table 1]:

  | Routing iterations | Without reconstruction | With reconstruction |
  |---|---|---|
  | 1 | 0.34 ± 0.032 | 0.29 ± 0.011 |
  | 3 | 0.35 ± 0.036 | 0.25 ± 0.005 |

  The baseline CNN gives 0.39. The decoder raises the parameter count from
  6.8M to 8.2M [M]. [R] With n = 3 and no test, the gap is small in absolute
  terms, and MultiMNIST has no row without reconstruction.

### 3.2 Uses of the decoder after 2017

**Regularizer, kept in the main model.**
- Xi et al. (2017) on CIFAR-10. Reconstructions are blurry [A]. A 2-D
  reconstruction term on 3-D object images may regularize badly [A, stated as a
  hypothesis, §6.3]. Changing the scale to 0.0001 gave 69.21% against 70.34%
  [M, Table 1, 25 epochs].
- DeepCaps (Rajasegaran et al., 2019). A class-independent deconvolutional
  decoder, said to be a better regularizer [A]. No ablation without the decoder
  was found [R].
- Efficient-CapsNet (Mazzia et al., 2021). Dense decoder with a mean L2 loss
  weighted 0.392, which equals 0.0005 x 784 [M/A]. MNIST error with and without
  reconstruction [M, Table 2, single values without spread]:
  - their CNN baseline: 0.48 without, 0.4 with;
  - Base-CapsNet: 0.54 without, 0.39 with.

  On smallNORB [M, Table 4], the CNN goes from 5.9 to 4.59 and Base-CapsNet
  from 4.58 to 4.33. [R] The decoder lowers the error of the CNN too: by less
  than for Base-CapsNet on MNIST (0.08 against 0.15 points), by more on
  smallNORB (1.31 against 0.25). Efficient-CapsNet itself is reported only with
  the decoder. The same table gives the authors' own rerun of the original
  CapsNet as 0.36 ± 0.04, against the 0.25 published by Sabour et al. [M].
- HitNet (Deliège et al., 2018). Dense decoder, MSE weighted 0.392. The decoder
  is also used to build class prototypes and to generate training data.
  Training on decoder-augmented data gave 0.33% and 0.30% MNIST error over 20
  models [M, §3.2]. The authors attribute blurry CIFAR-10 and SVHN
  reconstructions to a shallow decoder, short capsules, and the need to
  reconstruct the background [A].
- SegCaps (LaLonde & Bagci, 2018; journal version 2021). The reconstruction is
  of the input masked to the positive class, and is meant to counter
  discriminative "mode collapse" [A]. Journal Table 12 [M]:
  - without reconstruction: Dice 88.58 ± 1.03;
  - with reconstruction: Dice 88.92 ± 0.66.

  [R] The difference is inside one standard deviation, and the no-reconstruction
  row is identical, digit for digit, to another row of Table 13. The authors
  state that weights from 1 to 0.001 give similar results [A, no numbers].
- Jiménez-Sánchez et al. (2018), medical images. Fully connected decoders
  regularize but lose information on complex backgrounds [A]. No ablation.
- ParseCaps (Geng et al., 2024). CE-MRI accuracy by reconstruction weight λ
  [M, Table 11]: 99.38% at 0.005, 98.90% at 0.001, 98.32% at 0 (no decoder).
  [R] Single runs, no variance; the decoder adds about 3.1M parameters, so
  capacity is confounded.

**Interpretability only.** Group Equivariant Capsule Networks (Lenssen et al.,
2018) attach a decoder only to test disentanglement; it is not part of the
classifier [M, §reconstruction]. Byerly et al. (2021) add one only for
perturbation figures.

**Adversarial and out-of-distribution detection.**
- DARCCC (Frosst et al., 2018). An input is flagged when the distance to its
  class-conditional reconstruction exceeds a validation threshold [M, §2-4].
  The authors say the method works beyond capsule networks, and that a
  reconstruction-aware attack defeats it [A].
- Qin et al. (2020). Class-conditional reconstructions detect adversarial
  images, with a threshold at the 95th percentile of validation distances [M].
  The three models have the same parameter count. Undetected rate of
  successful white-box Carlini-Wagner attacks on MNIST [M, Table 1]:

  | Model | targeted (%) | untargeted (%) |
  |---|---|---|
  | CapsNet, class-conditional | 2 | 19 |
  | CNN, class-conditional reconstruction (CNN+CR) | 8 | 28 |
  | CNN, unmasked reconstruction (CNN+R) | 47 | 63 |

  On Corrupted MNIST the undetected rates are mostly near zero for all three,
  and CapsNet has the highest error on several corruptions, for example 92.0%
  against 72.0% (CNN+CR) under contrast [M, Table 2]. Masked CapsNet detects
  better than an unmasked CapsNet [M, Fig. 3, curves only], and the
  class-conditional information adds robustness [A].
  Undetected attacks often look like the target class [A].

**Generation and data augmentation.** HitNet and TextCaps (Jayasundara et al.,
2019) perturb instantiation parameters and decode them into new labelled
samples [A; TextCaps retrains the decoder on sharpened targets because
reconstructions were poor with 200 samples per class, M qualitative, Fig. 5].

**Reconstruction as the main objective.** Stacked Capsule Autoencoders
(Kosiorek et al., 2019), Flow Capsules (Sabour et al., 2021), sparse
unsupervised capsules (Rawlinson et al., 2018) and Masked Capsule Autoencoders
(Everett et al., 2024) use reconstruction as the training signal itself; §4
describes them.

### 3.3 Architectures that drop the decoder, or find it does not matter

**No decoder, no reason given.**
- Matrix capsules with EM routing (Hinton, Sabour & Frosst, 2018): spread loss
  only, with the margin raised from 0.2 to 0.9 to avoid dead capsules [M,
  §4.1]. Read on a course mirror; OpenReview blocked automated access.
- Inverted dot-product attention routing (Tsai et al., 2020): cross-entropy, no
  reconstruction.
- Self-routing capsule networks (Hahn et al., 2019): no decoder in the main
  paper; the supplement was not read.

**No decoder, with a reason.**
- Byerly et al. (2021), "No routing needed between capsules". The decoder adds
  2.1M parameters [A]. MNIST mean accuracy [M, Table 6]:
  - cross-entropy without reconstruction: 99.7741%;
  - cross-entropy with reconstruction: 99.7740%;
  - margin loss with reconstruction: 99.7820%.

  The authors report no statistically significant difference among the three
  [M].
- Paik et al. (2019). Sabour's reconstruction loss gave no meaningful
  improvement with ResNet backbones on CIFAR-10-type tasks [A, no numbers].
- Renzulli et al. (2022). The decoder is removed in the main experiments. With
  it, fewer parameters can be pruned and the entropy of the output capsules does
  not fall, because they must encode richer information [A; the Table C.7
  numbers could not be extracted].
- Katebi et al. (2018), galaxy morphology. The decoder is kept for
  classification and removed for the 37-output regression [M, no ablation].
- Optional only: Ribeiro et al. (2020) describe a 5-layer deconvolutional
  reconstruction regularizer as optional; which results use it is not stated
  [R].

**Component analyses.**
- Gu, Tresp and Hu (2021) compare class-conditional, unmasked and no
  reconstruction [M, Tables 2 and 4]. The affNIST column is Aff-CapsNet (no
  routing, shared transformation matrix); the MultiMNIST column is CapsNet with
  dynamic routing and unshared matrices. Both are test accuracy in %:

  | Decoder | affNIST test (%) | MultiMNIST test (%) |
  |---|---|---|
  | class-conditional | 93.55 ± 1.47 | 93.26 ± 0.24 |
  | unmasked | 95.09 ± 0.56 | 93.19 ± 0.30 |
  | none | 93.49 ± 0.46 | 90.17 ± 0.26 |

  [R] On MultiMNIST, removing reconstruction (90.17) costs about as much as
  removing routing (90.07) in the same table.
  Their reading [A]: reconstruction makes no difference to affine robustness;
  it helps with overlapping digits but need not be class-conditional; and both
  reconstruction and squashing transfer to ordinary CNNs, so the decoder is an
  auxiliary component, not a capsule property.
- Gu and Tresp (2020). Without routing, test reconstruction loss is lower
  [M, Fig. 5, curves only], and perturbation semantics survive [A].
- VideoCapsuleNet (Duarte et al., 2018), UCF-101 classification accuracy [M,
  Table 2]:

  | Losses | Accuracy |
  |---|---|
  | classification only | 62.0 |
  | classification + reconstruction | 72.2 |
  | classification + localization + reconstruction | 73.6 |
  | classification + localization (final model) | 79.0 |

  Reconstruction helps by about 10 points when no localization labels exist,
  but lowers accuracy when added to localization. The authors attribute this to
  capsules being forced to carry non-semantic RGB information [A]. The final
  model drops reconstruction.
- Rawlinson et al. (2018). Removing the label mask turns the network into a
  good autoencoder whose capsules lose their equivariant qualities [A,
  qualitative Fig. 2]. With a sparse mask, an SVM on affNIST capsule outputs
  scores 90.12% against 60.63% unmasked [M, Table 1].
- Nair et al. (2021). On MNIST, accuracy plateaued before reconstruction
  quality, which they read as reconstruction not helping classification much
  [A, no ablation]. On SVHN and CIFAR-10, reconstructions encode mostly
  intensity and colour [A].

**Instability.** No primary source was found that reports a reconstruction
decoder destabilizing optimization or causing class collapse. The nearest
reports are VideoCapsuleNet (reconstruction lowered accuracy alongside
localization), Rawlinson et al. (unmasked reconstruction degraded capsule
qualities) and SegCaps (the decoder is framed as a guard against collapse, the
opposite direction).

## 4. Question 2: kinds of decoders and auxiliary heads

### 4.1 Reconstruction decoders

| Kind | What it decodes | Examples |
|---|---|---|
| Dense, class-conditional | the true-class capsule (others masked), back to the input | Sabour 2017; HitNet; Efficient-CapsNet (masking not explicit in the text read); Qin 2020 |
| Dense, unmasked | all output capsules | "CNN+R" and "CapsNet All" controls in DARCCC, Qin 2020, Gu 2021; Rawlinson 2018 unmasked arm |
| Dense, sparse-masked | capsules ranked by routing coefficients, no labels | Rawlinson 2018 |
| Deconvolutional, class-independent | only the winning capsule vector, shared decoder for all classes | DeepCaps (binary cross-entropy loss) |
| Deconvolutional, class-conditional | masked capsules through 1 dense + 5 deconvolution layers | TextCaps (compares MSE, L1, DSSIM and BCE losses) |
| Masked-input reconstruction | positive-class capsules, input masked to the target region | SegCaps (3-layer 1x1 convolution) |
| Variational | sampled capsules (reparameterization), presence as KL to N(0, I) | Variational Capsules (Huang et al., 2018); B-Caps (RaviPrakash et al., 2020) |
| Generative from templates | part poses transform learned templates; image as a spatial Gaussian mixture | Stacked Capsule Autoencoders (part level) |
| Point-set | capsules plus a 2-D grid through an MLP to 3-D points, Chamfer loss | 3D Point Capsule Networks (Zhao et al., 2019) |

Measured effects:
- Variational Capsules: MNIST error 0.36% (encoder only) against 0.30% (with
  reconstruction) [M, §4.2]. CelebA attribute average 91.42% against 91.53%
  [M, Table 1; the text gives 91.36%]. The authors read this as reconstruction
  boosting attribute prediction [A].
- 3D Point Capsule Networks: Chamfer distance ×10³ 1.46, against 1.51 for
  AtlasNet [M, Table 3]. A linear SVM on capsules reaches 89.3% on ModelNet40
  [M, Table 4].
- No class-independent variational capsule decoder was found.
- Capsule GANs (CapsuleGAN, CapsGAN) put capsules only in the discriminator;
  the generator is a CNN. They are outside this review's definition of a
  capsule decoder.

### 4.2 Auxiliary heads whose target is not the input

| Target | Head | Example and evidence |
|---|---|---|
| Part poses | object capsules predict part poses through MLPs; part-pose likelihood | Stacked Capsule Autoencoders: unsupervised MNIST 98.7%, SVHN 55.33%, CIFAR-10 25.01% [M, Table 1] |
| Optical flow / next frame | implicit mask decoder; masks and poses define a flow that warps one frame into the next | Flow Capsules: IoU 0.95 on Geo against 0.88 for PSD [M, Table 1]. The authors chose flow to avoid encoding texture and background [A] |
| Canonical frame and pose equivariance | per-capsule decoders plus equivariance, invariance, canonical, localization and equilibrium losses | Canonical Capsules, ablation [M, Table 4]: removing equivariance raises the canonicalization error from 8.3 to 110.2; removing localization or equilibrium raises it above 90. Without these losses training collapses [A] |
| Segmentation mask | final capsule lengths as the mask | SegCaps (Dice 98.479% on LUNA16 [M, Table 1]) |
| Localization map | class capsule poses through transposed 3-D convolutions, weight 0.0002 | VideoCapsuleNet (table in §3.3) |
| Masked patches | capsule decoder predicts the 50% of patches removed, MSE on masked patches only; discarded before fine-tuning | Masked Capsule Autoencoders [M, Table 1]: Imagenette 73.1 to 82.1 with pretraining, CIFAR-10 91.9 to 92.8, MNIST 99.6 unchanged. Reconstructing all patches instead gives 45.1 on Imagenette [M, Table 3]. A capsule decoder beats ConvNeXtV2 and MLP decoders, 82.1 against 77.3 and 77.1 [M, Table 5] |
| Contrastive | loss on the capsule outputs of two augmented views | CoCa (Panwar & Patras, 2022): CIFAR-10 k-NN top-1 70.50% [M]; no head ablation |
| Equivariant pose prediction | predictor maps pose plus rotation to the other view's pose | CapsIE (Everett et al., 2024): retrieval error 0.21 against 0.29 (SIE) [M, Table 3]. Collapses without a variance regularizer [A] |
| Colourisation and inpainting | transposed-convolution decoder for pretext tasks | El-Shimy et al. (2025), polyps [M, Table 1]: MCC 0.22 (contrastive pretraining), 0.25 (ImageNet), 0.00 (colourisation) |
| Part labels | label of each capsule's decoded patch | 3D Point Capsule Networks (capsule-part network) |

## 5. Question 3: DNA, RNA and genomics

### 5.1 Capsule models on nucleic-acid sequences

Of 16 capsule papers checked (14 read in full or in part), **one** has a
reconstruction decoder. None has any other auxiliary head on the capsules.

**Decoder, verified in the paper.** CAP-m7G (Xie et al., 2025), RNA m7G sites.
The RNA becomes a 64x64 frequency chaos-game image. The longest capsule feeds a
reconstruction layer that regenerates that image, with margin loss plus pixel
MSE [M, §2.4; no weight found in the main text]. Ablation on the independent
test set [M, §3.3, Fig. 3]:

| Variant | Accuracy | MCC |
|---|---|---|
| full model | 96.63% | 0.9330 |
| without reconstruction | 90.56% | 0.8183 |

The authors read this as the reconstruction refining feature representations
[A]. [R] The ablation is measured on the same independent set that reports the
headline result, with no repeats or seeds reported.

**Code and paper disagree: i6mA-Caps has no decoder.** i6mA-Caps (Rehman et al.,
2022), DNA 6mA sites. A first pass could not open the paper and found a decoder
in the public code: dense layers 256, 128 and 164 back to the 41x4 one-hot
input, loss weights 1 and 0.392. The full text was obtained afterwards through
the publisher's open-access PDF and **describes no decoder** [M]: three
convolutions feed PrimaryCaps (50 channels, 8-D capsules, kernel 10, stride 2,
500 capsules) and then two 10-D DigitCaps with 5 routing iterations, whose
output goes to dense layers of 256 and 128 and a sigmoid. The loss is the
separate margin loss alone (Eq. 2, m+ 0.9, m- 0.1, lambda 0.5). Its only
interpretability artifact is a t-SNE plot of the learnt features (Fig. 3); there
is no motif analysis. The published model therefore has no decoder, and the
decoder in the repository is an unreported difference between the code and the
paper. This supersedes the earlier reading of this paper (R-874).

**Decoder explicitly removed.** circRB (Wang & Lei, 2021), circRNA-RBP binding
sites. The authors removed the reconstruction network and added max pooling [M,
methods]; the removal is not measured.

**No decoder (margin or cross-entropy loss only).**
- Promoters: CapsProm (Moraes et al., 2022); Depicter (Zhu et al., 2021).
- 4mC: Hyb4mC (Liang et al., 2022).
- Enhancers: CapsEnhancer (Yao et al., 2024; supplement not read).
- Chromatin loops: CapsNetYY1 (Zhang et al., 2023).
- TF binding: DNABERT-Cap (Ghosh et al., 2023), a DNABERT encoder pretrained by
  masked language modelling under a capsule layer; the capsule part has no head
  of its own.
- RNA Ψ: PseUdeep (Zhuang et al., 2021).
- Plant 6mA: HD-6mAPred (Li et al., 2025), and the BIOCELL 2022 ensemble.
- Protein PTM sites (adjacent): Wang, Liang & Xu (2019).

**Not verified (abstract or code only).**
- iPromoter-CLA (Zhang et al., 2022): the abstract mentions no decoder; the
  full text and loss are unknown.
- PSAC-6mA (Zhou et al., 2024): no decoder terms in its code.
- CapsBAM-ac4C (Shi et al., 2026): the code returns margin loss only, with the
  reconstruction calls commented out.
- Multi-Scale Capsule Network (Zhang et al., 2021).

### 5.2 Auxiliary and self-supervised objectives in DNA sequence models

These are not capsule models. Each objective is listed with whether the paper
measures its effect on a downstream classification task.

| Objective | Model | Effect measured on classification? |
|---|---|---|
| Masked k-mer spans | DNABERT (Ji et al., 2021) | Yes, promoters. Pretraining lowers fine-tuning loss on Prom-300 and Prom-core [M, curves, Fig. 6d]. Without pretraining, the models get stuck in local minima or are untrainable [A] |
| Masked 6-mers | Nucleotide Transformer (Dalla-Torre et al., 2025) | Against BPNet trained from scratch on 18 tasks, 3 of them promoters: fine-tuned NT matches BPNet on 6 and surpasses it on 12 [M, Fig. 2]; BPNet averages MCC 0.665 to 0.683 [M] |
| Masked nucleotide | GPN (Benegas et al., 2023) | No; used for variant-effect prediction |
| Next nucleotide | HyenaDNA (Nguyen et al., 2023) | Yes [M, Tables A.4 and A.6]: human non-TATA promoters 93.3 from scratch, 96.6 pretrained; NT promoter F1 96.1 to 96.5 (all). The authors note the benchmarks are near saturation [A] |
| Next token, prokaryotic genomes | Evo (Nguyen et al., 2024) | Promoter activity regression, not classification: zero-shot Spearman 0.43, against 0.44 for a CNN on one-hot input [M, Fig. 2F] |
| Replaced-token detection + motif prediction (769 PWM labels) | MoDNA (An et al., 2024) | Yes, EPDnew core promoters [M, Table 2]: without the motif objective accuracy 0.857, MCC 0.714; with it 0.862 and 0.725. No repeats or intervals seen [R] |
| Base-resolution profile + total count | BPNet (Avsec et al., 2021) | Yes: a binary peak classifier is outperformed when it is also trained to predict profiles [M, Extended Data Fig. 4a, PR curves only] and yields more accurate motif instances [M, ED Fig. 4c,d] |
| TSS position (bp-resolution initiation signal) | Puffin (Dudnyk et al., 2024) | Main objective, not auxiliary; no classification ablation found |
| Multitask chromatin / coverage tracks | DeepSEA (2015), Basenji (2018), Enformer (2021) | No single-task ablation found in the main text. DeepSEA's authors say multitask training shares predictive strength [A] |
| Sequence autoencoder | SPREAD (Zhou et al., 2022), seq2seq LSTM on promoters | No clean ablation: compared with an external tool, not with the same classifiers without autoencoder features [R]. The authors call the autoencoder key [A] |
| Pretraining vs none, three architectures | Karpinsky et al. (2026, preprint) | Yes, promoter mean MCC [M, Tables 10, 14]: DNABERT-2 77.37 pretrained, 54.29 without; U-Net 81.70 and 81.46; ConvNova 74.33 and 75.11 |

Three further sources were read at abstract level only and are **not verified**
in their full text:
- Tang et al. (2025, Genome Biology): probing pretrained DNA language models
  gives no substantial advantage over one-hot supervised models [A].
- DART-Eval (Patel et al., 2024): language models give no compelling gain over
  baselines for most regulatory tasks [A].
- Mupparapu et al. (2025): self-pretraining on the task's own unlabeled data
  matches or beats training from scratch [A].

### 5.3 Second pass (2026-12-15): the decoder trained after training, and DNA latents

A second verification pass asked two further questions that the first pass left
open. Its sources are listed in §7 under "Second pass".

**A decoder trained on a frozen encoder, only to interpret it.** No capsule
paper does this. In the four capsule papers that read capsule dimensions through
a decoder, the decoder is part of the training objective: Lenssen et al. (2018)
§6.2 state the networks were trained with the reconstruction loss and report
pose error with and without it; Byerly et al. (2021) §4.6 retrain a separate
network to obtain a decoder; Gu et al. (2021) §3.3 keep the 0.0005-weighted loss
in every variant and perturb only afterwards; Nair et al. (2021) §2.3 train both
halves with a two-part loss [all M, from the methods text]. The construction is
standard outside capsules and is stated explicitly: Dosovitskiy and Brox (2016)
write that, unlike an autoencoder, the encoder stays fixed and only the decoder
is optimized; Alain and Bengio (2016) block the gradient from their probes into
the model; Bricken et al. (2023) and Cunningham et al. (2023) train sparse
autoencoders on cached activations of a fixed model.

**The same construction in genomics, read by annotation rather than by sequence.**
Decode-gLM (Maiwald et al., 2025, bioRxiv, posted 2025-11-03) trains sparse
autoencoders on Nucleotide Transformer activations and reads the resulting
features against more than 60 functional annotations, steering a prediction
toward the A1408G aminoglycoside-resistance mutation in 16S rRNA, and confirming
through "probing a randomly initialised model" that the features were learned in
pretraining [all M per the abstract]. This is the probing construction of
Dosovitskiy and Brox applied to a genomic model, and its randomized-model check
is the control XD1 calls C1. It is **not** a latent read by decoding into bases:
the features are matched to annotations, and the only decoder in the paper is
the SAE's own decoder matrix, on whose weights a second-level SAE is trained.
The paper was found by the systematic screening of R-959 and reported in R-972;
it was verified from the Europe PMC record of its abstract only, so the layers,
dictionary size, loss and the exact form of the random-model control are
unchecked here, and nothing is claimed about the parts of the paper not read.

**What that literature says the construction cannot support.**
- The decoder supplies a prior. Dosovitskiy and Brox report that AlexNet
  features carry no colour, yet their reconstructions are coloured and the
  colour is sometimes wrong [M].
- What a probe extracts need not be what the model uses; Belinkov (2022) §4.3
  reports the literature divided on this, and §4.1 that even random
  representations allow significant decoding [M].
- A sufficiently expressive probe learns the task on top of any representation.
  Hewitt and Liang (2019) measure this as selectivity against a random-output
  control task: an MLP probe reaches 97.3 accuracy on POS tagging at 4.5
  selectivity, where a linear probe reaches 26.0 [M].
- A read-out can be insensitive to the model's weights. Adebayo et al. (2018)
  find Guided Backprop and Guided GradCAM visually unchanged under weight
  randomization [M].
- The decoder's own training can create structure the model does not have.
  Bricken et al. (2023) attribute an "ultralow density cluster" to the
  autoencoder's training rather than the transformer, and report that their
  randomized-weight control scored *higher* on automated interpretability than
  the real model [M] - their randomization control failed for that metric.
- Legibility is a property of the decoder's input geometry. Gu et al. (2021)
  §3.3 needed a perturbation range about 40 times wider for a ConvNet than for
  CapsNet to see any change, and attribute the capsule's readable perturbations
  to masking and squashing rather than routing [M for the range, A for the
  attribution]. Byerly et al. (2021) §4.6 report that with 64 to 160-dimensional
  capsules the changes are "very subtle", and retrained with 8-dimensional
  capsules to make the reading legible [M].
- Artifacts get selected on their outcome: Lenssen et al. (2018) state they
  chose visually correct reconstructions for display, with no rate reported [M].

**Decoding a latent into DNA.** Where a model emits DNA, the standard
parameterization is a per-position softmax over the four bases, discretized by
argmax: Killoran et al. (2017) Appendix B.1, the GAN of Taskiran et al. (2024),
and Linder et al. (2020), who pass gradients through the discrete step with a
straight-through estimator. regLM (Lal et al., 2024) is autoregressive with
cross-entropy over tokens. None of these uses the sigmoid-plus-squared-error
output of the seminal CapsNet decoder [M].

**No genomics paper reads a latent dimension the way Sabour et al. read capsule
dimensions.** The second pass searched for latent traversal, latent
interpolation, disentangled representations and interpretable latent dimensions
in regulatory genomics and found no paper that perturbs one dimension and reads
the decoded sequence as an explanation. The nearest work: Killoran et al. (2017)
Fig. 3 shows latent interpolation qualitatively, with no motif statistics;
ExpressionGAN (Zrimec et al., 2022) optimizes within the latent space and maps
it with t-SNE, which is optimization rather than per-dimension reading; BindVAE
(Genome Biology 2022) does read each of its 100 latent dimensions, but as a
distribution over k-mers taken from the decoder's weights, scoring the top 200
10-mers into a MEME PWM, not as a decoded sequence. BindVAE's validation against
HT-SELEX maps 122 dimensions to TFs against 99 for HOMER, and its per-TF
ChIP-seq precision runs from 0.11 to 0.51 [M].

**How sequence-space readings are validated against motifs.** The practice in
the papers read: TF-MoDISco on attribution scores to discover patterns, then
Tomtom against a database for the match, and FIMO or Cluster-Buster to scan.
Reported statistics vary and are often absent: Tomtom's own paper (Gupta et al.,
2007) defines an E-value by Bonferroni over the database and no q-value, and
Taskiran et al. (2024) use Tomtom without stating a threshold; Zrimec et al.
(2022) scan with FIMO at q < 0.05; Taskiran et al. call a Cluster-Buster hit
significant above the mean plus one standard deviation of hits in random
sequences; regLM uses label shuffling and 100 random sequences [all M]. For
bacterial sigma-70 specifically, Wang et al. (2020) score a PSSM in fixed
windows (-10 searched 1 to 23 bp and -35 at 25 to 45 bp upstream) and report the
spacing concentrated at 16 to 18 bp [M].

**Further criticism of reading model output as biology.** Beyond Majdandzic et
al. (2023), already in `specs/explainability_protocol_v2.md`: Reynolds and Pan
(2025) benchmark attribution recall, precision against decoy features and
stability across 10 independently trained models, reporting a median relative
standard deviation of about 0.4 to 0.5 [M]; and a 2026 position paper
(arXiv 2606.07607, abstract only, **not verified**) reports that different
interpretability methods give contradictory explanations for the same
predictions and often fail to localize known motifs.

## 6. Architecture table

Abbreviations: cc = class-conditional (masked to one class); ci =
class-independent.

| Model | Decoder or head | Role | Evidence | Reference |
|---|---|---|---|---|
| CapsNet | dense 512-1024, cc, weight 0.0005 | regularizer, interpretation, MultiMNIST segmentation | M: MNIST error 0.35 to 0.25 (3 iterations), Table 1 | Sabour et al. 2017 |
| EM-routing capsules | none (spread loss) | - | M: smallNORB 1.8% without any decoder | Hinton et al. 2018 |
| CapsNet on CIFAR-10 | dense, cc, scale varied | regularizer | M: 69.21 vs 70.34% by scale; A: blurry reconstructions | Xi et al. 2017 |
| DeepCaps | deconvolutional, ci, BCE | regularizer, consistent dimension semantics | A only; no ablation found | Rajasegaran et al. 2019 |
| Efficient-CapsNet | dense 512-1024, weight 0.392 | regularizer | M: decoder lowers the error of both the CNN and Base-CapsNet (Tables 2, 4) | Mazzia et al. 2021 |
| HitNet | dense 512-1024, cc, weight 0.392 | regularizer, prototypes, data generation | M: 0.30% MNIST with decoder-generated data | Deliège et al. 2018 |
| TextCaps | 1 dense + 5 deconvolution, cc | data generation | M qualitative; loss comparison | Jayasundara et al. 2019 |
| SegCaps | 1x1 conv, masked-input reconstruction | regularizer against collapse | M: Dice 88.58 vs 88.92, within 1 SD | LaLonde & Bagci 2018; LaLonde et al. 2021 |
| VideoCapsuleNet | transposed 3-D conv localization; optional video reconstruction | localization; reconstruction dropped | M: 79.0% without vs 73.6% with reconstruction | Duarte et al. 2018 |
| DARCCC | dense, cc | adversarial detection | M: threshold on reconstruction distance | Frosst et al. 2018 |
| Class-conditional reconstruction detector | dense, cc | adversarial and OOD detection | M: undetected CW attacks 2/19% (CapsNet) vs 47/63% (unmasked CNN), Table 1 | Qin et al. 2020 |
| Aff-CapsNet component study | cc, unmasked, none | ablation | M: none 90.17 vs cc 93.26 on MultiMNIST; no gain on affNIST | Gu, Tresp & Hu 2021 |
| No-routing capsules | none in main model | - | M: 99.7741 vs 99.7740% with reconstruction, not significant | Byerly et al. 2021 |
| Inverted dot-product routing | none | - | no reason given | Tsai et al. 2020 |
| Self-routing capsules | none (main paper) | - | no reason given | Hahn et al. 2019 |
| Variational Bayes routing | optional 5-layer deconvolution | optional regularizer | not ablated | Ribeiro et al. 2020 |
| Pruned capsules | removed | entropy and pruning | A; numbers not extracted | Renzulli et al. 2022 |
| ParseCaps | dense, weight λ | regularizer | M: 98.32 to 99.38% by λ, single runs | Geng et al. 2024 |
| Sparse unsupervised capsules | dense, sparse mask, no labels | unsupervised representation | M: affNIST SVM 90.12 vs 60.63% unmasked | Rawlinson et al. 2018 |
| Variational Capsules | VAE-style, class/attribute-masked | generation, attributes | M: MNIST 0.36 to 0.30% | Huang et al. 2018 |
| B-Caps | capsule VAE, dense decoder | generation | M: MSE/SSIM vs VAE | RaviPrakash et al. 2020 |
| Stacked Capsule Autoencoders | template decoder; part-pose head | unsupervised objective | M: MNIST 98.7% unsupervised | Kosiorek et al. 2019 |
| Flow Capsules | implicit mask decoder, flow target | unsupervised parts | M: IoU 0.95 vs 0.88 | Sabour et al. 2021 |
| Canonical Capsules | per-capsule decoders + pose losses | canonicalization | M: Table 4 ablation | Sun et al. 2021 |
| 3D Point Capsule Networks | point-set decoder, ci; part-label head | unsupervised 3-D | M: Chamfer 1.46 | Zhao et al. 2019 |
| Masked Capsule Autoencoders | capsule decoder on masked patches, discarded | pretraining | M: Imagenette 73.1 to 82.1 | Everett et al. 2024 |
| CoCa | contrastive head | self-supervised | M: 70.50% k-NN; no head ablation | Panwar & Patras 2022 |
| CapsIE | pose predictor + invariance head | self-supervised | M: retrieval error 0.21 | Everett et al. 2024b |
| Polyp capsule SSL | transposed-conv decoder (colourisation, inpainting) | pretraining | M: MCC 0.00 to 0.22 by pretext | El-Shimy et al. 2025 |
| CAP-m7G (RNA) | reconstruction of the chaos-game image | regularizer | M: MCC 0.818 without vs 0.933 with, test set | Xie et al. 2025 |
| i6mA-Caps (DNA) | none in the paper (margin loss, dense classifier head); a decoder exists only in the public code | - | M: paper read in full, no decoder | Rehman et al. 2022 |
| circRB (RNA) | removed | - | stated, not measured | Wang & Lei 2021 |
| CapsProm, Depicter, Hyb4mC, CapsEnhancer, CapsNetYY1, DNABERT-Cap, PseUdeep, HD-6mAPred | none | - | margin or cross-entropy only | §5.1 |
| iPromoter-CLA | unknown | - | abstract only, not verified | Zhang et al. 2022 |

## 7. Sources

Status: **full** = decoder, loss and ablation passages read in the full text;
**partial** = only the named sections read; **abstract** = abstract only, not
verified; **code** = public code read, paper not.

### Capsule networks (general)

| Reference | Link | Status |
|---|---|---|
| Sabour, Frosst & Hinton (2017). Dynamic routing between capsules. NeurIPS 30 | <https://arxiv.org/abs/1710.09829> | full |
| Hinton, Sabour & Frosst (2018). Matrix capsules with EM routing. ICLR | <https://openreview.net/forum?id=HJWLfGWRb> | full, via a course mirror (OpenReview blocked) |
| Xi, Bing & Jin (2017). Capsule network performance on complex data | <https://arxiv.org/abs/1712.03480> | full |
| Rajasegaran et al. (2019). DeepCaps. CVPR | <https://arxiv.org/abs/1904.09546> | full (arXiv; CVF page blocked) |
| Mazzia, Salvetti & Chiaberge (2021). Efficient-CapsNet. Sci Rep 11 | <https://doi.org/10.1038/s41598-021-93977-0>; <https://arxiv.org/abs/2101.12491> | full (arXiv; publisher page needed login) |
| Deliège, Cioppa & Van Droogenbroeck (2018). HitNet | <https://arxiv.org/abs/1806.06519> | full |
| Jayasundara et al. (2019). TextCaps. WACV | <https://arxiv.org/abs/1904.08095> | full |
| LaLonde & Bagci (2018). Capsules for object segmentation | <https://arxiv.org/abs/1804.04241> | full |
| LaLonde et al. (2021). Capsules for biomedical image segmentation. Med Image Anal 68:101889 | <https://arxiv.org/abs/2004.04736> | partial (§5.3, Tables 12-13) |
| Duarte, Rawat & Shah (2018). VideoCapsuleNet. NeurIPS | <https://arxiv.org/abs/1805.08162> | full |
| Jiménez-Sánchez, Albarqouni & Mateus (2018). Capsule networks against medical imaging data challenges | <https://arxiv.org/abs/1807.07559> | partial (decoder description, discussion) |
| Lenssen, Fey & Libuschewski (2018). Group equivariant capsule networks. NeurIPS | <https://arxiv.org/abs/1806.05086> | partial (reconstruction section) |
| Geng, Wang & Xu (2024). ParseCaps | <https://arxiv.org/abs/2411.01564> | partial (Supplement A, Table 11) |
| Frosst, Sabour & Hinton (2018). DARCCC | <https://arxiv.org/abs/1811.06969> | full |
| Qin et al. (2020). Detecting and diagnosing adversarial images with class-conditional capsule reconstructions. ICLR | <https://arxiv.org/abs/1907.02957> | full |
| Gu, Tresp & Hu (2021). Capsule network is not more robust than convolutional network. CVPR | <https://arxiv.org/abs/2103.15459> | full |
| Gu & Tresp (2020). Improving the robustness of capsule networks to image affine transformations. CVPR | <https://arxiv.org/abs/1911.07968> | partial (reconstruction section; DOI from a search index, not opened) |
| Rawlinson, Ahmed & Kowadlo (2018). Sparse unsupervised capsules generalize better | <https://arxiv.org/abs/1804.06094> | full |
| Nair, Doshi & Keselj (2021). Pushing the limits of capsule networks | <https://arxiv.org/abs/2103.08074> | partial (§4.2) |
| Byerly, Kalganova & Dear (2021). No routing needed between capsules | <https://arxiv.org/abs/2001.09136> | full (arXiv v6; journal version not checked) |
| Tsai et al. (2020). Capsules with inverted dot-product attention routing. ICLR | <https://arxiv.org/abs/2002.04764> | full |
| Hahn, Pyeon & Kim (2019). Self-routing capsule networks. NeurIPS 32 | <https://papers.nips.cc/paper/2019/file/e46bc064f8e92ac2c404b9871b2a4ef2-Paper.pdf> | partial (main paper; supplement not read) |
| Ribeiro, Leontidis & Kollias (2020). Capsule routing via variational Bayes. AAAI | <https://arxiv.org/abs/1905.11455> | full |
| Paik, Kwak & Kim (2019). Capsule networks need an improved routing algorithm. ACML | <https://arxiv.org/abs/1907.13327> | partial (§4.2) |
| Renzulli, Tartaglione & Grangetto (2022). Capsule networks do not need to model everything | <https://arxiv.org/abs/2204.01298> | partial (Appendix C.2 text) |
| Katebi et al. (2018). Galaxy morphology prediction using capsule networks | <https://arxiv.org/abs/1809.08377> | partial (§3, §5) |
| Kosiorek, Sabour, Teh & Hinton (2019). Stacked capsule autoencoders. NeurIPS | <https://arxiv.org/abs/1906.06818> | full (Table 2 numbers not aligned) |
| Sabour et al. (2021). Unsupervised part representation by flow capsules. CVPR | <https://arxiv.org/abs/2011.13920> | full |
| Huang et al. (2018). Variational capsules for image analysis and synthesis | <https://arxiv.org/abs/1807.04099> | full |
| RaviPrakash et al. (2020). Variational capsule encoder | <https://arxiv.org/abs/2010.09102> | full (Table I values not extracted) |
| Zhao, Birdal, Deng & Tombari (2019). 3D point capsule networks. CVPR | <https://arxiv.org/abs/1812.10775> | full |
| Sun et al. (2021). Canonical capsules. NeurIPS | <https://arxiv.org/abs/2012.04718> | full |
| Everett, Zhong & Leontidis (2024). Masked capsule autoencoders | <https://arxiv.org/abs/2403.04724> | full (v2) |
| Panwar & Patras (2022). Capsule network based contrastive learning of unsupervised visual representations | <https://arxiv.org/abs/2209.11276> | full |
| Everett, Durrant, Zhong & Leontidis (2024b). Capsule network projectors are equivariant and invariant learners | <https://arxiv.org/abs/2405.14386> | full (v4) |
| El-Shimy et al. (2025). Self-supervised learning for pre-training capsule networks | <https://arxiv.org/abs/2502.04748> | full |
| Jaiswal et al. (2018). CapsuleGAN | <https://arxiv.org/abs/1802.06167> | full (excluded: CNN generator) |
| Saqur & Vivona (2018). CapsGAN | <https://arxiv.org/abs/1806.03968> | full (excluded: CNN generator) |

### Capsule networks on sequences

| Reference | Link | Status |
|---|---|---|
| Xie et al. (2025). CAP-m7G. Comput Struct Biotechnol J | <https://doi.org/10.1016/j.csbj.2025.02.029> | full (PMC11919597) |
| Rehman, Tayara, Zou & Chong (2022). i6mA-Caps. Bioinformatics 38(16):3885 | <https://doi.org/10.1093/bioinformatics/btac434> | full (open-access PDF) + code (<https://github.com/Rehman1995/i6mA-Caps>) |
| Zhang, Zhao, Wei & Zheng (2022). iPromoter-CLA. Comput Methods Programs Biomed 226:107087 | <https://doi.org/10.1016/j.cmpb.2022.107087> | abstract |
| Moraes, Silva, Luz & Moreira (2022). CapsProm. Comput Biol Med | <https://doi.org/10.1016/j.compbiomed.2022.105627>; <https://arxiv.org/abs/2112.03710> | full (preprint) |
| Zhu et al. (2021). Depicter. Brief Bioinform 22(4):bbaa299 | <https://doi.org/10.1093/bib/bbaa299> | full |
| Liang et al. (2022). Hyb4mC. BMC Bioinformatics 23:258 | <https://doi.org/10.1186/s12859-022-04789-6> | full |
| Yao et al. (2024). CapsEnhancer. J Chem Inf Model 64(14):5725 | <https://doi.org/10.1021/acs.jcim.4c00546> | full (supplement not read) |
| Zhang, Li, Zhao & Zheng (2023). CapsNetYY1. BMC Genomics | <https://doi.org/10.1186/s12864-023-09217-4> | full |
| Wang & Lei (2021). circRB. BMC Bioinformatics | <https://doi.org/10.1186/s12859-020-03942-3> | full |
| Ghosh, Santoni, Saha & Felici (2023). DNABERT-Cap | <https://arxiv.org/abs/2310.15202> | full (v2; journal version not opened) |
| Zhuang et al. (2021). PseUdeep. Front Genet | <https://doi.org/10.3389/fgene.2021.773882> | full |
| Li et al. (2025). HD-6mAPred. PeerJ | <https://doi.org/10.7717/peerj.19463> | full |
| Tissue-specific 6mA prediction with a multi-input hybrid network (2022). BIOCELL 46(4) | <https://doi.org/10.32604/biocell.2022.016655> | partial (keyword search of the HTML) |
| Zhou et al. (2024). PSAC-6mA. Comput Biol Med | <https://doi.org/10.1016/j.compbiomed.2024.108129> | abstract + code keyword search |
| Shi et al. (2026). CapsBAM-ac4C. J Chem Inf Model | <https://doi.org/10.1021/acs.jcim.6c00070> | abstract + code |
| Zhang, Yu, Han, Nandi & Huang (2021). Multi-scale capsule network. IEEE/ACM TCBB | <https://doi.org/10.1109/tcbb.2020.3025579> | abstract |
| Wang, Liang & Xu (2019). Capsule network for protein PTM site prediction. Bioinformatics | <https://doi.org/10.1093/bioinformatics/bty977> | full (methods) |

### DNA sequence models and auxiliary objectives

| Reference | Link | Status |
|---|---|---|
| Ji, Zhou, Liu & Davuluri (2021). DNABERT. Bioinformatics | <https://doi.org/10.1093/bioinformatics/btab083> | full |
| Dalla-Torre et al. (2025). Nucleotide Transformer. Nat Methods | <https://doi.org/10.1038/s41592-024-02523-z> | full |
| Benegas, Batra & Song (2023). GPN. PNAS | <https://doi.org/10.1073/pnas.2311219120> | full |
| Nguyen et al. (2023). HyenaDNA. NeurIPS | <https://arxiv.org/abs/2306.15794> | full (v2) |
| Nguyen et al. (2024). Evo. Science | <https://doi.org/10.1126/science.ado9336> | full |
| Dudnyk, Cai, Shi, Xu & Zhou (2024). Puffin. Science | <https://doi.org/10.1126/science.adj0116> | partial (keyword search of the full text) |
| Avsec et al. (2021). BPNet. Nat Genet | <https://doi.org/10.1038/s41588-021-00782-6> | full |
| Zhou & Troyanskaya (2015). DeepSEA. Nat Methods | <https://doi.org/10.1038/nmeth.3547> | partial (keyword search) |
| Kelley et al. (2018). Basenji. Genome Res | <https://doi.org/10.1101/gr.227819.117> | partial (keyword search) |
| Avsec et al. (2021). Enformer. Nat Methods | <https://doi.org/10.1038/s41592-021-01252-x> | partial (keyword search) |
| An et al. (2024). MoDNA. BioMedInformatics 4(2):85 | <https://doi.org/10.3390/biomedinformatics4020085> | full (Table 4 values not extracted) |
| Karpinsky, Mozziconacci & Delcey (2026). DNA language models: an assessment of pre-training for fine-tuning tasks (preprint) | <https://arxiv.org/abs/2606.30140> | partial (§5) |
| Zhou, Zheng & Jia (2022). SPREAD. Math Biosci Eng 19(12):13294 | <https://doi.org/10.3934/mbe.2022622> | full |
| Tang, Somia, Yu & Koo (2025). Genome Biol 26 | <https://doi.org/10.1186/s13059-025-03674-8> | abstract |
| Patel et al. (2024). DART-Eval | <https://arxiv.org/abs/2412.05430> | abstract |
| Mupparapu, Krishnamurthy & Puduppully (2025). Task-specific self-pretraining | <https://arxiv.org/abs/2506.17766> | abstract |
| Agarwal, Reddy & Anand (2019). Unsupervised representation learning of DNA sequences | <https://arxiv.org/abs/1906.03087> | abstract |
| Linder, Bogard, Rosenberg & Seelig (2020). Deep exploration networks. Cell Syst | <https://doi.org/10.1016/j.cels.2020.05.007> | abstract |

### Second pass (2026-12-15)

| Reference | Link | Status |
|---|---|---|
| Mahendran & Vedaldi (2015). Understanding deep image representations by inverting them. CVPR | <https://arxiv.org/abs/1412.0035> | full (ar5iv; proceedings version not opened) |
| Dosovitskiy & Brox (2016). Inverting visual representations with convolutional networks. CVPR | <https://arxiv.org/abs/1506.02753> | partial (ar5iv, about 100k of 119k characters) |
| Alain & Bengio (2016). Understanding intermediate layers using linear classifier probes | <https://arxiv.org/abs/1610.01644> | full (ar5iv) |
| Hewitt & Liang (2019). Designing and interpreting probes with control tasks. EMNLP | <https://arxiv.org/abs/1909.03368> | full (ar5iv) |
| Belinkov (2022). Probing classifiers: promises, shortcomings, and advances. Computational Linguistics 48(1):207-219 | <https://arxiv.org/abs/2102.12452> | full (arXiv version; the publisher page returned 403 and the DOI is **not verified**) |
| Bricken et al. (2023). Towards monosemanticity | <https://transformer-circuits.pub/2023/monosemantic-features/index.html> | full |
| Cunningham et al. (2023). Sparse autoencoders find highly interpretable features in language models. ICLR 2024 | <https://arxiv.org/abs/2309.08600> | full (ar5iv) |
| Maiwald, Jedryszek, Draye, Schölkopf, Morris & Crook (2025). Decode-gLM: tools to interpret, audit, and steer genomic language models. bioRxiv | <https://doi.org/10.1101/2025.10.31.685860> | abstract only (Europe PMC record; bioRxiv rate-limited) |
| Killoran et al. (2017). Generating and designing DNA with deep generative models | <https://arxiv.org/abs/1712.06148> | full (ar5iv) |
| Wang et al. (2020). Synthetic promoter design in *E. coli*. Nucleic Acids Res 48(12):6403 | <https://doi.org/10.1093/nar/gkaa325> | full (PMC7337522; supplementary figures not opened, so the generator's output parameterization is **not verified**) |
| Zrimec et al. (2022). Controlling gene expression with deep generative design of regulatory DNA. Nat Commun 13:5099 | <https://doi.org/10.1038/s41467-022-32818-8> | partial (PMC9427793; Methods truncated) |
| Linder et al. (2020). Deep exploration networks. Cell Syst 11(1):49 | <https://doi.org/10.1016/j.cels.2020.05.007> | full (PMC8694568, first ~100k characters) |
| Taskiran et al. (2024). Cell-type-directed design of synthetic enhancers. Nature 626:212 | <https://doi.org/10.1038/s41586-023-06936-2> | full (PMC10830415, first ~100k characters) |
| Lal et al. (2024). regLM. Genome Res 34(9):1411 | <https://doi.org/10.1101/gr.279142.124> | full (bioRxiv preprint version) |
| BindVAE (2022). Genome Biol | <https://doi.org/10.1186/s13059-022-02723-w> | partial (PMC9380350; Methods truncated) |
| Gupta et al. (2007). Quantifying similarity between motifs (Tomtom). Genome Biol 8:R24 | <https://doi.org/10.1186/gb-2007-8-2-r24> | full (PMC1852410) |
| Shrikumar et al. (2018). TF-MoDISco | <https://arxiv.org/abs/1811.00416> | full |
| Majdandzic, Rajesh & Koo (2023). Correcting gradient-based interpretations for genomics. Genome Biol 24:109 | <https://doi.org/10.1186/s13059-023-02956-3> | full (bioRxiv v2; the journal version is **not verified**) |
| Reynolds & Pan (2025). Benchmarking interpretability of deep learning for predictive genomics. PLOS Comput Biol 21(12):e1013784 | <https://doi.org/10.1371/journal.pcbi.1013784> | partial (PMC12680242) |
| Position paper on anecdotal evaluation of interpretability in genomic models (2026) | <https://arxiv.org/abs/2606.07607> | abstract only, **not verified** |
| Novakovsky et al. (2023). Obtaining genetics insights from deep learning via explainable AI. Nat Rev Genet 24:125 | <https://doi.org/10.1038/s41576-022-00532-2> | abstract only, **not verified** (paywalled) |

## 8. Searches

- Web: capsule reconstruction loss ablation; "without reconstruction" decoder
  removed accuracy; EM routing spread loss decoder; self-routing capsule
  networks; SegCaps reconstruction ablation; Gu and Tresp affine robustness;
  Nair et al.; capsule variational autoencoder; capsule contrastive learning;
  capsule GAN generator; TextCaps decoder perturbation; iPromoter-CLA; capsule
  network DNA 6mA, 4mC, enhancer, promoter; capsule TF binding; capsule splice
  site and RNA modification; capsule reconstruction decoder DNA; promoter VAE
  design; promoter auxiliary task, multi-task ablation, TSS; MoDNA; DNA language
  model evaluation; autoencoder pretraining for promoter classification.
- Europe PMC: the query in §1.
- GitHub: repositories of iPromoter-CLA (none found), i6mA-Caps, PSAC-6mA,
  CapsBAM-ac4C, CAP-m7G, CapsNetYY1 and Hyb4mC.

## 9. Limitations

- Only arXiv versions were read for papers whose publisher pages were blocked;
  camera-ready numbers may differ.
- Tables were checked against the rendered arXiv PDF only for the four papers
  named in §1. Other numbers come from the text of the PDFs or HTML pages.
- Europe PMC returned 278 hits; 100 titles were screened. Supplements were not
  read, and splice-site capsule models were not found.
- The searches of §8 required a decoding term in the title or abstract, and that
  requirement is now known to lose papers that use the construction. The
  systematic screening built from this review (R-959,
  `docs/literature_screening/latent_unit_decoding/search/search_log.md`, §2)
  measured it on 2026-12-15: a capsule string that also requires a decoding term
  returns 274 records against 1,914 without it, and the 274 contain neither
  Sabour et al. (2017) nor Lenssen et al. (2018), both of which read capsule
  dimensions through a decoder without saying so in the abstract. The negative
  findings of §3 and §5 therefore rest on searches with a known gap, which the
  screening is in the process of closing; its counts are not in yet.
- The review is narrative, not systematic: there was no protocol, no second
  screener and no risk-of-bias assessment.
- The second pass of 2026-12-15 (§5.3) read several sources only in part, as its
  source table records: the Methods of Zrimec et al. and BindVAE were truncated,
  Linder et al. and Taskiran et al. were read to about 100k characters, and
  Majdandzic et al. was read in the preprint. Statements there that a paper does
  *not* do something cover the parts read, not the supplements.

## 10. Open questions

These are gaps in the literature as read, not proposals.

1. No source found reports how a reconstruction decoder interacts with
   optimization near a single-class solution, which is the behaviour recorded in
   `specs/capsprom_reproduction.md`. The decoder literature reports accuracy
   with and without the decoder, not training trajectories or collapse.
2. Measured effects of the decoder on classification are small and often within
   run-to-run variation (Sabour Table 1, SegCaps, Byerly et al.), large only in a
   few settings (VideoCapsuleNet without localization labels, CAP-m7G,
   MultiMNIST in Gu et al.), and in Efficient-CapsNet present for CNNs as well. What
   separates the settings where it matters is not established.
3. Several studies (Gu et al. 2021, Efficient-CapsNet, DARCCC, Qin et al.) find
   that reconstruction acts on CNNs as well. Whether any decoder effect is
   specific to capsules remains open.
4. Whether the decoder should be class-conditional is contested: Gu et al. find
   unmasked reconstruction at least as good for robustness, Qin et al. find
   masking better for detection, and Rawlinson et al. find unmasked
   reconstruction degrades capsule qualities.
5. For one-hot DNA, no paper describes what a pixel-style reconstruction of a
   one-hot matrix asks the capsules to encode. Outside capsules the question is
   settled in practice, with a per-position softmax over the four bases and
   argmax (§5.3); no capsule paper on DNA uses that output, because no published
   capsule model on DNA has a decoder at all (§5.1).
6. The one measured genomic decoder ablation (CAP-m7G) decodes an image
   representation of RNA, not a sequence, and is measured once on the test set
   that reports the headline result. It is now the only published capsule model
   on nucleic acids with a decoder of any kind.
7. No capsule model on nucleic-acid sequences was found with a non-reconstruction
   auxiliary head (TSS position, masked bases, motifs), although these
   objectives exist in non-capsule DNA models (DNABERT, BPNet, MoDNA, Puffin).
8. In non-capsule DNA models, the benefit of self-supervised pretraining for
   promoter classification varies by architecture (Karpinsky et al.: large for
   DNABERT-2, none for U-Net or ConvNova), and two benchmark studies read only
   at abstract level report little gain over supervised baselines. How that
   bears on small promoter datasets is not settled by the sources read.
9. The parameter cost of a decoder confounds several ablations (ParseCaps,
   CapsNet 6.8M to 8.2M); none of the sources controls for it.
10. iPromoter-CLA, the closest published capsule promoter model besides
    CapsProm, could not be read beyond its abstract. A second pass tried
    ScienceDirect, Europe PMC, Semantic Scholar and a search for any open copy,
    and found no legal route (§5.3).
11. No capsule paper trains a decoder on a frozen encoder purely to interpret
    it (§5.3). In genomics the frozen-encoder probe itself does exist -
    Decode-gLM trains sparse autoencoders on cached Nucleotide Transformer
    activations and even applies the randomized-model control - but it reads its
    features against functional annotations, not by decoding a latent into
    bases, so no paper in either field reads a latent dimension by decoding it
    into a sequence. What such a reading would be worth is therefore untested,
    and the probing literature's answer is that controls, not reconstruction
    quality, decide what it may claim.
12. The published i6mA-Caps has no decoder, while its public code does. Nothing
    in the paper or the repository explains the difference, and no ablation of
    it exists.
