# Nomenclature Standard

This standard fixes the terms used in the thesis, reports, and chat. It complements
[glossary.md](glossary.md), which translates internal codes; this file decides which words
the thesis uses. Internal codes never appear in the thesis text (see `AGENTS.md`).

## Principles

1. **Established term first.** Use the term the bioinformatics or deep learning literature
   already uses, with its citation, before coining one.
2. **One concept, one term.** Pick one term per concept and use it everywhere; synonyms are
   listed below as terms to avoid.
3. **Coined terms are defined once.** A project term with no literature equivalent is defined
   at first use in the thesis and listed here as "project term".
4. **No process jargon in the thesis.** Contract, release, gate, lock, smoke test, version
   numbers, and machine names belong to the repository, not to the text.
5. **No collision with standard meanings.** A term that already means something else in the
   field is not reused (e.g. "canonical", "zero-shot").

## Models

| Concept | Thesis term | Notes |
| --- | --- | --- |
| Basic CapsProm of this thesis, with two class capsules (non-promoter and promoter) | CapsProm (reference architecture) | "CapsProm" alone means this architecture (owner decision, 2026-12-05) |
| Capsule model of Moraes et al. (2022, `moraes2022capsprom`) as published, with one class capsule | published single-capsule CapsProm | Cite at first use; never "CapsProm-1C" in the thesis |
| CapsProm after per-dataset hyperparameter search | tuned CapsProm | |
| One CapsProm configuration for every organism | global CapsProm | |
| CNN of Umarov and Solovyev (2017) | CNNProm | State once that every CNNProm result is from this project's reimplementation, trained under the common protocol; "published CNNProm results" only for numbers taken from the paper |
| CNN derived from tuned CapsProm with the same stem and parameter budget | parameter-matched CNN | Standard ablation control |
| CNN searched under the CapsProm budget | tuned CNN (global CNN when one configuration serves all) | Never labeled CNNProm |
| Logistic regression and XGBoost on k-mer and GC features | classical baselines | Not "floor" |
| Logistic regression and XGBoost on one-hot or sub-window k-mer features | classical models with positional features | Owner decision, 2026-12-13; never "classical baselines", which names G0 only |
| New capsule variants proposed in the thesis | A-CapsProm, SparseCapsProm | Named contributions; spell out at first use ("attention-enhanced CapsProm (A-CapsProm)"); no collision found in the literature |
| CapsProm with the tuned stem, depthwise-separable primary capsules, one-pass attention pooling over the primary capsules in place of dynamic routing, and a learned gain per class (part of the changes of Mazzia et al., 2021) | attention-pooling CapsProm | Descriptive name (owner decision, 2026-12-08); define once at first use. The repository's "Efficient CapsProm" (S2g) is the same model; not used in the thesis, where it would suggest an efficiency claim and a faithful Efficient-CapsNet |
| Ablation arms and pilot variants | Described by the change: "CapsProm with uniform routing", "CapsProm with self-attention routing (Mazzia et al., 2021)" | No coined names for arms |

## Capsule and network components

Follow Sabour et al. (2017) and Mazzia et al. (2021).

| Thesis term | Avoid | Notes |
| --- | --- | --- |
| primary capsules | | |
| class capsules | digit capsules, output capsules | "Digit" belongs to MNIST |
| prediction vectors (votes) | | Sabour's û_{j\|i}; "votes" follows Hinton et al. (2018) |
| dynamic routing (routing by agreement) | | |
| coupling coefficients | | |
| squash function, margin loss, reconstruction decoder | | |
| exponential squash (Xi et al., 2017) | exponential activation, exp squash | Capsule nonlinearity `(1 − e^{−‖s‖}) s/‖s‖`, adopted by Mazzia et al. (2021); cite `xi2017capsule` |
| exponential first-layer activation (Koo and Ploenzke, 2021) | exponential squash, exp activation | Cite `koo2021improving`; elementwise `exp` on the first convolution's outputs; not a capsule nonlinearity; never shortened to "exponential activation" when the exponential squash appears in the same chapter |
| motif capsules (motif layer) | motif caps, intermediate capsules, hidden capsules | Project term for a capsule layer between the primary and the class capsules, routed from a (dilated) window of primary capsules so one capsule can span two promoter elements; define once; the exploratory design is the "motif-capsule pilot" |
| self-attention routing | | Mazzia et al. (2021) |
| uniform routing | | Ablation: equal coupling coefficients, no iterations |
| stem | trunk | Convolutional layers before the primary capsules; term from He et al. (2016, 2019); define once |
| reverse-complement (RC) equivariant | strand-invariant model | Shrikumar et al. (2017); Mallet and Vert (2021); "invariant" only for invariant outputs |
| degenerate fit (constant predictor) | fold collapse, capsule collapse | Project term; defined as a fit whose best validation MCC is 0 because it predicts one class |

## Data

