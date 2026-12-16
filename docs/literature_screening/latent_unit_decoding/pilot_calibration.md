# Pilot calibration report, title/abstract stage

Run on 2026-12-15 with protocol version 1.0, confirmed by the owner the same day.
sr-screener 1.0.0; reviewers A, B and the adjudicator on Sonnet, blinded, one batch per call,
21 agent calls, no failures. Raw returns: `work/runs/` and the run journal of
`wf_6d0cec8d-513`. **The owner has not labelled the pilot records yet**, so the comparison that
IRON RULE 2 requires before the full run has not been made; `pilot_labels.csv` holds the 447
records waiting for it.

## Scope and outcome

| | |
|---|---|
| Pilot batches | 9 of 55 (b001, b002, b004, b008, b014, b022, b027, b040, b049) |
| Records decided | 447 of 2,704 |
| Advanced | 29 (8 include, 21 unclear) |
| Excluded | 418 |
| Decisions by the two reviewers agreeing | 443; by the adjudicator | 4 |

Exclusion codes: E1 publication type 12, E2 population 236, E3 no latent decoding 144,
E4 decoding without reading 26.

## Agreement

n = 447; both advance 26, both exclude 417, A only 1, B only 3. Observed agreement 0.9911,
Cohen's kappa 0.924, PABAK 0.982, 4 conflicts, all adjudicated. Kappa is high here despite 93%
exclusions, so the three statistics agree that the rules are being read the same way by both
reviewers.

## The pilot's main finding: two seed studies were excluded

| Seed | Decision | Reviewers' reason |
|---|---|---|
| Sabour et al. 2017, *Dynamic Routing Between Capsules* (R00057) | **exclude E3** | "capsule network; no decoder or reconstruction mentioned in abstract" |
| Lenssen et al. 2018, *Group Equivariant Capsule Networks* (R00094) | **exclude E3** | "equivariant capsules; no decoder mentioned" |
| Gu et al. 2021 (R00351) | unclear, by adjudicator | reconstruction loss named; whether capsules are read through it is not stated |
| Kosiorek et al. 2019, *Stacked Capsule Autoencoders* (R00195) | include | capsule autoencoder reconstructs; presences read |
| Killoran et al. 2017 (R01066) | unclear | DNA GAN with activation maximization; latent reading not stated |
| BindVAE 2022 (R02412) | include | latent factors read as binding motifs |

Both reviewers applied the protocol correctly: E3 is "no decoder, generator or reconstruction
from a latent representation back to input space is present in the title/abstract", and neither
abstract contains one. The failure is not in their reading and not in the search, which found
both records. It is the same fact the search already measured, now measured a second time at the
screening stage: **papers that read capsule dimensions through a decoder frequently do not say
so in the title or abstract.** Two of the clearest instances in the field - the paper that
introduced the construction, and one that appends a decoder specifically to test
disentanglement - are invisible to abstract screening.

This is a protocol problem under sr-screener's own rule ("a seed excluded in the pilot means the
rules or their reading are wrong: stop and fix before the full run"), and it needs an owner
decision, recorded as an amendment, before the remaining 2,257 records are screened. The three
options, with their measured costs:

1. **Accept the limit and keep the rules.** The title/abstract stage then answers "how often is
   a decoder reading disclosed in the abstract", not "who has done it". The negative claims of
   the review rest on the hand search of section 5 of the search log - the 99 sources verified
   by hand and the reference lists - and the screening is reported as not covering strand A
   completely. Cost: nothing extra; the two seeds stay excluded, which must then be stated in
   the PRISMA report and the methods text.
2. **Advance every capsule record as unclear.** Strand A has 1,914 records, of which the pilot
   suggests about 60% are capsule papers in scope by population; the full-text stage would then
   be on the order of a thousand papers. Honest and unaffordable.
3. **Amend E3 for strand A only**, so that a capsule record advances as unclear when the
   abstract reports any reading, interpretation or ablation of capsule dimensions, poses or
   instantiation parameters, even with no decoder named. In the pilot this would have advanced
   Sabour (its abstract describes what the instantiation parameters represent) but not Lenssen,
   whose abstract reports only equivariance. Partial fix, and it widens the unclear set by an
   amount the pilot cannot estimate from 9 batches.

Option 1 is the honest minimum and the one this report recommends, because the complement it
relies on - the hand search - was already part of the protocol before any record was read, and
because the measured invisibility of the decoder in abstracts is itself a result worth
reporting.

A fact that settles the choice, added after the options were first written: **option 2 does not
restore the seed check**. The rule that blocked the full run is "a seed excluded in the pilot
means the rules are wrong"; under the amended wording Lenssen would still be excluded, because
its abstract reports equivariance and routing and no reading of capsule dimensions. Option 2
therefore buys sensitivity at the cost of a full re-screen while staying blocked by the same
rule. Only option 3 would clear it.

**Owner's decision, 2026-12-15: option 1, accept the limit** ("aceitar o limite"). The criteria
are unchanged, the two seeds stay excluded and are reported as such, and the consequences are
written into the protocol under "Decision on the pilot's seed exclusions". Nothing is
re-screened.

## A result the pilot already produced

Two included records bear directly on the narrative finding of R-955 that nothing in genomics
reads a latent dimension by decoding it:

- **R02416, `Decode-gLM: Tools to Interpret, Audit, and Steer Genomic Language Models`**
  (bioRxiv 2025, doi:10.1101/2025.10.31.685860). From the abstract: sparse autoencoders trained
  on Nucleotide Transformer activations decompose the hidden representations into features that
  are read one by one and matched to over 60 functional annotations; the authors confirm the
  features were learned in pretraining **by probing a randomly initialised model**; and they
  steer predictions through one feature. The encoder is a pretrained model whose activations
  were cached, so the construction is a decoder-like probe on a model that is not being trained.
  This is the closest thing yet found to the construction this review was built to look for, in
  genomics, and its randomised-model check is the same control the XD1 proposal specifies as C1.
  It does **not** decode a latent unit into base-level sequence: features are read through
  annotations, not by generating DNA. So the narrow claim of R-955 - reading one latent
  dimension by decoding it into sequence - is not yet contradicted, while the broader reading of
  it, that nothing in genomics interprets the latent units of an already-trained model, is.
- **R02412, BindVAE** - latent factors of a DNA VAE read as transcription-factor binding motifs.

Neither is verified beyond its abstract; both go to the full-text stage. Until then the
narrative claim of R-955 is under test, not confirmed, and the proposal's novelty wording in
`specs/capsule_decoder_reading_proposal.md` section 9 should not be tightened on the strength of
this report alone.

## QC

One joint exclusion matched every near-miss keyword group and is queued for the senior-reviewer
recheck. The recheck is drawn once screening is complete, so these numbers are provisional, as
are the counts of any report built from them.

## What is still open

1. The owner labels `pilot_labels.csv` (or a subset of it); `merge_decisions.py --pilot-labels`
   then compares, and the full run stays blocked until the AI excluded no record the owner
   advanced.
2. ~~The owner decides the amendment above~~ - decided on 2026-12-15: option 1, criteria
   unchanged, nothing re-screened.
3. Only then: 46 remaining batches, about 92 reviewer calls, plus adjudication and the QC
   recheck.
