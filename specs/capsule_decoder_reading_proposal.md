# Class-capsule decoder reading (proposal, XD1)

Status: **drafted 2026-12-15** (R-955), **revised 2026-12-15 (R-957) after the Explainability session's
review**, which found two blocking defects: step 2 perturbed the capsule without holding its
norm, so every effect matrix carried the promoter score inside it, and step 3 borrowed an
alignment rule that allows offsets, which would have called two dimensions stable whose effects
sit at different positions. Both are fixed below, with three smaller points (sections 1 and 5).
Written at the owner's request, after the verified decoder literature
review (R-874, R-876) and the question whether reconstruction would add anything to this
project. Nothing is approved. Nothing runs until the owner approves the design and the reading
has its own contract and release.

This proposal does **not** turn the training decoder back on. `decoder_mode` stays `disabled`
in every training contract, the search space keeps it fixed (D6, R-151), and no model is
retrained, refit or re-selected here. It proposes a decoder trained **after** training, on a
**frozen** encoder, read only as an interpretability artifact under
`specs/explainability_protocol_v2.md`.

Code: class-capsule decoder reading (XD1).

## 1. Why this, and why not the training decoder

The decoder review (`docs/capsule_decoder_literature_review.md`, R-874, R-876) found, for the
decoder as a **training** regularizer:

- measured effects on classification are mostly small and often inside run-to-run variation
  (Sabour et al. 2017 Table 1, n = 3; LaLonde et al. 2021 Table 12, inside one standard
  deviation; Byerly et al. 2021 Table 6, no significant difference);
- where the effect is large, the setting differs from this one: several objects per image
  (MultiMNIST, Gu et al. 2021 Table 4) or no other dense supervision (VideoCapsuleNet
  Table 2, where reconstruction also *lowered* accuracy once localization labels were present);
- the effect is not specific to capsules: in Efficient-CapsNet Tables 2 and 4 and in Gu et al.
  2021 the same reconstruction sub-network helps a plain CNN;
- in nucleic-acid sequence models the evidence is a single ablation (CAP-m7G, on an image
  representation of RNA, measured once on its own test set), against eight capsule models with
  no decoder and one that removed it. The second verification pass closed the one open case:
  i6mA-Caps, read in full, has no decoder either, although its public code does.

