# Model Explainability Protocol (version 2)

Status: drafted 2026-12-11 by the Explainability session. The owner decided on 2026-12-11 to
turn section 6 of `specs/capsule_internals_and_attribution_proposal.md` into a new protocol
version ("Sim, redija o v2", R-890) and approved this text on 2026-12-11 ("Aprovo o v2",
R-891). It supersedes `specs/explainability_protocol.md` (version 1, sha256
`8f590e15062c71fe3f8306023d008d0464e475abc09c73de6951182068d0ebfe`) for every reading
whose contract is drafted from 2026-12-11 on. Version 1 stays unchanged as the record.

Changes from version 1:
1. one-hot gradient correction;
2. integrated-gradients baseline and step rule fixed per reading;
3. mandatory randomized-weights and shuffled-input controls;
4. two capsule rows in the matrix, with comparisons across models only at layers of equal depth;
5. a routing reading only where routing departs from uniform.

Everything else is carried over unchanged.

## Purpose and evidence boundary

Explainability artifacts describe model behaviour; they are not, by themselves,
biological evidence. The protocol distinguishes three evidence levels:

1. **learned patterns**, such as subsequences that strongly activate a
   convolutional filter or lengthen a primary capsule;
2. **prediction attributions**, such as base-level integrated gradients for a
   specified output and reference distribution; and
3. **biological correspondence**, which additionally requires a predeclared
   comparison with an external motif resource or independent biological
   evidence.

Weights, attention scores, routing coefficients, capsule norms and poses, and
embedding coordinates must not be presented as biological explanations in
isolation.

## Data separation and selection

Pattern discovery uses only training examples. During inner selection, each
fold's discovery set is its fold-training partition and its evaluation set is
the held-out validation partition. Thresholds, attribution baselines, step
counts, filter selection, motif-clustering settings, and database-matching rules
are fixed from training/validation analyses before external-test access. The
final test partition may quantify a frozen pattern's occurrence, attribution, or
association with predictions, but may not select the method or its settings.

Every artifact is scoped by dataset identifier, model name, configuration hash,
seed, fold, checkpoint hash, release hash, MLflow run identifier, source
partition, and sequence identifiers. Pattern stability is evaluated by aligning
motifs across folds and seeds and reporting matched-pattern frequency, alignment
similarity, positional displacement, and uncertainty. Absence of a stable match
is reported rather than suppressed.

## Mandatory controls (new in version 2)

Every reading fixes its controls in its contract before any real artifact is
computed:

- **Randomized weights.** Every gradient attribution and every reading of an
  internal unit (filter, capsule length, vote) is repeated on the same
  architecture with weights reinitialized by the contract's initializer.
  - Internal-unit readings reinitialize the layers up to the unit read.
  - Gradient attributions report a cascade from the output layer down to the
    stem, following Adebayo et al. (2018).
  - The seed rule is one deterministic seed per checkpoint, the same for every
    checkpoint.
- **Shuffled input.** Every logo built from high-response windows is repeated on
  dinucleotide-shuffled copies of the discovery sequences, which keep composition
  and destroy arrangement. Activation thresholds may be set from this control.
- Similarity thresholds for calling two patterns a match come from the
  randomized-weights control of the same dataset, model and layer, not from the
  real patterns.

## Architecture and representation matrix

