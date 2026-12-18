# Defense question rehearsal (presentations skill, step 9)

Likely committee questions, grouped by the concern behind them. Each answer follows
the skill's shape: acknowledge, give the specific evidence, bound the claim. "B" points
to the backup slide that carries the detail. Answers that depend on Experiments 1-14
are marked **[pending]** and must be rewritten once the results exist.

Facts come from the thesis text (chapters 2, 4, 7, 9, appendices); section and table
numbers follow `docs/thesis/main.aux`.

## Audience

A mixed committee: computer scientists, who will press on method, statistics and
architecture, and bioinformaticians trained in biology, who will press on labels,
negatives, promoter biology and what the model has learned. Each side may not know the
other's vocabulary, so every answer defines its one technical term in a clause:

| Term | For biologists | For computer scientists |
|---|---|---|
| MCC | correlation between prediction and true label: 0 is chance, 1 is perfect, robust when one class is larger | — |
| capsule | a group of neurons whose output vector's length says "pattern present" and whose direction is meant to say how it appears | — |
| homology partitioning | similar sequences are kept on the same side of the train/test split | — |
| σ⁷⁰, −35/−10 hexamers | — | the bacterial housekeeping factor and the two short sequence boxes it binds, about 17 bp apart |
| TSS | — | the first transcribed base; windows are placed relative to it |
| GC-matched negative | — | a genomic window with the same G+C count as its promoter, so composition alone cannot separate the classes |

Questions 25-31 below are the ones the biology side is most likely to raise; 32-37 the
computer-science side's beyond those already listed.

## Credibility: how do you know this is true?

### Data and leakage

1. **How do you know the test sets are clean?**
   Every dataset is re-split by homology partitioning. Records joined by MMseqs2
   alignment (identity and coverage ≥ 0.80), by a Hamming distance of at most 20 % of
   the window on either strand, or by genome overlap form one group. Whole groups go
   to the test partition (20 %) or to one of five inner folds, and no edge crosses a
   partition (B: homology partitioning). On the corrected earlier scope, 96 of 35,991
   test sequences (0.27 %) were within eight substitutions of a training sequence,
   and none of an opposite-label one (B: near-duplicates).

2. **Why did you discard the published splits? Other papers used them.**
   In the earlier processed files, 98.09 % of test rows were exact copies of training
   rows, and 1,348 sequences carried both labels (slide 5, thesis Table 12). Results on
   those splits measure memorization; they are kept only as historical records.

3. **Your negatives differ by source. Isn't the model learning how negatives were made?**
   That is the risk, and the design treats it as a factor instead of hiding it. Each
   source's construction is documented (slide 4). The reconstructed datasets add a
   second, uniform negative type: one genomic GC-matched window per positive. Results on
   the two types are reported separately and never pooled (B: GC-matched negatives).

4. **Does GC matching prove the negative is not a promoter?**
   No. It removes the composition shortcut but cannot prove a genomic window is
   inactive; the thesis states this as a construct-validity threat (Section 9.2). The
   negative lies more than 100 bp from any known TSS, which reduces, but does not
   exclude, unannotated promoters.

5. **Why match only on G+C? Why not CpG, repeats or genic fraction too?**
   Because a compositional confound is answered here by an evaluation reference, not by
   a tighter construction rule. Each extra matching axis shrinks the pool of admissible
   windows, and in the smallest genomes the binding limit is the supply of disjoint
   genomic windows, not the existence of a matched candidate. The negatives are built on
   G+C, and the remaining composition is reported as a measured covariate: the CDS base
   fraction for prokaryotic windows, G+C with CpG observed/expected for eukaryotic ones.
   Genic fraction cannot even be matched in the eukaryotic sets, where almost every
   negative is genic. If pressed for numbers: the capacity was measured exploratorily
   and is not in the thesis.

