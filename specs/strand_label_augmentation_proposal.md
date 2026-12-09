# Strand-swapped label augmentation (proposal, data pilot V)

## Status

Drafted 2026-12-03 at the owner's request ("Rascunhe a proposta desse piloto de dados"), from
the option set aside in `specs/oriented_rc_capsule_proposal.md` section 10.4. The design, the
contract, and a release were approved in turn (below), and the pilot has run and been read out.

Owner decisions of 2026-12-03 (R-543, "Aceito as recomendações da seção 8"): the pilot R
trio; seeds 42 to 46; the divergent-TSS exclusion as drafted; all four arms as drafted; the
pilot runs after pilot U. The design is approved. A data change needs a new versioned build and contract
(`specs/data_provenance_policy.md`); every gate stays closed until the owner answers section 8.

The contract, `configs/modeling_pilot_v_v1.yaml`, is approved (R-660; drafted R-656); the owner answered its five questions (R-658):
the source of the opposite-strand TSS annotations, loss weighting (R-651 saw collapses at an
unweighted loss), reuse of pilot U's U0 and U1 as V0 and V3, a collapse guard, and the host.

Run and readout. The release (`configs/modeling_pilot_v_v1_release_v1.yaml`, R-680) ran on
homegpu01: both equivalence checks against pilot U passed, and 150 of 150 fold jobs completed
after one infrastructure restart (R-681, R-682). Readout (R-688): V1 is not a candidate.
V1 − V0 reaches +0.01 on no dataset and falls below −0.01 on C. pneumoniae (−0.042) and E. coli
(−0.031); V2 − V3 falls below −0.01 on all three datasets, and no arm has a collapsed fold. The
models learned to reject the reverse complement of positives (median share 0.48 → 0.92 on
C. pneumoniae), and that cost validation MCC. The augmentation does not go into the lock, and no
further stage is planned.

## 1. Question

Pilot R's RC augmentation (R1) flipped a positive window and kept the label "promoter", which
teaches that orientation does not matter; it lost 0.05 to 0.12 MCC (F-226). Pilot V asks: **does
training on the RC of each positive labeled as a promoter on the opposite strand help the
model learn oriented promoter syntax?** Evaluation stays the original task.

## 2. Construction

- **Two outputs.** For a window `x`: `p+` (a TSS-anchored promoter on the given strand) and
  `p−` (the same on the opposite strand). An original positive is `(1, 0)`, its RC `(0, 1)`;
  an original negative is `(0, 0)` and so is its RC, unless a known TSS makes it otherwise
  (section 4).
- **The task is then exactly RC-equivariant:** `p−(x) = p+(RC x)`. With an RC-equivariant
  body (R2, `CapsPromRC`) this holds by construction, so one network with a single score head
  suffices: `p+(x)` from `x` and `p−(x)` from `RC x`. The augmentation adds, per training row,
  the RC read as a negative for `p+` when the row is a positive.
- **Only training rows of `train(D)` are augmented.** Validation and test rows are scored on
  `p+` as given, so the metric and the comparison with every earlier result are unchanged.

## 3. Arms

At the G3 lock with F1 (the current protocol):

| Arm | Training rows | Role |
| --- | --- | --- |
| V0 | as given | Anchor |
| V1 | + RC of positives labeled negative for `p+` | The augmentation |
| V2 | as V1, on `capsprom_rc` with the oriented head (R2) | Augmentation plus equivariant body |
| V3 | `capsprom_rc` as given (R2) | Control for V2 |

Primary reading V1 − V0; secondary V2 − V3 and the collapse rate per arm.

## 4. Label risks

- **Divergent promoters.** Warman et al. (2021) find that 19% of E. coli TSSs have an
  opposite-strand TSS 7 to 25 bp away, mostly 18 bp. The RC of such a positive holds a real
  promoter, though not anchored at the window's TSS position. The draft proposes to drop from
  the augmentation any positive with an annotated opposite-strand TSS within 25 bp, where the
  dataset has TSS coordinates, and to report how many rows that removes.
- **Negatives.** Every CNNProm E. coli and B. subtilis negative is an opposite-strand CDS
  window (F-129). V1 adds negatives that differ from positives only in orientation, which
  should weaken the CDS-strand shortcut; the R-430 diagnostic (score of a row against its RC)
  is reported for V0 and V1 to check it.
- **Class balance.** V1 doubles the negatives drawn from positives. The draft keeps the loss
  unweighted and reports the training prevalence; a reweighting is an owner choice.

## 5. Readings

- Paired 5-fold mean validation MCC on `p+`, median over seeds, per dataset (pilot R form).
- The R-430 diagnostic by class.
- Training rows added and dropped (section 4) per dataset.

Inner-validation readings only; no test partition is read.

## 6. Decision rule (proposed)

V1 is a candidate training-data rule if V1 − V0 ≥ +δ (δ = 0.01) on at least two of three
datasets and below −δ on none. Adoption would apply to every later model under a new
versioned training contract.

## 7. Work needed

- A deterministic RC-with-label transform in the training data path (no new files on disk:
  the RC is computed from the stored rows, so the build hash does not change; the contract
  records the transform).
- The divergent-TSS exclusion list per dataset, hashed and logged in `docs/provenance/`.
- Tests: the transform is exact, validation rows are untouched, exclusions apply.

## 8. Questions for the owner

1. Datasets: the pilot R trio (recommended, to compare with R1) or the recon pilot trio.
2. Seeds: 5 (recommended).
3. The divergent-TSS exclusion (section 4): adopt as drafted, or keep every positive.
4. Whether V2 and V3 join, or V runs on the lock only (V0, V1) first.
5. Order against pilot U; recommended after it, since V2 reuses its code path.
