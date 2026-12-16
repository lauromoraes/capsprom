# Screening protocol: title/abstract stage

Version 1.0, drafted and **confirmed by the project owner on 2026-12-15** ("confirme o
protocolo e rode o piloto"). Source: the
verified decoder literature review (`docs/capsule_decoder_literature_review.md`, R-874, R-876,
R-955) and the owner's request to turn its narrative finding into a systematic screening
("faça o rastreamento sistemático dessa busca").

Review (scoping review, PCC): "Reading individual latent units by decoding them back to input
space". Question: which published studies read individual units or dimensions of a learned
latent representation by mapping them back to input space with a decoder or generator, in
capsule networks (any domain) or in DNA/RNA/genomic sequence models (any architecture), and
how is that reading set up and validated?

## Why the criteria are wider than the question that prompted them

The question that prompted this review is narrow: has anyone (a) trained a decoder on a
**frozen** encoder purely to interpret capsule units, or (b) read a **single latent dimension**
by decoding it into **DNA sequence**. A narrative pass found neither (R-955). Screening
directly for that narrow question would make the expected result zero included records and
would leave nothing against which to check the search.

This protocol therefore screens for the **class** of work the question sits in, and moves the
two narrow distinctions to the full-text charting stage. The narrow answer is then a charted
property of an eligible set, not an absence of search hits. The charting variables fixed here,
before any record is read, are:

1. whether the encoder was frozen when the decoder or probe was trained, or the two were
   trained jointly;
2. what the latent unit is decoded into (image, DNA or RNA sequence, point cloud, other);
3. whether individual units are read one at a time (perturbation, traversal, masking) or only
   the representation as a whole;
4. what validation, if any, the reading is given (randomized weights or control task, baseline
   that ignores the latent, comparison with known motifs or markers, stability across runs,
   none).

None of these may be used to exclude at the title/abstract stage.

## Eligibility (full protocol)

- **Population (the models), either strand:**
  - **Strand A:** capsule networks, meaning networks whose units are vectors or matrices
    ("capsules") combined by routing (dynamic, EM, attention or self-attention routing, or a
    fixed or uniform coupling), in any application domain.
  - **Strand B:** any neural model of DNA, RNA or genomic sequence (promoters, enhancers,
    regulatory regions, binding sites, modification sites, variants), of any architecture.
- **Concept:** a decoder, generator or reconstruction that maps a learned latent representation
  back to input space, **together with** a reading of what that representation holds. The
  reading may be of one unit at a time (perturbation, traversal, interpolation, masking,
  activation maximization in latent space) or of the representation as a whole.
- **Context:** any publication year, any venue; peer-reviewed articles, conference papers and
  preprints. No language limit; non-English records are flagged, not excluded.
- **Full-text-only criteria:** the four charting variables above. They must **not** be used to
  exclude at this stage.

## "Capsule network" (strand A, interpret broadly at screening)

Counts: CapsNet, capsule neural network, dynamic routing between capsules, EM routing, matrix
capsules, self-attention routing, graph capsule networks, stacked capsule autoencoders, capsule
layers inside a larger model.

Does not count on its own: "capsule" in another sense (capsule endoscopy, drug or
pharmaceutical capsules, bacterial capsules, joint capsule, capsule wardrobes, "capsule" as a
product name); attention or transformer models without capsules; mixture-of-experts gating.

Treat as unclear: a "capsule" module named without saying whether it uses vector units or
routing.

## "DNA, RNA or genomic sequence model" (strand B, interpret broadly at screening)

Counts: models taking nucleotide sequence as input or producing it as output, including
promoter, enhancer, terminator or regulatory-element prediction or design; transcription-factor
binding; chromatin or expression prediction from sequence; base modification sites; splice
sites; RNA modification; synthetic sequence design; genomic language models.

Does not count on its own: protein-sequence-only models; single-cell or bulk expression
matrices with no sequence input or output; variant tables without sequence; medical imaging or
clinical data described as "genomic medicine".

Treat as unclear: a model described as working on "biological sequences" without naming the
molecule.

## "Decoding a latent back to input space" (interpret broadly at screening)

Counts: a reconstruction decoder of any shape (dense, deconvolutional, autoregressive); a VAE
or GAN decoder or generator read for what its latent holds; latent traversal, interpolation or
perturbation with the decoded output inspected; masking or selecting part of a representation
before decoding; a probe or decoder trained on a trained model's representation; sparse
autoencoders or dictionary learning on cached activations; inverting a representation back to
the input.

Does not count on its own: a reconstruction loss used only as a training regularizer with no
reading of the representation; generation or data augmentation with no interpretive reading;
attribution in input space that never passes through a latent (saliency, integrated gradients,
in-silico mutagenesis); dimensionality-reduction plots of embeddings (t-SNE, UMAP, PCA)
presented only as evidence of class separation.

Treat as unclear: a model with both a decoder and a claim of interpretability, where the
abstract does not say which of the two the interpretability comes from; or a latent space
called "disentangled", "meaningful" or "interpretable" without saying how that was read.

## Decisions

- **"include" (INC):** the record clearly belongs to strand A or strand B **and** clearly reads
  a learned latent representation through a decoder, generator or reconstruction.
- **"unclear" (UNC):** plausibly eligible but the title/abstract is insufficient, for example:
  (a) a capsule network with a reconstruction decoder whose abstract does not say whether the
  decoder is read; (b) a generative sequence model whose abstract claims an interpretable
  latent space without saying how it is read; (c) one of the "treat as unclear" cases above;
  (d) no abstract, but the title suggests both the population and the concept.
- **"exclude":** give ONE code, the first criterion that clearly fails, in this order:
  - **E1 publication type:** editorials, comments, errata, book front matter, tutorials without
    original analysis, patents, theses and dissertations, conference abstracts without a paper.
    Narrative and systematic reviews and surveys are E1 as well; their reference lists are
    searched by hand (search log section 5).
  - **E2 population:** neither a capsule network (strand A) nor a DNA, RNA or genomic sequence
    model (strand B).
  - **E3 no latent decoding:** in scope by population, but no decoder, generator or
    reconstruction from a latent representation back to input space is present in the
    title/abstract, and no unclear signal above applies.
  - **E4 decoding without any reading:** a decoder or generator is present, but the
    title/abstract is explicit that it serves only training regularization, generation, design,
    augmentation, denoising, compression or segmentation, with no interpretive reading of the
    representation. Use E4 only when the abstract settles it; otherwise "unclear".
  - **E9 other reason (explain).**

## Principles

- **Sensitive:** missing an eligible study is worse than an extra full-text check; when torn
  between unclear and an exclusion code, choose unclear.
- **Decisive:** most hits will be capsule or genomics papers reporting only accuracy, and
  generative-design papers with no interpretive reading. Those are E3 and E4. "unclear" is only
  for records where population and concept are both plausible.
- **Stage discipline:** the four charting variables, above all whether the encoder was frozen,
  never exclude at this stage. A frozen encoder is almost never stated in an abstract.
- **Record text only:** judge the text in front of you; no recalled knowledge of the paper and
  no lookups.
- Judge content, not language. Use the publication type in the record header for E1.

## Decision on the pilot's seed exclusions (owner, 2026-12-15)

The pilot excluded two seed studies under E3, Sabour et al. 2017 and Lenssen et al. 2018,
because neither abstract names the decoder its paper uses. The owner's decision, after the three
options were set out in `pilot_calibration.md`, was **to accept the limit and leave the criteria
unchanged** ("aceitar o limite"). Three consequences are fixed here, before the remaining
records are screened:

1. The title/abstract stage does not settle strand A. For capsule networks it measures how often
   a decoder reading is disclosed in the abstract; it does not establish who has done it.
2. Any negative statement about strand A rests on the hand search named in section 5 of the
   search log - the 99 sources verified in `docs/capsule_decoder_literature_review.md` and the
   reference lists of the records excluded under E1 - and must say so.
3. The two excluded seeds are reported as excluded, with this reason, in the PRISMA flow and in
   the methods text. They are not quietly advanced.

The amendment that was considered and rejected would have advanced a capsule record as unclear
when its abstract reports any reading or ablation of capsule dimensions, poses or instantiation
parameters. It was rejected because it would have advanced Sabour but not Lenssen, so it would
not have restored the seed check that blocked the full run, while costing a re-screen of the 447
decided records and an unmeasured widening of the unclear set.

## Amendment log

| Date | Change | Reason | Records to re-screen |
|------|--------|--------|----------------------|
| 2026-12-15 | None. Criteria left unchanged after two seed studies were excluded in the pilot. | Owner decision, see the section above. | None |
