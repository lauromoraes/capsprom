# Representation Projection Protocol (version 1)

Status: drafted 2026-12-16 by the thesis review session, at the Experiments
session's request, and written **before any representation array existed**: the
extraction release is still a draft with its gate closed, nothing has run, and
no array has been produced. That is the claim this file makes, because it is the
one the repository can show.

Its companion is the approved class-capsule representation reading (XA3)
contract, `configs/class_capsule_representation_xa3_v1.yaml`, SHA-256
`86815addaa6bbdf0a59ee247ca56d945df65896c465c3eeedad352832be50812`, approved by
the owner on 2026-12-16 (R-995, commit `9f19df9b`). The contract does not point
back to this file, since it is already approved under that hash; the link is
kept here and in the release record.

Nothing here may be changed once an array has been read. A change needs a new
numbered version of this file, stating what had already been seen when the
change was made.

**Amendment, 2026-12-16, version 1.1.** The reason given in section 6 for not
reading silhouette across the two arms was corrected. When it was made, the
only thing seen of the arrays was their shapes and dtypes: CapsProm
`(N, 2, 16)` and matched CNN `(N, 32)`, which showed that the two spaces have
the same dimension and so contradicted the reason version 1 gave. No
representation value, projection or statistic had been computed, and the
prohibition itself is unchanged.

## 1. Scope

The panels and arms the XA3 contract fixes:

- Panels: `cdbprom-anabaena-sp` and `ipro-mp-15-pseudomonas-putida-kt2440`.
- Arms: the tuned CapsProm class capsules, shape `(2, D)`, and the matched CNN
  dense ReLU output, shape `(dense_units,)`.
- Ten seeds per panel and arm.

Adding a panel, an arm or a seed is a change to the XA3 contract, and brings a
new version of this file with it.

## 2. Feature vector

- CapsProm: the two class capsules flattened to `2*D` values, in the order the
  file stores them. This is the primary reading.
- Matched CNN: the dense ReLU vector as stored.
- Supplement only, never the primary figure: the two capsule lengths alone,
  shape `(2,)`.
- Each feature is standardized to zero mean and unit variance across the records
  of one panel, arm and seed. No other transform, and no feature selection.

## 3. Projections

The same two projections, with these parameters, are computed for every panel,
arm and seed.

| Method | Parameters |
|---|---|
| PCA | `n_components=2`, `random_state=42`, on the standardized features |
| t-SNE | `n_components=2`, `perplexity=30`, `init='pca'`, `random_state=42`, `learning_rate='auto'`, `metric='euclidean'`, scikit-learn defaults otherwise |

No parameter is tuned after looking at a result. A panel with fewer than 91
records, that is `n < 3 * perplexity + 1`, is reported as not projected by
t-SNE, rather than given a perplexity of its own. Its PCA is still shown.

## 4. Which seed is shown

Seed 42, fixed here in advance. The other nine go to the supplement as a grid
with identical parameters. The seed shown in the thesis is never chosen for how
its picture looks.

## 5. Colour and highlighting

- The outcome is computed from `stored_score`, the released score, at threshold
  0.5. Never from the `y_score` recomputed in the extraction pass, which exists
  only for the reproduction check.
- Four outcome colours; false positives and false negatives can be highlighted
  and are drawn last so correct points do not hide them.
- Other colourings are allowed because they change no geometry: released score,
  disagreement between model families, spread over seeds, GC content.

## 6. What may not be claimed

- No statement of separability, cluster count, cluster size or distance from a
  t-SNE picture. t-SNE preserves neighbourhoods only.
- Any quantitative statement about separation is measured in the full
  standardized space, not in the projection, and is reported with the measure
  named. Silhouette by class is the one planned: on the true class label, never
  on the predicted outcome, descriptive, with no decision threshold in it.
- Silhouette is reported per arm, per panel and per seed, and is never read
  across the two arms, so "CapsProm 0.x against CNN 0.y" is not available as a
  contrast between architectures. This is the reading the side-by-side figure
  will invite. The reason is that the two spaces are not commensurable: a
  capsule length is trained to carry class evidence, while a dense ReLU unit is
  an unnormalized activation, so equal silhouette values do not mean equal
  structure. Version 1 of this file gave the reason as the two arms having
  different dimensions. That is wrong for this extraction, where `2*D` and
  `dense_units` are both 32; the prohibition stands on the sentence above
  instead.
- More generally, the two arms are never compared by a distance, or by any score
  computed between them or across them. They are shown as separate panels, read
  side by side; their axes carry no numeric scale, so that the layout does not
  invite a comparison the data cannot carry.
- No number from these figures feeds any model, feature, seed or threshold
  decision. The figures are descriptive.

## 7. Disclosure

The caption, or the text around it, states that *Anabaena* sp. was chosen by the
thesis review session after it had seen the released test predictions of that
panel, while it had seen no representation of any model. The second panel was
chosen by the lowest mean inner-fold MCC of the tuned CapsProm, a rule that
reads no test outcome.
