# Methodology

## Confirmed protocol

The active protocol is `configs/evaluation_protocol_v6.yaml` with its execution successor `configs/evaluation_protocol_v6_execution_v1.yaml` (eight evidenced gates true; `confirmatory_ranking_enabled` and `test_evaluation_enabled` false). Specifications: `specs/statistical_evaluation_protocol.md`, `specs/modeling_methodology.md`, `specs/model_group_selection_protocol_v2.md`, `specs/seed_policy.md`.

- Primary metric: MCC at threshold 0.5; secondary metrics are reported beside it.
- Selection: five homology-grouped inner folds of the training partition; never the test.
- Run seeds: 13, 29, 42, 71, 101, 137, 173, 211, 251, 293; grid and search trials use seed 42 (D4).
- Final fits on all training rows, strategy A primary and C as sensitivity.
- Dataset effect: median of seed-paired MCC differences; unit: dependency cluster (dependency manifest v5); test: two-sided Wilcoxon signed-rank; Holm families per M-16.
- Every 81-nt test report carries the GC-only and CDS-only references descriptively.
- Failed seeds are reported, not replaced; folds and seeds are not independent observations.

## Model groups

G0 (logistic regression and XGBoost on k-mer 3 plus GC and skew, per-dataset grid), G1 (published CNNProm), G2a (matched CNN: CapsProm stem with the CNNProm head), G2b (global CNN, E16), G3 (CapsProm searched in a frozen space, K = 50 per dataset with Optuna TPE). Each group contract pins its training contract and adds only its space, budget, and selection rule.

## Comparison kinds

Reproduction (`orig-pub`), common-protocol comparison (`orig-common`), and ablation answer different questions and are reported under their own names (`specs/modeling_methodology.md`, Part 1).

## Tracking and reproducibility

Each run keeps contract, release, data, and fold hashes, the code commit, environment, threads and host, seeds, metrics, and MLflow run IDs in its own SQLite store per study and host. Ledgers and plans are rewritten atomically after each fit. Code reaches hosts as an LF `git archive` of a pinned commit.

## Interpretation rule

Label results as development, exploratory, or confirmatory. Inner-fold results are never external performance, and every run so far is exploratory.