6. **How do you know the TSS positions are right?**
   For all 36 prokaryotic datasets every positive was checked against a primary TSS
   map, with verified fractions that vary by dataset. For most of them that map is
   the source study's own, so the check confirms the window was cut at the published
   TSS, not that the TSS is real; eight datasets also match a map from another study.
   The two *B. subtilis* datasets have only a tiling-array map of about 22-nt
   resolution: about four in five positives lie within 22 nt of a mapped promoter,
   against about 2% by chance, but a shift of a few nucleotides would go undetected;
   this is the first listed limitation (slide 27).

7. **Why exclude GraphPro?**
   Its classes are confounded with strand, its raw files contain contradictory labels
   (1,345 conflicting sequences in the *E. coli* set alone), and one organism was
   mis-mapped. It fails the requirement that both labels have a defensible construction
   not proxied by metadata, so it stays exploratory (Section 7.3).

8. **And the Bhandari data?**
   It provides promoters only; its negatives are shuffles, which test sequence order
   at fixed composition, not discrimination from genomic background. It also showed why
   identity must be verified: the file distributed as plant is mouse (slide 13).

9. **Are the iPro-MP labels reliable?**
   Partly. An exploratory confident-learning diagnosis on training partitions flagged
   up to 13.9 % of negatives and 23.6 % of positives as suspect in the four
   lowest-scoring iPro-MP datasets, against at most 2.0 % and 5.1 % in high-scoring ones
   (B: iPro-MP labels). Confident learning alone cannot separate label noise from a weak
   model, so two checks followed. A capsule model flags largely the same records as the
   linear and boosted models, and in three of the four datasets the suspect positives
   lack the σ70 −10 box that the other positives carry. In *P. putida* an independent
   TSS map built from RNA sequencing confirms the positives as true start sites, most of
   them antisense or inside genes and without a σ70 signal; its low score reflects a
   mixed positive class, not mislabeled records. No test partition was read.
   If asked whether noise-robust training helps: an exploratory pilot on the four noisy
   and three clean iPro-MP datasets tried three predeclared losses (label smoothing,
   dropping the highest-loss rows, half weight on intergenic negatives). None raised
   inner-validation MCC by 0.01 on any noisy dataset; dropping rows cost two clean
   datasets about 0.025, and half weight traded missed promoters for intergenic false
   positives. Validation labels carry the same noise, so this null is weaker evidence
   than a gain would have been (B: iPro-MP labels).

10. **Why not compare with the released iPro-MP model?**
   80.3 % of the iPro-MP test records are in its released training data, so its score
   would measure recall of training data. External baselines are retrained from scratch
   on this thesis's partitions instead (B: iPro-MP labels).

### Method and statistics

11. **CapsProm is tuned and CNNProm is not. Isn't the comparison unfair?**
    Yes, it is asymmetric, and the thesis says so (Sections 7.3 and 9.2). CNNProm keeps
    its published architecture because that is the claim being tested against.
    Experiment 3 compares the tuned CapsProm with a parameter-matched CNN that inherits
    its selected configuration, and Experiment 4 measures the gain of the search over
    the reference architecture. Together they separate capsules from search
    (B: model fairness). **[pending: the size of each effect]**

12. **Why MCC?**
    It uses every cell of the confusion matrix and stays informative under class
    imbalance, and the iPro-MP datasets have twice as many negatives as positives.
    Secondary metrics (ROC-AUC, average precision, calibration) are reported as
    exploratory so that correlated metrics do not inflate claims (Section 7.7).

13. **Why test across clusters instead of datasets?**
    Datasets from the same strain, species or source pool are not independent. The 36
    prokaryotic datasets form 24 clusters; each cluster contributes one median effect,
    so the largest sources cannot dominate (slide 12, Section 7.8).

14. **Ten seeds on one split: aren't you overstating precision?**
    Seeds measure training variation on a fixed dataset, not biological replication,
    and are never treated as independent observations. Within a dataset the effect is
    the median of seed-paired differences, with a 10,000-resample paired bootstrap
    interval; across datasets the unit is the cluster (B: statistics).

15. **Is 24 clusters enough for a Wilcoxon test?**
    The protocol requires at least ten; 24 is enough for the prokaryotic tests. The five
    eukaryotic datasets form three clusters, so their results are descriptive only.
    Effect sizes and win–tie–loss counts accompany every test.