| Concept | Thesis term | Avoid |
| --- | --- | --- |
| A train/test dataset from one source and organism | dataset | pair, dataset identity |
| Whether a dataset is the organism its name says | organism identity (of a dataset) | identity alone |
| Datasets as released by a source publication | published datasets (CDBProm, CNNProm, GraphPro datasets) | orig, released condition |
| Datasets rebuilt from TSS coordinates and genomes | reconstructed datasets | recon |
| Conversion of source files to one record schema, without altering sequences | harmonization | canonicalization (repository names keep it) |
| Locating each harmonized record on its reference assembly: declared coordinates checked, then exact search on both strands, then alignment for the rest | coordinate mapping (to the reference assembly) | B1–B4, B2/B3 mapping (repository stage codes); liftover (means converting coordinates between assemblies) |
| Records after the declared cropping, collision, deduplication, and ACGT-only filters | harmonized datasets | canonical (collides with canonical k-mers, canonical promoters, and canonical TSSs); "canonical" stays only in those biological or positional senses |
| Sequences over A, C, G, T only | ACGT-only sequences | strict-DNA |
| Fixed-length sequence around a TSS | 81-bp window (251-bp for eukaryotes) | 81 nt and 81 bp mixed; use bp throughout |
| Negative examples | non-promoter sequences; negatives; in a matched-pair construction, the positive and its matched negative | controls (as a noun for negatives), real negatives, biological negatives. "Control" stays only in "control experiment" and in its verb sense |
| Negatives provided by the source | source-provided negatives | source-negative, source-native |
| Genomic negatives matched in GC content | genomic GC-matched negatives | genomic controls |
| Shuffled positives | mono- or dinucleotide-shuffled negatives | shuffle controls |
| Negatives from coding sequences | CDS-derived negatives | |
| The kind of negatives in an evaluation | negative-set type | negative-control condition ("test panel" stays for the test set of one negative-set type) |
| Datasets within one source | within-source | intra-source |

## Splits, leakage, and dependence

Follow Whalen et al. (2022) and Teufel et al. (2023).

| Concept | Thesis term | Avoid |
| --- | --- | --- |
| Split that keeps related sequences (a promoter and its shuffle, an exact-sequence group, a near-duplicate component) in one partition | grouped split | group-safe split |
| Grouped split whose groups come from sequence similarity | homology partitioning (Teufel et al., 2023) | |
| Identical sequence in train and test | exact-sequence leakage | |
| Test sequence within h substitutions of a training sequence | near-duplicate (Hamming distance ≤ h) | Hamming neighbor without definition |
| Organisms grouped by relatedness for transfer | organism cluster | |
| Training records removed because they resemble a held-out cluster | cross-dataset exclusion list | exclusion ledger |
| Recomputation of a build's guarantees (provenance, exact loci, pairs that cross partitions or groups) by separate code that reads the build outputs and no model output | independent audit | gate, acceptance check, integrity check without "independent" |
| Dataset admitted to confirmatory analysis | eligible dataset | |

## Model selection and evaluation

Follow Bischl et al. (2023) for hyperparameter optimization and the Optuna vocabulary for search.

| Concept | Thesis term | Avoid |
| --- | --- | --- |
| Folds inside the training set used for selection | inner cross-validation folds | |
| Sobol run that sets search ranges | preliminary screening (space-filling design) | |
| Search ranges after screening | fixed search space | frozen space |
| One evaluated configuration | trial | |
| Configuration chosen by the search | selected configuration | lock, locked configuration |
| Training the selected configuration on the whole training set | final refit | final fit |
| Test set scored once after selection | held-out test set | |
| Train on other organisms, then fine-tune on the target | cross-organism transfer | |
| Score a model on a cluster absent from training | leave-one-cluster-out evaluation | zero-shot (means no task-specific training in the literature) |
| Predeclared analysis vs. hypothesis-generating analysis | confirmatory / exploratory (defined in thesis section 7.1) | developmental |
| Confirmatory analysis rerun under one altered assumption | sensitivity analysis | |
| Result on a superseded data scope; always exploratory | historical | legacy (for results) |
| Fixed analysis plan approved before test access | preregistered protocol | contract, release, gate |
| Check that the pipeline runs end to end | integration test | smoke test |
| Primary metric | Matthews correlation coefficient (MCC) | |

## Experiments

The thesis numbers experiments in the order it reports them and names each by its question,
e.g. "Experiment 2: tuned CapsProm against CNNProm". The list and labels are fixed in
Table `tab:protocol-experiments` (chapter 7); the mapping from internal codes is in
[glossary.md](glossary.md). Preliminary studies (E0 and the pilots) have no number. The
internal codes (E3, pilot Q, N0) appear only in the traceability appendix.

## Typography

- Models and tools upright: CapsProm, CNNProm, XGBoost, MMseqs2. Source names as published:
  CDBProm, GraphPro, iPro-MP, Promotech, EPD, RegulonDB.
- Organisms italic in full at first use, then abbreviated: *Escherichia coli*, *E. coli*.
- *k*-mer with italic *k*; PseKNC as in Chen et al. (2014); one-hot; GC content.
- Dataset file names and code in `\texttt{}` only in appendices.
- Abbreviations defined at first use and listed in the acronyms page.

## References

- Sabour, Frosst, Hinton (2017). Dynamic routing between capsules. NeurIPS.
- Hinton, Sabour, Frosst (2018). Matrix capsules with EM routing. ICLR.
- Mazzia et al. (2021). Efficient-CapsNet. Scientific Reports.
- Moraes et al. (2022). CapsProm: a capsule network for promoter prediction. Comput. Biol. Med. (preprint arXiv:2112.03710, 2021).
- Umarov, Solovyev (2017). Recognition of prokaryotic and eukaryotic promoters using CNNs. PLoS ONE.
- Shrikumar, Greenside, Kundaje (2017). Reverse-complement parameter sharing improves deep learning models for genomics. bioRxiv.
- Mallet, Vert (2021). Reverse-complement equivariant networks for DNA sequences. NeurIPS.
- Whalen et al. (2022). Navigating the pitfalls of applying machine learning in genomics. Nat. Rev. Genet.
- Teufel et al. (2023). GraphPart: homology partitioning for biological sequence analysis. NAR Genom. Bioinform.
- Bischl et al. (2023). Hyperparameter optimization: foundations, algorithms, best practices, and open challenges. WIREs DMKD.
- He et al. (2019). Bag of tricks for image classification with CNNs. CVPR.
