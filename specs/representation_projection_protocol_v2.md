# Representation Projection and Orientation Protocol (version 2)

Status: drafted 2026-12-16 by the thesis review session. It supersedes
`specs/representation_projection_protocol.md` (version 1.1) for every reading
drafted from 2026-12-16 on. Version 1.1 stays unchanged as the record, and its
sections 2 to 7 remain in force for the projections: this version adds one
reading and changes nothing already fixed.

## 0. What had already been seen when this version was written

Required by version 1, which allows a change only with this declaration.

- The eight projection views of seed 42 fixed by version 1: two panels
  (`cdbprom-anabaena-sp`, `ipro-mp-15-pseudomonas-putida-kt2440`), two arms
  (tuned CapsProm, matched CNN), PCA and t-SNE. Seen as pictures.
- The four silhouettes by true class of seed 42, one per panel and arm: 0.691
  and 0.541 on *Anabaena*, 0.149 and 0.107 on *P. putida*; and the share of
  variance held by the two PCA axes: 0.997, 0.942, 0.858, 0.881.
- The shapes of the arrays: CapsProm `(N, 2, 16)`, matched CNN `(N, 32)`.
- A reproduction check on the CapsProm arm, seeds 42 and 13, both panels: the
  relative length of the positive class capsule,
  `||v1|| / (||v0|| + ||v1||)`, reproduces the extraction's own `y_score` to
  1.2e-07, that is to float32 precision, and the released score to 1.5e-04.
- Nothing of any other seed, and no orientation quantity of any array.

## 1. Why this reading exists

The projections of version 1 cannot support a claim about what the model
represents. The check above shows why: the score is the relative length of the
positive class capsule, so position along the projected curve is a monotone
function of the score, and the outcome colour is that same score at a
threshold. A statement about the shape of that curve restates the score
distribution. The curve is also expected by construction: the margin loss
drives one length up and the other down, and the squash confines both to
(0, 1).

What the score does **not** fix is the orientation of each class capsule. The
score uses the two lengths only. Whether the unit directions vary from record
to record is therefore not implied by any released metric, and it speaks to the
architecture's own justification, that a capsule's vector encodes properties in
its direction. This version fixes how that question is measured, before it is
measured.

## 2. Scope

The tuned CapsProm arm only, both panels, all ten seeds. The matched CNN is
excluded: a dense ReLU vector has no direction with this meaning, so it is not
a control for it, and no quantity below is computed on it or compared with it.

## 3. Quantities, fixed here

For each panel, seed and class capsule `c` in {non-promoter, promoter}, over
the records of that panel, with `v_c` the capsule vector of a record:

1. **Angular dispersion.** `u_c = v_c / ||v_c||`; the mean resultant length
   `Rbar_c = || mean(u_c) ||`, in [0, 1], where 1 is a frozen direction; and
   the angle of each record to the mean direction `ubar_c = mean(u_c)/||mean(u_c)||`
   in degrees, reported as median and the 5th and 95th percentiles.
2. **Variance given up by freezing the direction.** The share of the total
   variance of the raw representation that remains when each record is replaced
   by `||v_c|| * ubar_c`, that is by its own lengths on the two mean directions:
   `1 - ||V - Vfrozen||_F^2 / ||V - mean(V)||_F^2`. Computed on the raw arrays,
   not on the standardized features, since it is about the vectors themselves.
3. **Where the residual lies, on *P. putida*.** The same two quantities, and in
   addition the share of the residual variance that survives after the lengths
   are also removed, to tell a direction that varies from a length that varies.

No threshold is fixed for what counts as a frozen direction, and none may be
invented afterwards. The numbers are reported as they come, for all ten seeds
and both panels, and a word such as "nearly frozen" is used only beside its
number.

## 4. What may be claimed, and what may not

- The quantities above describe the two class capsules of the tuned CapsProm on
  two test panels. They are not a claim about capsule networks in general, nor
  about any layer other than the class capsules, nor about the primary capsules
  or the routing, which were not extracted.
- A statement that the class capsules behave as two scalars is admissible only
  if it holds across the ten seeds of both panels, and it is stated with the
  dispersion numbers beside it.
- Nothing here is compared with the matched CNN.
- No number from this reading feeds any model, feature, seed or threshold
  decision. It is descriptive, like version 1.
- Sections 2 to 7 of version 1.1 continue to govern every projection, including
  the axes without a numeric scale and the prohibition on reading silhouette
  across arms.

## 5. Figure

A figure drawn from this reading states in its caption that the position of a
record along the projected curve of the class-capsule space is a monotone
function of the released score, so that the curve itself is not evidence of
structure beyond the score. What the figure may show as its own finding is the
orientation result of section 3.