| Model or representation | Primary method | Mapping to original DNA | Reproducible artifacts | Sequence logo |
|---|---|---|---|---|
| Logistic regression on k-mer/classical features | signed coefficients plus held-out permutation control | each k-mer is mapped to all exact occurrences; global GC/skew or PseKNC terms have no unique base coordinate | feature vocabulary, coefficients, occurrence coordinates, held-out score changes | yes for selected sequence k-mers after occurrence alignment; not for non-local descriptors |
| XGBoost on k-mer/classical features | gain/SHAP-style attribution (TreeSHAP) with held-out permutation control | same occurrence map as logistic regression; overlapping k-mers distribute attribution to their covered bases under a recorded rule | tree/model hash, feature contributions, occurrence map, aggregation rule | yes for aligned selected k-mer occurrences; not from gain values alone |
| CNN control and one-hot CapsProm | first-layer activation maximization and base-level integrated gradients with the one-hot gradient correction; in-silico mutagenesis as a robustness analysis | convolution index maps directly to the length-`K` input window; one-hot attribution maps directly to nucleotide and position | sequence IDs, coordinates, strand, activations/attributions, selected windows, PFM/PPM, logo, checkpoint hash | yes, from aligned high-activation windows or attribution-derived seqlets |
| CapsProm primary-capsule lengths (new) | level 1: maximum-length windows per capsule type, read like activation windows; compared with another model only at a layer of equal depth | each primary position maps to the receptive field of the stem and primary convolutions of the lock, computed from the contract | capsule-type and position maps, selected windows, PFM/PPM/IC, controls, checkpoint hash | yes, from aligned maximum-length windows |
| CapsProm capsule vote decomposition (new) | level 2 at capsule resolution: each primary capsule's coupled vote projected on the unit vector of the pre-squash class capsule; the contributions add exactly to its length minus any bias | through the primary capsule's receptive field; the squash and the relative score after it are not decomposed, and this is stated with every result | per-capsule contributions, positional profiles, coupling, checkpoint hash | no; positional profile only |
| Embedding-CapsProm with `k=1` | integrated gradients through the embedding lookup plus convolutional activation windows | token `j` maps to base `j`; attribution is projected to the observed token/base and never inferred from embedding geometry alone | token vocabulary, embedding/checkpoint hash, token and base attribution arrays, windows and matrices | yes, after mapping selected tokens back to bases |
| Embedding-CapsProm with overlapping `k>1` | token-level integrated gradients and occlusion; aggregate overlapping token contributions with a frozen sum or mean rule | token `j` maps to bases `[j,j+k)`; the overlap aggregation rule produces base-level scores | token spans, raw token scores, base aggregation rule and scores, selected windows | yes, only after deterministic reconstruction/alignment in base coordinates |
| Multi-branch sequence plus global descriptors | per-branch attribution followed by an explicitly recorded fusion analysis | sequence-aligned heads map by their receptive fields; global heads remain global | branch inputs, branch attributions, fusion outputs, coordinate maps | only for sequence-aligned branches |
| Frozen contextual vectors | attribution of the trained projection to vector dimensions, plus token occlusion if the encoder can be rerun | pooled dimensions have no direct nucleotide coordinate; token occlusion provides the defensible positional map | encoder/tokenizer revisions, pooling rule, projection checkpoint, occlusion scores | only from token/base perturbation results, not pooled dimensions |
| Joint contextual encoder | integrated gradients or token occlusion through the fold-local encoder; attention is supplementary only | tokenizer offsets map tokens to all covered bases; overlaps use a frozen aggregation rule | encoder checkpoint, tokenizer offsets, baselines, token/base scores, selected seqlets | yes, from mapped base-level attribution seqlets |

Perturbation analyses are model-agnostic and apply to every row above, not
only to one-hot models: any model can rescore a sequence after substitution by
rerunning its complete prediction pipeline. Window substitution and single-base
in-silico mutagenesis for all compared models are governed by
`specs/substitution_sensitivity_protocol.md`. Within the CNN control and
one-hot CapsProm row, in-silico mutagenesis additionally serves as the
robustness check for gradient attributions.

## Routing coefficients (changed in version 2)

Routing coefficients alone are not feature attributions and do not establish
biological relevance. Measuring how they change when selected input regions are
perturbed is a capsule-specific test only for a model whose routing departs from
uniform. Routing may also polarize toward few parents instead of staying uniform
(Paik et al. 2019), so the diagnostic is read per model. Its contract therefore first reads a coupling diagnostic of that model
(the distance of each coefficient from the uniform value) and fixes, before
reading it, the departure that makes the routing test worthwhile. Where the
diagnostic stays below that departure, the routing test is not run and the
diagnostic itself is reported. The tuned CapsProm of Experiment 5 (R-871) is such
a case: its coefficients stay within 0.1 of uniform.

## Convolutional activation logos