This project's own diagnostic points the same way: the reconstruction gradient was 4 to 7
orders of magnitude below the margin-loss gradient, yet small decoder changes moved the model
in and out of single-class collapse (`specs/capsprom_reproduction.md`, "Predeclared decoder
and reconstruction ablation"). The decoder there behaved as a source of optimization fragility,
not as a regularizer. Turning it on would also cost a new training contract, a new refit of the
36 locks, and the matched-CNN counterpart needed to keep the comparison fair.

What the review did **not** find a measured answer for is the other use of the same component:
reading what the class capsule encodes. That use costs no retraining, changes no result, and
is the only one this proposal takes up.

The reading also has a specific motivation inside the thesis. The capsule internals reading
(XA1, R-937, R-938) measured what the **primary** capsules respond to: in the typical dataset
about 3% of units are stable across fits and 10 of 36 datasets have no stable primary-capsule
pattern at all. Two further measures, both made after seeing the results and so exploratory
rather than predeclared: 87% of the stable G3 primary capsules repeat a pattern another capsule
of the same network already holds (R-938), and in 121 of the 213 well-supported logo units the
unit responds above its threshold at most 1.5 times more often on real promoters than on
dinucleotide-shuffled ones (R-944), so a stable logo often records what a unit prefers rather
than a promoter signal. Nothing has yet read the **class** capsule, which is the
16-dimensional vector whose length is the promoter score and the only place where the model's
claimed "instantiation parameters" could live. XD1 reads exactly that, and is designed so that
a null result is a reportable outcome.

## 2. Question

Does any dimension of the promoter class capsule of the tuned CapsProm (G3 refit v3) correspond
to a change in sequence space that a decoder can recover, beyond what the class-average
sequence already gives, and is that correspondence stable across folds and seeds?

Three outcomes are all reportable, and the decision rule of section 6 is fixed before any
artifact is looked at:

1. the capsule carries no decodable positional information beyond the class average;
2. it carries information, but no single dimension has a stable, isolable effect;
3. one or more dimensions have a stable effect in sequence space.

## 3. What is frozen, what is trained

| Component | State |
|---|---|
| Stem, primary capsules, routing, class capsules of G3 refit v3 | frozen, loaded read-only by hash through the authorized test release, as XA1 and XA2 do |
| Decoder (new, this reading only) | trained |
| Every training contract, lock, split, seed, epoch rule and gate | unchanged |

No gradient reaches any encoder parameter: the encoder runs under `torch.no_grad()` and its
class-capsule outputs are cached per fold, so the decoder trains on fixed vectors. Each job
first reproduces the recorded fold MCC of its checkpoint, or it stops, as XA1 and XA2 require.

## 4. Decoder

**Input.** The 16-dimensional promoter class capsule, before the squash is undone and without
the class mask: a single vector per sequence. The non-promoter capsule is not decoded; the
reading is about what the promoter capsule holds. Taking only one class capsule is the
class-independent input of DeepCaps rather than the masked tensor of Sabour et al.; it is
chosen here because the reading is per class, not because of any reported accuracy difference.

**Output and loss, changed from the repository's decoder.** The decoder in
`src/capsprom/models/capsprom.py` ends in sigmoid units trained with squared error, which is
the seminal CapsNet objective for pixel intensities. For a one-hot DNA window the four channels
of a position are mutually exclusive, so XD1 ends in a per-position softmax over the four bases
and is trained with categorical cross-entropy, summed over the 81 positions and averaged over
samples. This makes the output a per-position base distribution, which is the object the
reading needs and the object the controls of section 5 are measured in (nats per position).
This is not a preference: where a model emits DNA, the per-position softmax over the four
bases is what the field uses, in Killoran et al. (2017) Appendix B.1, in the GAN of Taskiran
et al. (2024), and in Linder et al. (2020), who pass gradients through the discrete step with
a straight-through estimator. No capsule model on DNA has a decoder to compare with, since the
one case that seemed to have one does not (section 1). No code in the training path changes;
the XD1 decoder is a separate module.

**Shape.** 16 -> 512 -> 1024 -> 81 x 4, ReLU between layers, about 0.6 M parameters, matching
the hidden widths already recorded in `specs/capsprom_reproduction.md` so that the artifact is
comparable with the project's own earlier decoder. Adam, and a fixed learning rate, batch size,
epoch ceiling and patience, all pinned in the contract before any run.

**Data.** Fold-training promoters only, as the discovery rule of
`specs/explainability_protocol_v2.md` requires. The fold's validation partition selects the
decoder's epoch and nothing else. No test partition is read at any point of XD1.

## 5. Controls, all fixed before any artifact is read

The controls are the reading. Without them a decoder that reconstructs well shows only that a
decoder with 0.6 M parameters can memorize the class-average promoter of a dataset.

- **B0, class-average baseline.** The per-position base frequencies of the fold-training
  promoters, which use the capsule not at all. Its cross-entropy is the floor the decoder must
  beat for the capsule to carry anything positional. The margin above B0 is this reading's
  version of the selectivity Hewitt and Liang (2019) measure against a control task: the
  decoder is expressive enough to produce a plausible promoter from nothing, and B0 is what
  "from nothing" scores.
- **B1, score-only baseline.** The same decoder trained on the capsule's length alone (one
  scalar, the promoter score). It separates "the capsule carries information" from "the
  capsule's direction carries information beyond its length".
- **C1, randomized encoder.** The same decoder trained on class capsules produced by the same
  architecture with weights reinitialized by the contract's initializer, one deterministic seed
  per checkpoint. This is the randomization control the protocol requires, in the form Adebayo
  et al. (2018) propose: if the decoder recovers as much from an untrained encoder, the reading
  says nothing about the trained model.