16. **How do you know you did not tune the protocol to the results?**
    Every change was fixed in a new versioned configuration before any test prediction
    it affects, and earlier results were kept unchanged as historical. The test
    partition is opened once, after selection, and test outcomes never feed feature
    selection, early stopping, thresholds or calibration (Section 7.10; codes and run
    identifiers in Appendix "Traceability").

17. **Your results differ from the published CNNProm numbers. Why?**
    The reimplementation differs on purpose: homology-partitioned folds instead of a
    random 70/10/20 split, epoch selection by inner-validation MCC, ten seeds, PyTorch.
    Its results are therefore not comparable with the published values, and the thesis
    says so (B: protocol deviations).

## Relevance: why this, why now?

18. **Why capsule networks for promoters at all?**
    A capsule is a vector whose length encodes the presence of a pattern and whose
    orientation is meant to keep how it appears; routing lets lower-level patterns vote
    for the class they agree with. Promoter elements are short motifs whose arrangement
    matters, which pooling discards. Whether this helps is the hypothesis, tested
    against CNNProm and isolated from the stem by Experiment 3. The answer is yes, and it
    is modest: the tuned CapsProm is ahead of CNNProm by a median cluster effect of
    +0.033 MCC, with a 95 % cluster-bootstrap interval of 0.021 to 0.041, positive in all
    24 dependency clusters and ahead on 29 of the 30 primary datasets. Three hundredths of
    MCC is the size of the claim, and the two models find the same datasets hard.

    If pressed on the routing half of the motivation, concede it. Experiment 5 replaces
    dynamic routing with uniform coupling and finds no difference at the output: the
    inner-fold median moves 0.0006 and the test median -0.0007, with an interval that does
    not exclude zero on the positive side. The mechanism does operate — the coupling
    coefficients of the final models leave the uniform value — but it does not matter for
    the score. The second class capsule, introduced so that primary capsules could
    distribute their coupling between competing destinations, therefore reads better as an
    output structure, two lengths compared under the margin loss, than as the means to a
    routing effect (discussion, “Comparison With Prior Work”). The published single-capsule
    model was not trained under this protocol, so that is a statement about mechanism and
    not about accuracy.

    If pressed on the orientation half of that motivation, concede it rather than
    defend it. The thesis reads the class-capsule directions on two test panels
    (discussion, “What the class capsules hold”) and finds them nearly
    fixed on CDBProm *Anabaena* sp., where the model scores well, with no class
    information this reading detects; they vary and carry the class on iPro-MP 15
    *P. putida*, where it scores poorly. So on the panel where the model works, the
    capsules behave almost as two scalars and the orientation argument is not what
    is paying off. Two panels cannot say whether that tracks accuracy or the many
    other things that differ between them. The motivation for the architecture
    therefore rests on the comparison against CNNProm, not on this reading.

19. **What is new relative to your 2022 CapsProm article?**
    The basic two-class-capsule CapsProm replaces the published single-capsule version,
    and the comparison now runs on rebuilt, leakage-controlled data with a protocol
    fixed in advance. The data contributions (rebuilt datasets, leakage audit, identity
    check) stand regardless of the model result.

20. **If the capsule network does not win, what does the thesis contribute?**
    The protocol, the 41 audited datasets with two negative types, the evidence that
    earlier benchmark splits were unusable, and the identity-verification procedure. A
    negative result under this protocol is itself informative, because earlier positive
    results rested on leaking splits. **[pending: frame with the actual result]**

## Scope: how far does it reach?

21. **Does it work genome-wide?**
    No claim is made. Every input is a fixed 81-bp or 251-bp window around an annotated
    TSS; genome-wide scanning and promoter elements outside the window are out of scope
    (Section 9.2, external validity).

22. **Does it hold for eukaryotes?**
    Experiment 13 reports it descriptively: five datasets in three clusters, and their
    negatives are gene-body fragments, which confounds promoter with gene-body
    composition; the confound is measured, not removed. **[pending]**

