# Representation Orientation Reading (version 3)

Status: drafted 2026-12-17 by the thesis review session. It extends
`specs/representation_projection_protocol_v2.md`, which stays in force; this
version adds the three tests that separate the two readings the version 2
result admits, and fixes them before any of them is computed.

## 0. What had already been seen when this version was written

Required by version 1, and by version 2 for its own change.

- Everything declared in section 0 of version 2.
- The whole orientation result of version 2, over the ten seeds and both
  panels: the mean resultant lengths, the median angles to the mean direction
  (26.4 and 14.5 degrees on *Anabaena*, 24.8 and 5.7 on *P.~putida*), the 5th
  and 95th percentiles, the share of records beyond 30 degrees, the share of
  variance a single signed direction keeps (0.57 and 0.33 for the promoter
  capsule), and the fact that records beyond 150 degrees are absent from three
  of the four panel-capsule pairs.
- The figure drawn from it, including that records with long capsules lie in a
  narrow band at a non-zero angle and that the median angle of the shortest
  length quartile is about 49 degrees against about 14 for the longest.
- The thesis text written from it, which claims the class capsules are not two
  scalars in disguise. The Experiments session objected that the same two
  features are the signature of a fixed direction blurred by isotropic noise.
  This version exists to settle that, and the claim is treated as open.
- Nothing of the quantities fixed in section 2 below.

## 1. Scope

The tuned CapsProm arm only, both panels, all ten seeds, as in version 2. The
matched CNN is not a control for orientation and is not read.

## 2. Tests, fixed here

Write `v` for a class capsule of a record and `u` for its unit vector. Squash is
radial, so the direction of `v` is the direction of the pre-squash vector `s`,
and its length is recovered by `||s|| = sqrt( ||v|| / (1 - ||v||) )`.

### 2.1 Does a fixed direction plus isotropic noise account for the spread?

Under `s = a*u0 + e` with `u0` fixed and `e` isotropic of constant scale, the
angle `θ` to `u0` satisfies `tan(θ) ≈ sigma*sqrt(D-1) / a`, so the product
`t = tan(θ) * ||s||` has the same distribution at every length. The statistic is
the median of `t` within each quartile of `||v||`, and the reported summary is
the ratio of the median `t` in the shortest quartile to the median `t` in the
longest. A ratio near 1 is what the noise reading predicts; no cut-off is fixed
for "near", and the ratio is reported with its value, per panel, capsule and
seed.

### 2.2 Does the direction of a long capsule carry the class?

Within the longest quartile of `||v||` of a capsule, the mean direction of the
records whose true class is promoter and the mean direction of the remaining
records are computed, and the angle between them is the statistic. Its reference
distribution is the same angle under 1000 random permutations of the true class
among those records; the observed angle is reported beside the 95th percentile
of that distribution. The same is computed for correct against incorrect records
whenever at least 30 of each are present in the quartile, and is omitted, not
relaxed, when they are not. This is a descriptive comparison against a
reference distribution; it is not a hypothesis test of the thesis and carries
no p-value.

### 2.3 Is the result an artefact of the reference direction?

The median angle of version 2 is recomputed against two further references: the
mean direction weighted by `||v||`, and the mean direction of the longest
quartile alone. All three are reported together.

## 3. Reading

- 2.1 near 1 and 2.2 at or below its reference distribution together support the
  reading that the class capsules carry a fixed direction per class, blurred by
  noise, and the thesis text must say so.
- 2.2 above its reference distribution shows the direction of a confident
  capsule carries the class, whatever 2.1 gives, and that is a finding about
  the representation.
- Any other combination is reported as it comes, without a story chosen
  afterwards.
- No control for how much dispersion the architecture and the squash produce
  with untrained weights exists in these arrays. Whatever the outcome, the text
  says that this is not controlled, since no test here distinguishes a property
  of the trained model from a property of the architecture.
- Nothing from this reading feeds any model, feature, seed or threshold
  decision.