For each first-layer filter, candidate windows are the original length-`K`
subsequences under its valid-convolution activations. Unless a versioned
configuration says otherwise, discovery considers promoter-labelled training
sequences, retains at most one maximum-activation window per sequence, uses a
training-derived activation threshold, and keeps the predeclared top number of
windows. Reverse-complement canonicalization is disabled for the current
single-orientation datasets; a later strand-invariant model must record which
strand supplied each window. The same rule applies to primary-capsule lengths,
with the capsule's receptive field as the window.

The implementation persists the complete candidate/selection table, including
stable sequence identifier, start and exclusive end, strand, filter, activation,
label, and selection rank. It also persists nucleotide counts (PFM),
probabilities (PPM, with the recorded pseudocount), information-content values,
and logos, which may be limited to a subset fixed by a predeclared rule when the
number of units is large. This follows the activation-window interpretation used
by DeepBind while retaining the underlying windows needed to audit the logo.

## Gradient attributions (changed in version 2)

Attribution-derived motif discovery is a separate analysis. Integrated
Gradients is the default architecture-agnostic attribution candidate because it
targets a specified model output and satisfies sensitivity and implementation
invariance under its stated assumptions.

- **One-hot correction.** On one-hot input, every gradient is corrected by
  subtracting, at each position, its mean over the four nucleotides. This removes
  the component orthogonal to the simplex of valid one-hot inputs (Majdandzic et
  al. 2023). The correction applies to every gradient-based method on one-hot
  input, including each step of integrated gradients.
- **Baseline.** Integrated gradients depend on the reference (Kindermans et al.
  2017). Each reading's contract fixes one primary baseline before any
  attribution is computed and may name others as sensitivity readings only.
- **Steps.** Each reading's contract fixes a candidate list with a maximum, and a
  numeric completeness criterion, `|sum(attr) - (f(x) - f(b))| / |f(x) - f(b)|`,
  evaluated on inner validation partitions only; if no candidate meets it, the
  maximum is used and its error is reported with every result.

DeepLIFT is a planned robustness method when all operations have validated
propagation rules. TF-MoDISco may cluster base-level high-importance seqlets
after its parameters and attribution baseline are frozen. The output remains a
model-derived pattern until matched against known motifs using a predeclared
database, background, similarity metric, multiple-testing correction, and
species-appropriate interpretation.

## References

Version 1 references, carried over:

- Alipanahi, B. et al. (2015). *Predicting the sequence specificities of DNA-
  and RNA-binding proteins by deep learning*. Nature Biotechnology 33,
  831--838. <https://doi.org/10.1038/nbt.3300>
- Sundararajan, M., Taly, A., and Yan, Q. (2017). *Axiomatic Attribution for
  Deep Networks*. ICML, PMLR 70:3319--3328.
  <https://proceedings.mlr.press/v70/sundararajan17a.html>
- Shrikumar, A., Greenside, P., and Kundaje, A. (2017). *Learning Important
  Features Through Propagating Activation Differences*. ICML, PMLR
  70:3145--3153. <https://proceedings.mlr.press/v70/shrikumar17a.html>
- Shrikumar, A. et al. (2018). *Technical Note on Transcription Factor Motif
  Discovery from Importance Scores (TF-MoDISco) version 0.5.6.5*.
  <https://arxiv.org/abs/1811.00416>

New in version 2, checked at the source on 2026-12-11:

- Adebayo, J. et al. (2018). *Sanity Checks for Saliency Maps*.
  <https://arxiv.org/abs/1810.03292>
- Kindermans, P.-J. et al. (2017). *The (Un)reliability of Saliency Methods*.
  <https://arxiv.org/abs/1711.00867>
- Majdandzic, A., Rajesh, C., and Koo, P. K. (2023). *Correcting gradient-based
  interpretations of deep neural networks for genomics*. Genome Biology 24:109.
  <https://doi.org/10.1186/s13059-023-02956-3>
- Lundberg, S. M. et al. (2020). *From local explanations to global
  understanding with explainable AI for trees*. Nature Machine Intelligence
  2(1):56--67. <https://doi.org/10.1038/s42256-019-0138-9>
- Paik, I., Kwak, T., and Kim, I. (2019). *Capsule Networks Need an Improved
  Routing Algorithm*. <https://arxiv.org/abs/1907.13327>