23. **Does homology partitioning remove all dependence?**
    No. It removes near-identical sequences up to the partitioning threshold; more
    distant homology remains a possible source of dependence, listed as a limitation
    (slide 27).

24. **What would you do next?**
    Evaluate the excluded sources once their labels can be verified, audit homology
    beyond the near-duplicate threshold, run confirmatory tests of the exploratory
    variants on new data, and relate capsule activations to known promoter motifs
    (Section 10.3).

## Biology: what does the model see?

25. **Does the model learn the −35 and −10 boxes, or a shortcut?**
    That is exactly what Experiment 8 measures: substitution sensitivity per window
    position for the tuned CapsProm, CNNProm and the parameter-matched CNN. A model
    that relies on the core promoter should be most sensitive around −35 and −10; a
    model that relies on how negatives were built will be sensitive elsewhere or
    spread out. **[pending: the profiles]** (B: promoter window)

26. **Bacterial promoters are recognised by several σ factors. Do you separate them?**
    No. The sources label promoter versus non-promoter, not σ class, so the positive
    class mixes whatever σ factors each source's promoters use. Alternative σ factors
    recognise different sequences (Section 2.1), so a per-σ analysis would need labels
    the sources do not provide; it is outside the scope.

27. **Why an 81-bp window from −60 to +20?**
    It is the window of the sources, and it covers the core σ⁷⁰ elements (−35, −10,
    the extended −10, the UP element upstream of −35) and the start of the transcript, but not
    every regulatory site such as distant activator sites (Section 2.1). Records of
    another length are excluded, never cropped or padded.

28. **Genomes differ widely in GC content. Doesn't that drive the predictions?**
    It could, which is why the reconstructed negatives are GC-matched within the same
    assembly, contig and strand (at most 4 G or C bases apart), and why the classical
    baselines include global GC and GC skew as features: if composition alone sufficed,
    they would show it (B: GC-matched negatives). **[pending: Experiment 1 on the eligible
    scope]**

29. **Promoters cluster; genes have several TSSs. Can a negative contain a real promoter?**
    The reconstructed negative lies more than 100 bp from any known TSS and outside the
    source negatives, which excludes annotated promoters but not unannotated ones. The
    label-noise diagnosis suggests unannotated promoters among intergenic iPro-MP
    negatives (question 9); halving their training weight raised recall but raised their
    false-positive rate about as much, so it moves the errors rather than removing them.
    Overlapping positive windows fall in the same homology group
    through genome overlap, so they cannot straddle the split.

30. **Where do the TSS annotations come from, and how good are they?**
    From each source's curation; the anchor was checked against a primary TSS map,
    mostly the source study's own, for all 36 prokaryotic datasets (question 6). The
    thesis does not re-annotate
    TSSs; reconstructed datasets re-read the window from the genome at the declared
    coordinate.

31. **Would a biologist use this to annotate a new genome?**
    Not yet. The model classifies a window already placed at a candidate TSS; scanning a
    genome needs a scan strategy, calibration of false positives at genome scale, and
    validation the thesis does not attempt (question 21).

## Computer science: architecture and engineering

32. **Why not a Transformer or a DNA language model?**
    Experiment 14 compares a fine-tuned DNA-BERT and two later capsule variants with the
    tuned CapsProm, as exploratory. The confirmatory question is capsules against the
    published CNN baseline. **[pending]**

33. **Does dynamic routing matter, or would uniform coupling do?**
    Experiment 5 replaces dynamic routing with uniform routing in the tuned CapsProm,
    keeping everything else fixed. Exploratory reading, from the inner folds of a run made
    before the protocol was final: equivalent. Over 30 datasets the median paired difference
    in validation MCC, dynamic minus uniform, is +0.0006 (range -0.0026 to +0.0058), within
    the 0.01 margin, although only the dynamic arm was tuned. The learned coupling
    coefficients stay close to uniform (median mean deviation from 1/2 of 0.0037).
    **[pending: the definitive run]**

34. **What does the capsule network cost?**
    Efficiency is a predeclared outcome: encoding, training and inference time and peak
    memory, one warm-up then three timed runs on the same hardware (Section 7.7).
    **[pending: the numbers]**