- **C2, shuffled input.** Dinucleotide-shuffled copies of the discovery sequences are passed
  through the frozen encoder, and the trained decoder is scored against those shuffled
  sequences, reusing `capsprom.xa1_internals.dinucleotide_shuffle`. C2 has to be stated
  carefully or it cannot fail: a dinucleotide shuffle preserves each sequence's base
  composition, so a decoder that learned nothing but a fixed output would score alike on real
  and shuffled targets. The quantity C2 must move is therefore **the decoder's advantage over
  its own matching B0**, where the B0 of the shuffled condition is the per-position base
  frequencies of the shuffled sequences. A capsule that carries arrangement-dependent
  information gives a smaller advantage on C2 than on the real data, because the shuffle
  destroys the arrangement while keeping the composition. If the advantage is the same in both,
  what the decoder recovers does not depend on the arrangement of the input, and the reading
  says so. The contract fixes this comparison before the run, with the same margin as step 1.
  This is the control the XA1 follow-up of R-944 would have caught in a different form: there,
  logos that survive a shuffle record a unit's preference rather than a promoter signal.

Every number is reported for the real condition and for B0, B1, C1 and C2 together, per
dataset, seed and fold. A result is never shown without its controls.

## 6. Reading, and the decision rule

**Step 1, is anything decodable.** Per fold, the mean cross-entropy of the real decoder on the
fold-validation promoters, against B0, B1 and C1. The reading continues to step 2 only if the
real decoder beats both B0 and C1 by a margin the contract fixes before the run, on a majority
of fits in a dataset. Where it does not, outcome 1 of section 2 is the result and the reading
stops there; this is reported, not suppressed.

**Step 2, per-dimension effect, at constant score.** For one dimension at a time, with the
other 15 held at the value they take for the sequence being read, the dimension is moved over a
fixed grid whose range is set from the empirical standard deviation of that dimension on the
fold-training promoters, **and the whole vector is then rescaled to its original norm**, so that
every point of the grid has the promoter score the sequence actually had. The decoded base
distribution is recorded at each step.

The rescaling is not a refinement; without it the reading is confounded. The class capsules are
squashed (`squash(summed)` in `src/capsprom/models/capsprom.py`), and the Euclidean length of
the output capsule *is* the promoter score. Moving one coordinate changes that length, so an
unrescaled grid would mix "this direction means something" with "the score went up", which is
the very thing B1 exists to isolate. On the sphere of constant norm the grid varies direction
only, and the reading is stated as a reading of direction: what the capsule encodes *besides*
its score. This is also what makes the question of section 2 answerable from the effect matrix
itself. The effect of a
dimension at a position is the change in that distribution across the grid, reported as a
per-position, per-base difference matrix. The grid, the range and the summary statistic are
fixed in the contract; the range is set from the data and not, as in Sabour et al. (2017),
from a constant chosen for images. Two quantities are reported with every effect matrix, because Gu et al. (2021) show that the
range a reading needs is itself a property of the decoder rather than of the representation.
The rescaling makes the first of them ambiguous unless it is pinned, since after renormalizing
the coordinate no longer holds the grid value that was asked for:

- the **range after rescaling**, which is what the decoder actually saw, named as such; the
  requested grid is recorded too, but the reported range is the realized one;
- the **cosine between the original and the perturbed capsule**, which is how far the direction
  moved at fixed norm, and which makes dimensions of different scales comparable.

**Step 3, stability, at offset 0 only.** A dimension's effect matrix is matched across the 15
fits of a dataset (3 seeds x 5 folds), with the match threshold taken from C1 and not from the
real matrices. A dimension counts as stable when it matches in at least 8 of 15 fits, the
criterion XA1 applies (its window rule, corrected in R-928, is not used here: XD1 reads no
activation windows). Dimension indices are not comparable across fits, so matching is by effect
matrix, never by index.

**The matching is at offset 0 and nothing else.** XA1 aligns over ungapped offsets with at
least four overlapping columns (`best_alignment` in `capsprom.xa1_internals`), because an
activation window may sit anywhere in a sequence. An XD1 effect matrix lives on the 81 fixed
positions of the input, where position 40 of one fit is position 40 of every other. Allowing
offsets would call two dimensions stable whose effects sit, say, 12 nt apart, which is a
different claim about the model. The displacement statistic XA1 reports is therefore undefined
here and is not computed, and the C1 match threshold is computed under this same offset-0 rule,
since a threshold derived from an offset search would be too permissive.

