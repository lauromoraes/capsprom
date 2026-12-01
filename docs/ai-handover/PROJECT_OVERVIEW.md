# Project Overview

## Scientific purpose

CapsProm is a doctoral research codebase for binary promoter prediction with capsule networks: 81-nt prokaryotic windows under a confirmatory protocol, and 251-nt eukaryotic windows under a descriptive one. It compares searched CapsProm configurations with cheap references (G0), the published CNNProm (G1), a matched CNN that removes the capsules (G2a), and a global CNN (G2b), under reproducible data, tracking, and statistical contracts.

## Questions (`specs/modeling_methodology.md`)

- **E3 (primary):** locally, does the best CapsProm beat the published CNNProm?
- **E6 (primary):** does data from other organisms help beyond the target's own data?
- **E4, E5, E7 (secondary):** what capsules add beyond their stem; what the search buys over the reference and the cheap floor; zero-shot generalization.
- **E15 (secondary family):** does one CapsProm architecture serve every organism, against an equally searched CNN (E16)?
- Ablations and pilots (E8 to E10, pilots P to S) probe routing, representation, and fusion.

## Hypotheses

- **Untested central hypothesis:** capsules capture motif relationships that a CNN of matched stem does not.
- Inner-fold evidence so far is exploratory and does not settle any hypothesis; no test partition has been read under protocol v6.

## Scientific boundaries

- Test outcomes never select features, models, epochs, thresholds, or execution policy.
- Exact-sequence cleanliness does not prove label validity.
- Variants need new model identities and contracts.
- GraphPro resumes only by a new explicit decision.

Canonical sources: `specs/project_spec.md`, `specs/modeling_methodology.md`, `specs/model_group_selection_protocol_v2.md`, `docs/project_brief.md`, `docs/qualification_context.md`.