35. **Can someone reproduce this?**
    Every experiment is a versioned configuration with dataset hashes and seeds
    (13, 29, 42, 71, 101, 137, 173, 211, 251, 293), tracked in MLflow; run identifiers
    are listed in the traceability appendix.

36. **Capsule networks are known to be hard to train. Was training stable?**
    Not at first. Some capsule fits ended as degenerate fits, which predict one class for
    every window. They came from dynamic routing: the routing sums the votes of hundreds to
    thousands of primary capsules unscaled, so the class capsules saturate the squash, its
    gradient vanishes, and training stalls. CNNProm never showed this. The model now divides
    that sum by the square root of the number of primary capsules and trains at twice the
    selected learning rate. In exploratory inner-fold refits of the tuned models, the
    degenerate fits fell from 11 of 1,800 to 0 of 1,800. The tuned configurations were selected
    before the fix and refit with it, a stated limitation. The reference CapsProm runs as
    published, without the fix, to reproduce the 2022 article. For the variants where the
    plateau remains, the remedy is a patience rule that counts only after the validation MCC
    leaves zero, and it has been tested rather than assumed: the 16 fits that had ended
    degenerate were retrained under it with the same data and seeds, and all 16 left the
    floor, reaching validation MCC of 0.40 to 0.71. They are 13 distinct trajectories, since
    two block variants coincide in each seed, and the reading holds on those as well. Going
    further, to predict from the first three epochs which fit will degenerate, did not work:
    on a held-out pilot the best rule caught 40 of 43 degenerate fits but raised false alarms
    on 3.4 % of the healthy ones against a 2 % budget fixed before the reading, so no
    early-restart rule was drafted and the patience rule stands on its own.
    In the confirmatory runs no capsule model has collapsed: the search-gain, routing-ablation
    and token-representation experiments each state that no run of either arm reached an MCC of
    zero (Sections 8.3.3, 8.4.1 and 8.4.2), and no final model of the tuned CapsProm or of
    CNNProm has. The one arm that did is not a capsule model: in Experiment 3 eight of the 300
    final models of the matched CNN on the primary datasets predicted every test sequence as a
    non-promoter, one seed each on eight datasets, and 11 of 360 over all 36 datasets. Nine of
    those eleven come from saturation of its normalized-sigmoid head, which sends the score to
    a ceiling near 0.5 while the ranking stays normal, so the threshold, not the learning,
    produces the zero; the other two are stalled training. The protocol scores such runs as
    they are, and read without the eight the contrast does not change (median cluster effect
    +0.016, positive in 21 of 24 clusters).
    **[pending: the remaining experiments, as their readings come in]**
    (B: degenerate fits)

37. **Are the capsules larger than they need to be?**
    For the Efficient CapsProm variant, yes. A search over the size of the primary and
    class capsules took the configuration with the fewest parameters whose validation MCC
    was within 0.01 of the best. It was then refit against the earlier selected
    configuration, paired by dataset and seed. Exploratory reading, from the inner folds of
    the three pilot datasets with seeds 42 to 44: the smaller model has 36 to 63 % fewer
    parameters, and the median paired difference in validation MCC, smaller minus earlier,
    is +0.003 (*C. pneumoniae*), +0.012 (*E. coli* σ⁷⁰) and +0.014 (*P. putida*). Seeds
    43 and 44 alone give -0.008 to +0.014, still within the 0.01 margin. None of the 90
    refits was a degenerate fit. No test partition was read, so this is a pilot reading,
    not a performance claim. **[pending: whether the definitive protocol adopts the smaller
    capsules]** (B: capsule size)

## Delivery reminders

- Acknowledge first ("That is a fair challenge"), then the number and its source, then
  the boundary. Never defensive, never generic ("standard practice").
- Questions 11, 18 and 20 (computer science) and 3, 25 and 28 (biology) are the most
  likely to be pressed; rehearse them aloud.
- Answer a biologist in sequence terms (boxes, positions, genomes) before model terms;
  answer a computer scientist in model and statistics terms before biology.
- Keep the conclusion slide up during questions.