**What is not done here.** No comparison with any motif database, and therefore no claim of
biological correspondence. Reading a decoded pattern against the sigma-70 -10 and -35 elements
is evidence level 3 and needs its own predeclared comparison, which this proposal does not
open. Should the owner ever open it, the practice the verified sources use is on record in
`docs/capsule_decoder_literature_review.md` §5.3: Tomtom with a stated threshold, which
several papers omit; a random-sequence null such as the mean plus one standard deviation of
Taskiran et al. (2024); and, for bacterial sigma-70, a PSSM scored in fixed windows with the
-10 at 1 to 23 bp and the -35 at 25 to 45 bp upstream and the spacing at 16 to 18 bp (Wang et
al., 2020).

## 7. Evidence boundary

Under `specs/explainability_protocol_v2.md` this is a level-1 reading, and a weaker one than
the activation logos of XA1, for a reason that must appear with every XD1 artifact:

> A decoded pattern is a property of the encoder **and** the decoder that was trained to read
> it. A trained decoder can supply structure the capsule does not carry, which is why the B0,
> B1 and C1 controls, not the reconstruction quality, decide what the reading may say.

This is the limit the representation-inversion and probing literatures state for exactly this
construction, and the controls above are the form in which those literatures answer it
(section 9). The protocol's own rule that pooled representation dimensions have no direct
nucleotide coordinate applies here as well: a dimension's effect is a statement about the
decoder's output distribution, not an attribution of any particular prediction. XD1 therefore
never replaces XA2, which attributes a model's own score to bases.

## 8. Scope, cost and host

Stage 1, the only stage this proposal asks to approve:

- the three datasets of the pilot trio, the seeds and the five inner folds of XA1, giving
  15 fits per dataset and 45 decoder trainings, each of them a 0.6 M-parameter network on
  cached vectors;
- plus the same number again for C1, and the B1 variant, all on the same cached vectors.

The encoder runs once per fold to fill the cache. Everything else trains on vectors, so the
reading is CPU work of the order of minutes per fit. It runs on bioserver03, where the
checkpoints are, by the rule XA1 and XA2 follow; RegulonDB-derived rows and per-sequence tables
stay on that host, and only aggregates return.

Stage 2, all 36 datasets, is not proposed here and would be asked for separately, only if
stage 1 reaches outcome 2 or 3 of section 2.

## 9. What the literature supports, and what it does not

Sources were read at the primary source; the status of each is in
`docs/capsule_decoder_literature_review.md` §7. "Measured" marks a number the paper reports.

**No capsule paper does what XD1 does.** In the four capsule papers that read capsule
dimensions through a decoder, the decoder is part of the training objective, so the encoder it
reads is one the decoder itself helped shape: Lenssen et al. (2018) §6.2 state the networks
were trained with the reconstruction loss and report pose error with and without it;
Byerly et al. (2021) §4.6 retrain a separate network to get a decoder; Gu et al. (2021) §3.3
keep the 0.0005-weighted reconstruction loss in every variant and perturb only afterwards;
Nair et al. (2021) §2.3 train both halves with a two-part loss. The post-hoc, frozen-encoder
construction XD1 uses is standard elsewhere, and is stated as such: Dosovitskiy and Brox (2016)
write that, unlike an autoencoder, "the encoder part stays fixed and only the decoder is
optimized"; Alain and Bengio (2016) block the gradient from their probes into the model;
the sparse-autoencoder work of Bricken et al. (2023) and Cunningham et al. (2023) trains on
cached activations of a fixed model. In genomics the construction has now been applied as
well: Decode-gLM (Maiwald et al., 2025, bioRxiv 2025.10.31.685860) trains sparse autoencoders
on cached Nucleotide Transformer activations, reads the features against more than 60
functional annotations, and confirms through a randomly initialised model that they come from
pretraining, which is XD1's C1 control in a genomic setting. It reads its features by
annotation and not by decoding a latent into bases, so it is a precedent for the construction
and for the control, not for the reading. That paper is verified from its abstract only
(R-972). XD1 is therefore a known construction applied to a capsule

