# Defense storyboard (presentations skill, steps 1-4)

## 1. Purpose and audience

- **Question**: does a capsule network tuned per dataset predict promoters better than
  CNNProm when both are trained and tested under a leakage-controlled protocol?
- **Audience**: PhD examining committee of computer scientists and bioinformaticians
  trained in biology; a scientific room that checks method, uncertainty and data
  provenance, but must follow the argument in one pass. Each side's terms are defined
  for the other on the slide or aloud (MCC on slide 6, σ⁷⁰ boxes on slide 3); the
  question rehearsal is in `qa_rehearsal.md`.
- **Context**: thesis defense, 50 minutes plus questions; language English.
- **Stakes**: high; the committee judges rigour and contribution.

## 2. Key message

Promoter predictors can only be compared on rebuilt, leakage-controlled data, and on
that data [the tuned CapsProm result, pending Experiments 2 and 9].

## 3. Data and evidence

- Available now: the earlier-scope audits (98.09 % test overlap, 1,348 label
  conflicts), the eligible scope (36 + 5 datasets, 24 clusters), the near-duplicate
  sensitivity audit, the benchmark-identity case (mouse file named plant), the
  historical classical reference (median paired MCC difference 0.0574).
- Pending: every result of Experiments 1-14 on the eligible scope.
- Caveats: historical numbers come from a superseded scope that included GraphPro;
  they are exploratory.

## 4. Insight hierarchy

- **Primary**: [Experiment 2 and 9 result, pending].
- **Supporting**: the earlier benchmark files could not support any comparison; the
  rebuilt scope removes exact and near-duplicate leakage; inference runs on
  dependency clusters, fixed before any test prediction.
- **Context**: promoter task, sources and their negative sets, CapsProm architecture.
- **Cut / backup**: GraphPro strand confound details, EPD reconstruction, efficiency
  outcomes, calibration measures.

## 5. Narrative outline

| Beat | Content | Chart |
|---|---|---|
| Hook | 98 % of earlier test rows also occur in training | bar per source |
| Conflict | sources build negatives differently; datasets are not independent | table, cluster counts |
| Insight | [CapsProm vs CNNProm per cluster, pending] | per-cluster effect dot plot |
| Resolution | contributions, limits, conclusions per research question | three blocks |

## 6. Opening frame

Problem → Question → Goal.

## 7. Call to action

The committee should conclude that the protocol supports the claims it makes, and
judge the capsule-network result on cluster-level effects.

## Slide list (job · sentence title · layout)

| # | Job | Title | Layout |
|---|---|---|---|
| 1 | Point | Promoter predictors are compared on data that cannot support the comparison | three blocks |
| 2 | Context | Promoter prediction labels a DNA window around the transcription start site | schematic |
| 3 | Context | Each source builds its non-promoters differently | table |
| 4 | Risk | 98 % of earlier test rows also occur in training | chart centre |
| 5 | Point | Hypothesis: a tuned capsule network beats CNNProm under one protocol | statement |
| 6 | Context | Five research questions, fourteen experiments | table |
| 7 | Context | Every dataset is rebuilt from source files by one traceable pipeline | schematic, built |
| 8 | Proof | The eligible scope keeps 41 datasets whose classes are both audited | chart + text |
| 9 | Proof | After correction, 0.27 % of test sequences have a near neighbour in training | chart centre |
| 10 | Context | Two negative-set types answer two different questions | two blocks |
| 11 | Proof | The 36 prokaryotic datasets form only 24 independent clusters | statement |
| 12 | Risk | A benchmark's identity must be verified, not read from its name | statement |
| 13 | Context | CapsProm scores a class by the length of a capsule | schematic, built |
| 14 | Context | Four model families are compared under the same protocol | four blocks |
| 15 | Point | Only analyses fixed before any test prediction support the conclusions | four blocks |
| 16 | Context | Model selection never sees the test partition | schematic |
| 17 | Context | Effects are summarised per cluster, then tested across clusters | flow, built |
| 18 | Context | Transfer pre-trains on other clusters and fine-tunes on the target | schematic |
| 19 | Proof | Historical reference: XGBoost exceeds logistic regression on 21 of 25 datasets | dumbbell |
| 20-25 | Proof | one slide per experiment group, titles pending | planned chart, empty |
| 26 | Risk | Four limits bound what the results can claim | list |
| 27 | Impact | The thesis leaves a protocol, rebuilt data and an identity check | three blocks |
| 28 | Point | Conclusions answer the five research questions | list, pending |
| B1-B5 | backup | integrity policies, experiments, statistics, near-duplicates, historical baseline | tables |