model, not a new method, and the proposal claims no novelty for it.

**The limits that construction has, and how section 5 answers each.**

| Limit, with its source | Measured instance | Where XD1 answers it |
|---|---|---|
| The decoder supplies a prior, so part of what is read is the decoder | Dosovitskiy and Brox (2016): AlexNet features carry no colour, yet the reconstructions are coloured, and the colour is sometimes wrong | B0 and B1: the decoder must beat the class average and the score alone before any dimension is read |
| What a probe can extract need not be what the model uses | Belinkov (2022) §4.3, reporting that the literature disagrees on this point; random representations already allow significant decoding (§4.1) | the evidence boundary of section 7, which forbids reading XD1 as an attribution; XA2 remains the attribution reading |
| A sufficiently expressive probe learns the task on top of any representation | Hewitt and Liang (2019): an MLP probe reaches 97.3 accuracy on POS tagging but only 4.5 selectivity against a random-output control task, where a linear probe reaches 26.0 | B0 is the control-task floor in their sense, and the margin above it is the only quantity section 6 lets the reading use |
| A read-out can be insensitive to the model's weights | Adebayo et al. (2018): Guided Backprop and Guided GradCAM are visually unchanged when the weights are randomized | C1, the randomized-encoder control, which step 1 makes a stopping condition and not a footnote |
| A post-hoc decoder's own training can create structure that is not in the model | Bricken et al. (2023) find an "ultralow density cluster" they attribute to the autoencoder's training, not the transformer; and, against their own thesis, the randomized-weight model scored *higher* on automated interpretability than the real one | C1 again, and the rule that C1 sets the match threshold of step 3 |
| The legibility of a perturbation picture is a property of the decoder's input geometry | Gu et al. (2021) §3.3 needed a perturbation range about 40 times wider for a ConvNet than for CapsNet to see any change, and attribute the capsule's readable perturbations to the masking and squashing, not to routing | step 2 sets its range from the data and reports it, and section 7 states that the effect is a statement about the decoder's output |
| Artifacts can be selected on their outcome | Lenssen et al. (2018) Fig. 4 shows reconstructions they chose for being visually correct, with no rate reported | every XD1 artifact follows a rule fixed in the contract, and the share of dimensions and fits that meet it is reported, including when it is zero |

**In genomics the reading itself has no precedent.** The second pass searched for latent
traversal, latent interpolation, disentangled representations and interpretable latent
dimensions in regulatory genomics and found no paper that perturbs one dimension and reads the
decoded sequence as an explanation. The nearest work is BindVAE (Genome Biology 2022), which
reads each of its 100 latent dimensions as a distribution over k-mers taken from the decoder's
weights rather than from a decoded sequence, scoring the top 200 10-mers into a PWM; its
validation against HT-SELEX maps 122 dimensions to transcription factors against 99 for HOMER,
and its per-factor ChIP-seq precision runs from 0.11 to 0.51. Killoran et al. (2017) Fig. 3
show a latent interpolation qualitatively, with no motif statistics. Two consequences for XD1:
nothing in the literature predicts what effect size to expect, which is why section 6 makes
the null outcome a first-class result; and the reading, if it works, is new in genomics, which
is a reason to be more careful with its controls, not less.

**One encouraging precedent, and one caution, about the capsule width.** Byerly et al. (2021)
§4.6 report that with 64 to 160-dimensional capsules "the changes to the resulting constructed
images are very subtle", and they retrained with 8-dimensional capsules to make the reading
legible. The class capsule here is 16-dimensional, near the width at which that literature
finds the reading legible; but by the same token the result may hinge on that width, which XD1
cannot vary without retraining and does not propose to.

## 10. Open decisions for the owner

1. Approve or reject the reading as scoped in section 8 (stage 1 only).
2. The margin of step 1, the same margin applied to C2 in section 5, and the perturbation grid
   of step 2 are the only free numbers; they are fixed in the contract before any run, and the
   contract comes back for approval.
3. Whether a null result (outcome 1) is reported in the thesis as a result of its own or only
   in the traceability appendix.
