# Literature Pending Items

Maintained by the LiteratureCheck session. First sweep: 2026-12-11. **Nothing in this file has been verified
yet.** Every row records what the repository or a session transcript says; the state column only changes after
the primary source (publisher page, PubMed/PMC, DOI, arXiv or bioRxiv) has been opened.

States: `verified` (with the passage, table or figure), `divergent` (project text vs. source text),
`not found`, `pending PDF`, `pending` (not checked yet). Access: `open`, `paid`, `unknown`.
Priority: **high** = thesis text or a claim the thesis rests on; **medium** = specs or decisions;
**low** = background, drafts or uncited.

Sources of this sweep: the four `.bib` files, `docs/thesis/**`, `docs/`, `specs/`,
`docs/provenance/research_log.md`, `docs/provenance/findings_register.md`, and session transcripts
(Explainability side chat "btw: Contribuição da tese" `local_5aa5b58c`, started by Explainability
`local_7fcd9e7c`; the thesis review in EDA `local_f49ea079`, register items V-nnn; Decoder review
`local_23946301`).

## PDF folder

PDFs of articles never enter git. They are stored in `literature/pdfs/`, named
`<firstauthor><year>_<shortkey>.pdf`; `.gitignore` ignores `/literature/pdfs/` (owner approval,
2026-12-11).

## Table 1. PDFs to download

One row per article. The owner downloads; LiteratureCheck does not bypass paywalls or CAPTCHAs.

| # | Reference (as recorded) | DOI / access link | Access | Requested by | Where used | Why the PDF is needed | Priority | Notes |
|---|---|---|---|---|---|---|---|---|
| P1 | Bondarenko, Tawalbeh & Oramas, "Analyzing the Explanation and Interpretation Potential of Matrix Capsule Networks", AIMLAI workshop at ECML PKDD 2023; published in CCIS (Springer, 2025), pp. 59-74 | 10.1007/978-3-031-74630-7_5; author copy https://webserver.idlab.uantwerpen.be/~joramasmogrovejo/papers/bondarenkoAl_EMCapsNetRepAnalysis_AIMLAI23.pdf | open (author copy, University of Antwerp server); Springer version paid | Explainability side chat `local_5aa5b58c` (Explainability `local_7fcd9e7c`), 2026-12-11 | transcript only; not in the repository | Closest prior work to the thesis claim that capsule explanations are not validated; it reportedly proposes routing coefficients as an importance proxy (search summary only). A "first" claim cannot be made until it is read | high | Identified 2026-12-11 (Crossref; imec repository record). **Read 2026-12-11** from the open author copy; see Content checks. No owner download needed |
| P2 | MarkerCapsule: Explainable Single Cell Typing using Capsule Networks | bioRxiv 10.1101/2020.09.22.307512 (https://www.biorxiv.org/content/10.1101/2020.09.22.307512v1.full) | open (preprint) | Explainability side chat `local_5aa5b58c` | transcript only | Session cites it as a biology use of coupling coefficients as explanation; could not open it | high | **Read 2026-12-11** (`literature/pdfs/ray2020_markercapsule.pdf`, downloaded through the owner's Chrome); see Content checks. No journal version found in Crossref; related later work by the group: SSRN 10.2139/ssrn.5245685 (2025), RareCapsNet PLOS Comput Biol 2026 |
| P3 | Yao et al. 2024, CapsEnhancer, J Chem Inf Model 64(14):5725 | 10.1021/acs.jcim.4c00546; PMC11267569 | open (PMC) | Explainability side chat `local_5aa5b58c`; supplement flagged by Decoder review `local_23946301` | `docs/capsule_decoder_literature_review.md:333,417,479`; `docs/motif_capsule_architecture_review.md:389-393` | Explainability needs how it validates explanations; Decoder review did not read the supplement | high | Metadata verified 2026-12-11. **Main text and supplement read 2026-12-11** (`literature/pdfs/yao2024_capsenhancer.pdf`, `yao2024_capsenhancer_si.pdf`); see Content checks. The code link github.com/Cpillar/CapsEnhancer returned 404 on 2026-12-11 |
| P4 | Zhang, Zhao, Wei & Zheng 2022, iPromoter-CLA, Comput Methods Programs Biomed 226:107087 | 10.1016/j.cmpb.2022.107087 (https://doi.org/10.1016/j.cmpb.2022.107087); PMID 36099675 | paid (Elsevier); not in PMC | Explainability side chat `local_5aa5b58c`; main session R-574; Decoder review | `specs/external_baselines_proposal.md:35,196-202`; `docs/capsule_decoder_literature_review.md:343,418,475,577`; `docs/related_work.md:7`; `specs/capsprom_consolidation_and_promoter_capsules_proposal.md:185,320`; `specs/oriented_rc_capsule_proposal.md:238`; R-533, R-574, R-655 | Only the abstract was read: architecture (self-attention or not), loss, decoder, RC handling, 86% CV accuracy, and whether it validates any explanation are all unconfirmed. External-baseline status depends on it | high | Metadata verified 2026-12-11 (Crossref). **Read 2026-12-11** (`literature/pdfs/zhang2022_ipromotercla.pdf`, downloaded by the owner); see Content checks |
| P5 | Zhu, Li, Xiang, Akutsu, Song & Jia 2021, "Computational identification of eukaryotic promoters based on cascaded deep capsule neural networks", Brief Bioinform 22(4):bbaa299 | 10.1093/bib/bbaa299; PMC8522485; PMID 33227813 | open (PMC) | Explainability side chat `local_5aa5b58c`; main session R-533 | `specs/oriented_rc_capsule_proposal.md:238-239` ("abstracts"); R-533 | Abstract only; a capsule promoter model that the positioning claim (V-139) must cover | high | Identified 2026-12-11: this is **Depicter**, already listed in `docs/capsule_decoder_literature_review.md:477`. **Read 2026-12-11** (`literature/pdfs/zhu2021_depicter.pdf`); see Content checks |
| P6 | Warman et al. 2021, Nat Microbiol 6:746-756 (typeset version) | 10.1038/s41564-021-00898-9; author manuscript PMC7612053 | paid (typeset); open (manuscript) | main session R-872 | R-533, R-872; `specs/oriented_rc_capsule_proposal.md:47,244-251`; `specs/strand_label_augmentation_proposal.md:62`; `specs/negative_condition_pilot_proposal.md:333` | R-872: archaeal numbers must come from the typeset article because the manuscript discussion swaps 34 and 36 bp | medium | *E. coli* claim (19%, 7-25 bp, mode 18 bp) already read in the manuscript |
| P7 | Fu & Liu 2026, Word2Vec-ResNet transfer model for promoter prediction, Anal Biochem | 10.1016/j.ab.2026.116076 | paid (Elsevier) | thesis ch. 3 author (TODO in the text) | `docs/thesis/references.bib:328`; TODO at `docs/thesis/chapters/03_related_work.tex:87-88` | TODO: cite as a direct competitor on the CNNProm datasets only after the full text is read | medium | Uncited until read |
| P8 | Hahn, Pyeon & Kim 2019, Self-routing capsule networks, NeurIPS 32 | NeurIPS proceedings PDF | open | main session R-657; Decoder review | `docs/thesis/references.bib` (`hahn2019self`, uncited); R-657 (line 16549); `docs/capsule_decoder_literature_review.md:179,451` | R-657 read facts from code because the PDF was not readable; Decoder review says main paper read. Conflict to settle | low | Supplement not read |
| P9 | Zhou, Shrikumar & Kundaje, MLCB 2022 (bioRxiv 2020.11.04.368803 v2) | MLCB PDF; bioRxiv 10.1101/2020.11.04.368803 | unknown (MLCB PDF password-protected) | main session R-532 | `specs/oriented_rc_capsule_proposal.md:207,224-228,321`; R-532 | Conjoining recommendation and TSS claim come from a partial read and an unchecked summary | medium | bioRxiv v2 is open; may suffice |
| P10 | Avsec et al. 2021, BPNet, Nat Genet 53:354 | 10.1038/s41588-021-00782-6 | paid (bioRxiv preprint open) | side chat "Estratégias de dilatação" + Prompt Helper, R-881 | R-881 (line 19731); `docs/motif_capsule_architecture_review.md:213` | Dilation rates "not verified verbatim" | low | |
| P11 | Kelley et al. 2018, Basenji, Genome Res 28:739 | 10.1101/gr.227819.117 | open (expected) | same as P10, R-881 | R-881 (line 19730) | Doubling schedule and 32 kb field "not verified verbatim" | low | |
| P12 | Rehman et al. 2022, i6mA-Caps, Bioinformatics | 10.1093/bioinformatics/btac434 | unknown (bot check blocked the page) | Decoder review `local_23946301` | `docs/capsule_decoder_literature_review.md:319-324,415,474`; R-874 | Decoder weight 0.392 read from code only, not in the paper | low | |
| P13 | Bhandari et al. 2021, PeerJ Comput Sci 7:e365 (journal version) | arXiv 2105.07659; PeerJ page returned HTTP 403 | open (expected) | main session R-022; thesis review V-039 | `docs/thesis/data_acquisition_provenance.tex` (V-039); R-022; F-059 | Only the arXiv version was read; thesis cites the journal | medium | |
| P14 | Alpaydin 1999, Neural Comput; Nadeau & Bengio 2003, Mach Learn | DOIs in `drafts/comparacao_classificadores/referencias.bib` | paid | header of that bib | `docs/thesis/drafts/comparacao_classificadores/referencias.bib:1-5` | Formulas were checked against the IDIAP report and the NIPS 1999 paper, but the entries cite the journal versions | low | drafts only |
| P15 | PPD article (PMID 33539888) | PubMed 33539888 | paid | data-provenance work | `docs/tss_primary_map_inventory.md:55-56` | Read via an Internet Archive snapshot, not the publisher | low | |
| P16 | Thomason 2015; Mitschke 2011a (supplements) | PMC (free to read, unlicensed) | open (unlicensed) | main session R-165 | R-165 (line 4141) | Supplements never obtained | low | data supplements, not article content |
| P17 | Articles whose supplements were obtained but text never read: Sharma 2010, Bischler 2015, Alkhateeb 2016, Nicolas 2012, PMID 26133043 (Gene 2015, XH7) | PubMed IDs in `docs/tss_primary_map_inventory.md` | paid | main session R-165, R-803 | R-165, R-803; `docs/tss_primary_map_inventory.md:84-161` | Only if a claim about their methods (TSS resolution, strain) is made; several rows still `to_confirm` | low | |
| P18 | 12 nucleotide-input capsule studies from the T30 search (list in `docs/literature_screening/capsule_cnn_homology_splits/results.md`, Pending PDFs) | DOIs in that list | mostly paid; csORF-finder free on PMC but blocked for automated reads | LiteratureCheck (T30) | T30; V-139 | Split method, CNN comparator and negative set must be read in the full text | high | P4 (iPromoter-CLA) and P5 (Depicter) were read on 2026-12-11 and left this list |

## Table 2. References to verify

One row per claim. "No PDF?" = can it be checked without a downloaded PDF (abstract, open full text,
Crossref/PubMed record).

### 2a. Thesis (`docs/thesis/`)

| # | Reference | DOI / link | What the project says (file:line) | Origin session | What to check | No PDF? | Priority | Notes |
|---|---|---|---|---|---|---|---|---|
| T1 | Browning & Busby 2004, Nat Rev Microbiol | 10.1038/nrmicro787 | spacer about 17 bp, 15-19 functional; extended -10; UP element (`chapters/02_background.tex:138,155,160`; V-127) | EDA thesis review `local_f49ea079` | content (metadata verified 2026-12-11) | metadata yes; content probably paid | high | |
| T2 | Gehring, Walker & Santangelo 2016, J Bacteriol | 10.1128/JB.00255-16 | TATA about 25 bp upstream; BRE upstream of TATA (`02_background.tex:141,171`; V-128) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | yes (ASM, PMC) | high | |
| T3 | Haberle & Stark 2018, Nat Rev Mol Cell Biol | 10.1038/s41580-018-0028-8 | core promoter -40..+40; TATA about -30; most lack TATA (`02_background.tex:144,183`; V-129) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | metadata yes; content may need PDF | high | duplicate key also in `drafts/draft_references.bib` |
| T4 | Chicco & Jurman 2020, BMC Genomics | 10.1186/s12864-019-6413-7 | MCC definition; "high only when both classes are predicted well" (`02_background.tex:282`; V-130) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | yes (open) | medium | same work under 3 other keys (see 2d) |
| T5 | Alipanahi et al. 2015, Nat Biotechnol | 10.1038/nbt.3300 | filter as motif detector, pooling summarizes position (`02_background.tex:294`; V-131) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | metadata yes | medium | |
| T6 | Stormo 2000, Bioinformatics | 10.1093/bioinformatics/16.1.16 | PWM scores each nucleotide at each position (`03_related_work.tex:18`; V-133) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | yes | medium | |
| T7 | Liu, Yang, Huang & Chou 2018, iPromoter-2L, Bioinformatics | 10.1093/bioinformatics/btx579 | identifies promoters and sigma-factor type (`03_related_work.tex:31,148`; V-134) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | yes | medium | |
| T8 | Oubounyt et al. 2019, DeePromoter, Front Genet | 10.3389/fgene.2019.00286 | CNN+recurrent for human and mouse; negative-set construction (`03_related_work.tex:47,150`; V-135) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | yes (open; full text read in R-574) | medium | |
| T9 | Chevez-Guardado & Peña-Castillo 2021, Promotech, Genome Biol 22:318 | 10.1186/s13059-021-02514-9 | general bacterial recognizer trained on several species (`03_related_work.tex:48,152`; V-136) | EDA `local_f49ea079` | content (metadata verified 2026-12-11) | yes (open) | medium | key also in draft bib |
| T10 | Zhou et al. 2024, DNABERT-2, ICLR | arXiv 2306.15006 | "extends pretraining to many species" (`03_related_work.tex:57`; V-137) | EDA `local_f49ea079` | content (metadata verified after fix, 2026-12-11) | yes | medium | no DOI; OpenReview forum oMLQB4EZE1 |
| T11 | Zhang et al. 2024 GraphPro; Su et al. 2025 iPro-MP | DOIs in bib (GraphPro has none) | GraphPro uses graphs for a GNN; iPro-MP fine-tunes BERT (`03_related_work.tex:51,58`; V-137, V-122) | EDA `local_f49ea079` | content; GraphPro DOI missing | yes | low | |
| T12 | Moraes et al. 2022, CapsProm, Comput Biol Med 147:105627 | DOI missing in bib | published model used a single class capsule ("CapsProm-1C") (`03_related_work.tex:105`; ch. 6; V-049) | EDA `local_f49ea079` | content + add DOI | yes (arXiv 2112.03710) | high | own paper; year 2021 (arXiv) vs 2022 (journal) used in specs |
| T13 | Umarov & Solovyev 2017, PLOS ONE 12(2):e0171410 | DOI missing in bib | random 70/10/20 split, validation accuracy, single model, Keras (`07_experimental_protocol.tex`; V-087) | EDA `local_f49ea079` | content; Keras is "an inference" per `specs/cnnprom_baseline_pilot.md:36` | yes (open) | high | 13 citations in thesis |
| T14 | Umarov & Solovyev 2017 | as above | negatives from coding genes on the opposite strand; promoter sets from RegulonDB, DBTBS, EPDnew, DBTSS (ch. 1-2, ch. 4; V-121) | EDA `local_f49ea079` | content | yes | high | |
| T15 | CapsProm, CNNProm, GraphPro, Bhandari, CDBProm source table | various | titles, authors, years in table `active-source-provenance` (ch. 4; V-123; CNNProm year diverges, A25) | EDA `local_f49ea079` | metadata | yes | medium | |
| T16 | Liu et al. 2022 (ResNet transfer) | in bib | AUC gains of about 0.15 and 0.14 (`03_related_work.tex:68`; V-045) | EDA `local_f49ea079` | content | unknown | medium | |
| T17 | Rafi et al. 2024, DREAM challenge | in bib (vol 43 no 8) | residual nets among leading entries on 80-bp yeast promoters, millions of sequences (`03_related_work.tex:76`; V-046) | EDA `local_f49ea079` | content + metadata (year vs volume; `others` mid-list) | yes | medium | see 2d |
| T18 | Li et al. 2025, iPro2L-Kresidual, Genes 16:1412 | DOI in `specs/ipro2l_kresidual_reconstruction.md:5` | 85% CD-HIT, random 5-fold CV, repo has no model code (`03_related_work.tex:82`; V-047) | EDA `local_f49ea079` | content + repository | yes (MDPI open) | medium | |
| T19 | He et al. 2019, Bag of tricks | in bib | "stem" naming follows image-classification usage (`03_related_work.tex:90`; V-048) | EDA `local_f49ea079` | content | yes | low | |
| T20 | Shrikumar et al. 2017 bioRxiv; Mallet & Vert 2021 NeurIPS | Shrikumar bioRxiv 103663; Mallet no DOI | shared parameters across orientations; RC equivariance by construction (`02_background.tex:192-193`; V-050) | EDA `local_f49ea079` | content; check published version of Shrikumar | yes | low | |
| T21 | Hinton et al. 2018 (EM routing); Mazzia et al. 2021 | no DOI | 4x4 pose matrix, EM; self-attention routing in one step (`02_background.tex:358-359`; V-051) | EDA `local_f49ea079` | content | yes (OpenReview/arXiv) | low | Decoder review read EM paper on a course mirror |
| T22 | Whalen et al. 2022, Nat Rev Genet | in bib | leakage inflates reported performance (`02_background.tex:266`; V-052) | EDA `local_f49ea079` | content | yes | low | |
| T23 | Chen et al. 2014, 2015 (PseKNC); iSS-PseDNC; iTIS-PseTNC | in bib | theta_j notation and Q_i formula; use in splice-site and TIS prediction (ch. 5:268,291,324; V-053, V-054) | EDA `local_f49ea079` | content | unknown | low | |
| T24 | Moraes et al. 2023, BRACIS | no DOI, no LNCS volume | physicochemical properties as real-valued descriptors (ch. 5; V-057) | EDA `local_f49ea079` | content + metadata | yes | medium | own paper |
| T25 | Leslie et al. 2002; Lobry 1996 | in bib | string kernels; bacterial compositional bias (ch. 5:130,202; V-058) | EDA `local_f49ea079` | content | yes | low | |
| T26 | Wang et al. 2019; Nguyen et al. 2019; de Sousa Ribeiro 2022 | in bib (de Sousa Ribeiro arXiv only) | capsules applied mainly at protein level; figure conventions (ch. 3:102-103; ch. 6:81-88; V-064, V-138) | EDA `local_f49ea079` | content; published version of the survey | yes | low | |
| T27 | Martins & Astudillo 2016, Sparsemax | arXiv 1602.02068 | sparsemax gives exactly zero weight (ch. 6; V-066) | EDA `local_f49ea079` | content | yes | low | entry uncited in bib |
| T28 | González et al. 2025; Krützfeldt et al. 2020 | in bib | negative selection alters performance and shortcuts (ch. 3:125, ch. 7:382, ch. 9:184; V-088) | EDA `local_f49ea079` | content + metadata (issue 12 vs 8) | yes | medium | |
| T29 | Wagenmakers 2012; Nosek 2018; Dietterich 1998; Demšar 2006; Bischl 2023 | in bib | preregistration; correlated CV; comparisons (ch. 7:33,242,474,554; V-089) | EDA `local_f49ea079` | content | yes | low | |
| T30 | Capsule genomics literature (targeted search, round 1 done 2026-12-11) | — | "none of the capsule studies compares capsules with a CNN under homology-aware splits ..." (ch. 3, Positioning; V-139) | EDA `local_f49ea079` | `docs/literature_screening/capsule_cnn_homology_splits/` | partly | high | Holds for the 12 nucleotide-input capsule studies read; 12 more wait for PDFs (P18) and the subscription databases are not searched. See `results.md` there |
| T31 | Bhandari et al. 2021 | DOI missing in bib | about 41,671 *A. thaliana* regions, -700..+300, araTha1 (`data_acquisition_provenance.tex`; V-039) | EDA `local_f49ea079` | content (journal version) | see P13 | medium | |
| T32 | Martinez et al. 2024, CDBProm, NAR Genom Bioinform 6(1) | 10.1093/nargab/lqae018 (in findings register, not in bib) | CDBProm source (ch. 3:154, ch. 4:57) | — | metadata: author list "Martinez and others", no pages, no DOI | yes | medium | |
| T33 | Paget 2015; Pribnow 1975; Thomason 2015; Shiraki 2003; Dreos 2013 | in bib | background on promoters and TSS mapping (`02_background.tex:18-48`) | unknown | metadata + content | yes | low | `references.bib` has no record of ever being checked |
| T34 | All remaining `docs/thesis/references.bib` entries | — | 67 entries; 20 without DOI (list in sweep notes) | — | metadata batch check against Crossref/DBLP | yes | medium | the other three bibs carry a check date in their header; this one has none |

### 2b. Specs and docs

| # | Reference | DOI / link | What the project says (file:line) | Origin session | What to check | No PDF? | Priority | Notes |
|---|---|---|---|---|---|---|---|---|
| S1 | Warman et al. 2021 | 10.1038/s41564-021-00898-9 | 19% of *E. coli* TSSs have an opposite-strand TSS 7-25 bp away, mostly 18 bp (`specs/oriented_rc_capsule_proposal.md:47`; R-872) | main session | content (archaeal part needs P6) | yes for *E. coli* (manuscript) | medium | add DOI in the two specs |
| S2 | DNABERT-2 (Zhou et al. 2024) | arXiv 2306.15006 | "species list unverified" (`specs/external_baselines_proposal.md:87`) while :239,:312 say Table 11 was read | main session | stale flag; weights license (not a paper fact) | yes | low | send correction to the spec owner |
| S3 | Zhou, Shrikumar & Kundaje 2022 | bioRxiv | recommend post-hoc conjoining; halving RCPS hurts (`specs/oriented_rc_capsule_proposal.md:224-228`) | main session R-532 | content | yes (bioRxiv v2) | medium | see P9 |
| S4 | Cochran et al. 2024, ProCapNet | PMC11160661 | most motifs symmetric (`specs/oriented_rc_capsule_proposal.md:146,229,256`) | main session R-532 | content; add DOI | yes | low | |
| S5 | Ma 2025 | arXiv 2509.18529 | promoters treated as RC-invariant (`specs/oriented_rc_capsule_proposal.md:234`) | main session R-532 | content; title and id missing in spec | yes | low | |
| S6 | Brown & Lunter 2019; Finzi et al. 2021; Wang, Walters & Yu 2022; van der Ouderaa et al. 2022; Smidt et al. 2021; Lenssen et al. 2018; Petrache & Trivedi 2023; Kaba & Ravanbakhsh 2023; Wu et al. 2024 | arXiv ids for some | equivariance literature (`specs/oriented_rc_capsule_proposal.md:222,262,271-288`) | main session R-532/R-533 | existence + content (abstract or partial read) | yes | low | no DOIs in the spec |
| S7 | Borzoi | none | two strand tracks (`specs/oriented_rc_capsule_proposal.md:229-230,320`) | main session R-533 | existence/content; "not confirmed" | yes | low | no citation at all |
| S8 | Rehman 2022 i6mA-Caps; Zhou 2024 PSAC-6mA; Shi 2026 CapsBAM-ac4C; Zhang et al. 2021 multi-scale capsule | DOIs in review | decoder presence/absence (`docs/capsule_decoder_literature_review.md:319-348`) | Decoder review `local_23946301` | content (abstract or code only) | partly | low | |
| S9 | Tang et al. 2025; Patel et al. 2024 (DART-Eval); Mupparapu et al. 2025; Agarwal 2019; Linder 2020 | links in review | pretraining shows no substantial gain (`docs/capsule_decoder_literature_review.md:371-375`) | Decoder review | content (abstract only) | yes | low | |
| S10 | Mazzia 2021; Gu & Tresp 2020; Renzulli 2022; Byerly 2021; Ghosh 2023 DNABERT-Cap | links in review | tables and figures (`docs/capsule_decoder_literature_review.md:98-109,183-221,335`) | Decoder review | journal versions not opened; Renzulli Table C.7 not extracted | partly | low | R-876 already re-checked four tables |
| S11 | Koo & Eddy 2019 | none anywhere | multi-kernel stem gain "modest" (`docs/motif_capsule_architecture_review.md:272-280,382`) | side chat (abstracts only) | existence + DOI; circular "cited in the PGCaps proposal" | yes | low | |
| S12 | Everett et al. 2023 | link at `docs/motif_capsule_architecture_review.md:350` | vanishing activations (`:57-62`) | MotifCaps review | metadata (no initials) | yes | low | |
| S13 | RAdam critique | arXiv 1910.04209 | "RAdam itself is Adam with a fixed warm-up" (`docs/motif_capsule_architecture_review.md:76,362`) | MotifCaps review | authors missing | yes | low | |
| S14 | NeuronMotif | PMC link only | listed (`docs/motif_capsule_architecture_review.md:378`) | MotifCaps review | authors/year missing | yes | low | |
| S15 | Umarov & Solovyev 2017 Softberry page | — | page returned 404, content not verified (`specs/cnnprom_baseline_pilot.md:34-37`) | main session R-088 | not a paper; note only | — | low | |
| S16 | BDGP Fruitfly datasets | — | publication not confirmed (`docs/dataset_reconstruction_sources.md:38,315`) | data provenance | existence of publication | yes | low | |
| S17 | TSS map sources (Flaherty 2011, Vijayan 2011, Kim 2012, Wurtzel 2012, Čuklina 2016, Wittchen 2018, Albersmeier 2017, Babski 2016) | PMIDs/GEO in inventory | strain and TSS resolution `to_confirm` (`docs/tss_primary_map_inventory.md:67-105`) | data provenance | content | partly | low | CDBProm ref 26 flagged as a citation error in CDBProm itself (`:31-32`) |
| S18 | Explainability references (Sabour 2017, Shahroudnejad 2018, Efficient-CapsNet, Paik 2019, Tawalbeh & Oramas 2023, Mitterreiter 2023, Gu & Tresp 2021, Peer et al., Li 2025 Sci Rep, CapsNetYY1, Zheng 2022) | links in transcript | capsule explanations validated only qualitatively or not at all | Explainability `local_7fcd9e7c` / `local_5aa5b58c` | content; reported as read at source | yes | medium | not yet in the repository; RareCapsNet (Ray & Lall 2026, PLoS CB 22:e1013962) validation part came from a tool summary, not the text |
| S19 | Peters, Niculae & Martins 2019 | 10.18653/v1/P19-1146 | α-entmax; value 1.5 not in the abstract (V-143) | EDA `local_f49ea079` | content of α=1.5 | yes (ACL Anthology open) | low | metadata already resolved in V-143 |

### 2c. References cited without DOI or link (metadata only)

Low priority unless the file feeds the thesis. Grouped by file: `docs/nomenclature.md:48-54,128,134-144`;
`docs/feature_encoding.md:18-29,178-180`; `docs/glossary.md:79-80`; `docs/source_provenance.md:27-30`;
`docs/qualification_context.md:29-30,74-77`; `docs/dataset_reconstruction_sources.md:33-39`;
`docs/related_work.md:7`; `specs/capsprom_consolidation_and_promoter_capsules_proposal.md:182,317-337`;
`specs/label_noise_pilot_proposal.md:113-121`; `specs/negative_condition_pilot_proposal.md:176-215,333`;
`specs/negative_control_protocol_v2.md:274-275`; `specs/sparse_capsprom_proposal.md:101-398`;
`specs/modeling_methodology.md:80,293,363,730`; `specs/feature_architecture.md:140-141`;
`specs/ipro2l_kresidual_reconstruction.md:30,42`; `specs/consolidation_pilot_proposal.md:32`;
`specs/academic_writing_spec.md:59,64,100`; research log R-332, R-412, R-484, R-564, R-657, R-874, R-881.

### 2d. Duplicates and suspicious metadata (face value, not yet checked)

| Item | Problem | Where |
|---|---|---|
| Krützfeldt 2020 | issue number 12 vs 8 | `references.bib` `krutzfeldt2020impact` vs `reports/experimental_design_review_v1/references.bib` `krutzfeldt2020` |
| Rafi et al. 2024 | year 2024 with vol 43 no 8 (online-first year?); `others` in the middle of the author list | `references.bib` `rafi2024dream` |
| Martinez 2024 CDBProm | author list "Martinez and others", no pages, no DOI | `references.bib` `martinez2024cdbprom` |
| Wilkinson 2016 FAIR | truncated author list | `references.bib` `wilkinson2016fair` |
| González 2025 | "González" vs "Gonzalez" | main vs report bib |
| Field & Welsh 2007 | initials vs full first names | draft/comp vs report bib |
| Sabour 2017 | NeurIPS typed as `@article` | `references.bib` |
| CapsProm (own paper) | 2021 (arXiv 2112.03710) vs 2022 (Comput Biol Med) | specs vs thesis |
| Avsec et al. 2021 | two papers (Enformer, BPNet) with the same author-year | `docs/motif_capsule_architecture_review.md:207-213`; `docs/capsule_decoder_literature_review.md:501,504` |
| Zhang et al. capsule papers | iPromoter-CLA 2022, CapsNetYY1 2023, multi-scale capsule 2021: easy to conflate | `docs/capsule_decoder_literature_review.md:475,480,488` |
| iPromoter-CLA architecture | "convolution, capsules, Bi-LSTM" vs "+ self-attention" | `docs/related_work.md:7` vs `specs/external_baselines_proposal.md:200` |
| Hahn 2019 | "PDF not readable, from code" vs "main paper read" | R-657 vs `docs/capsule_decoder_literature_review.md:451` |
| Same work under several keys | Thomason 2015 (2 keys), Chicco & Jurman 2020 (4 keys), Dietterich 1998, Demšar 2006, Teufel 2023, Petti 2022, Steinegger 2017, Alpaydin 1999, Nadeau 2003, Bouckaert 2004, Bengio 2004, Benavoli 2017, Holm 1979, Varma 2006, Cawley 2010, Roberts 2017, Geirhos 2020, Elkan 2008 | across the four bibs; `haberle2018eukaryotic` and `chevezguardado2021promotech` are defined in both bibs loaded by `drafts/main.tex` |
| R-165 count | "five paywalled" but six items listed | research log line 4141 |
| PMID 26133043 | never given authors or year | R-165, R-803 |
| Uncited `references.bib` entries | zaharia2018accelerating, steinegger2017mmseqs2, fu2026word2vecresnet (on purpose), koo2021improving, hahn2019self, kosiorek2019stacked, tsai2020capsules, vaswani2017attention, martins2016softmax | — |

No reference so far looks non-existent. P1 and P5 were identified on 2026-12-11 (see Verified).

## Verified

Metadata only (title, authors, journal or venue, volume, issue, pages or article number, year, DOI); the
content claims of each row stay pending.

| Item | Bib key | Source checked (2026-12-11) | State | Finding |
|---|---|---|---|---|
| T1 | `browning2004regulation` | Crossref 10.1038/nrmicro787 | verified | all fields match (Nat Rev Microbiol 2(1):57-65, Jan 2004) |
| T2 | `gehring2016transcription` | Crossref 10.1128/jb.00255-16 | verified | all fields match (J Bacteriol 198(14):1906-1917, 2016) |
| T3 | `haberle2018eukaryotic` | Crossref 10.1038/s41580-018-0028-8 | verified | all fields match (19(10):621-637; online June 2018, issue October 2018) |
| T4 | `chicco2020advantages` | Crossref 10.1186/s12864-019-6413-7 | verified | all fields match (BMC Genomics 21, article 6, 2020) |
| T5 | `alipanahi2015predicting` | Crossref 10.1038/nbt.3300 | verified | all fields match (Nat Biotechnol 33(8):831-838, 2015) |
| T6 | `stormo2000dna` | Crossref 10.1093/bioinformatics/16.1.16 | verified | all fields match (Bioinformatics 16(1):16-23, 2000) |
| T7 | `liu2018ipromoter2l` | Crossref 10.1093/bioinformatics/btx579 | verified | all fields match (34(1):33-40; online September 2017, issue January 2018) |
| T8 | `oubounyt2019deepromoter` | Crossref 10.3389/fgene.2019.00286 | verified | all fields match (Front Genet 10, article 286, 2019) |
| T9 | `chevezguardado2021promotech` | Crossref 10.1186/s13059-021-02514-9 | verified | all fields match (Genome Biol 22, article 318, 2021) |
| T10 | `zhou2024dnabert2` | arXiv 2306.15006 (API record); OpenReview forum oMLQB4EZE1, venue "ICLR 2024 poster" | verified (after fix) | authors, year and venue match. The bib title ended "Multi-Species Genome" (arXiv wording); the ICLR 2024 version is titled "... Benchmark For Multi-Species Genomes". Proposed fix: use the ICLR title and add `url={https://openreview.net/forum?id=oMLQB4EZE1}`. Owner approved the fix on 2026-12-11; the EDA session applied it and the entry was re-checked the same day |

This closes thesis-review items V-132 and V-140 for metadata, including the T10 title after its fix.

Identification and metadata of Table 1 items (2026-12-11); content claims stay pending.

| Item | Source checked | State | Finding |
|---|---|---|---|
| P1 | Crossref 10.1007/978-3-031-74630-7_5; imec repository record; author copy on the University of Antwerp server | verified (identified) | Bondarenko, Tawalbeh & Oramas; CCIS (ECML PKDD 2023 workshops), Springer 2025, pp. 59-74. Any future bib entry should cite the CCIS chapter |
| P2 | bioRxiv API; Crossref search | verified | Ray & Schönhuth, bioRxiv 10.1101/2020.09.22.307512, v1 2020-09-22; bioRxiv records no published version |
| P3 | Crossref 10.1021/acs.jcim.4c00546; PMC ID converter | verified | Yao et al. (9 authors), J Chem Inf Model 64(14):5725-5736, 2024; PMC11267569, PMID 38946113 |
| P4 | Crossref 10.1016/j.cmpb.2022.107087; PMC ID converter | verified | Zhang, Zhao, Wei & Zheng, Comput Methods Programs Biomed 226:107087, November 2022; not in PMC. Full text read 2026-12-11 (`literature/pdfs/zhang2022_ipromotercla.pdf`); see Content checks of iPromoter-CLA |
| P5 | Crossref 10.1093/bib/bbaa299; PMC ID converter | verified (identified) | Zhu et al. (6 authors), Brief Bioinform 22(4):bbaa299; online 2020-11-24; PMC8522485, PMID 33227813 |

### Content checks of Table 1 items (2026-12-11)

Each finding gives the location in the source; text is paraphrased.

| Item | Claim in the project | State | What the source says (location) |
|---|---|---|---|
| P1 | Proposes routing coefficients as an importance proxy for capsules (Explainability side chat, search summary only) | verified | Uses the variance of mean EM routing coefficients from a lower capsule as its importance (§4.5); keeping only the top-k capsules and masking the rest leaves accuracy near the full model (Fig. 7); masking about 20% of all capsules across layers costs at most a 5.89% relative drop (Table 2, §4.5). The conclusion calls this a good first step towards an explanation method, not a finished one (§5). Activations alone are judged a poor proxy (§4.4, §5) |
| P1 | (context for the thesis "explanations are not validated" claim) | note | Validation is a masking test of classification accuracy only: no ground-truth features, no comparison with other attribution methods, no user study. MNIST only, one matrix-capsule network with EM routing, two routing iterations (§4.1-4.2); no CNN is trained for comparison. §2 lists capsule-explanation work in biology (protein structure, radiomics) and capsule-attention models that explain with routing weights, which the screening in `docs/literature_screening/capsule_explanation_validation/` should cover. The search summary said masking was "probably not enough"; the paper itself is more positive |
| P3 | No decoder; "margin or cross-entropy only" (`docs/capsule_decoder_literature_review.md:333,417`) | partly verified | No decoder or reconstruction network in the architecture: Conv2D, primary capsules, two type capsules, prediction by capsule length (Architecture Overview, Fig. 2). The loss function is not stated anywhere in the main text; it may be in the supplement or code, so "margin or cross-entropy" is unconfirmed |
| P3 | None of the regulatory capsule models handles motif spacing explicitly (`docs/motif_capsule_architecture_review.md:389-393`) | verified for CapsEnhancer | Input is a 64 x 64 frequency chaos-game image, a k-mer frequency map, so position and spacing are not modelled (CGR Encoding section); no reverse-complement handling is described |
| P3 | How it validates explanations (Explainability request) | verified (none) | Interpretation is limited to a PCA of capsule-layer features on the training set (Fig. 5) and hierarchical clustering of 60 test sequences by latent features (Fig. 7); no motif, perturbation or ground-truth validation |
| P3 | (context for T30, capsule vs CNN under homology-aware splits) | note | Liu et al. benchmark, CD-HIT removal of pairs above 20% similarity, and Liu et al.'s independent test set (Benchmark Data Set). Compared with 13 published tools, including CNN-based ones, on that test set (Tables 3-4); whether the CD-HIT filtering spans the training and test sets is not stated. The ablation replaces the capsules with an MLP, not a CNN (Table 5). The MCC values in Table 5 (0.80, 0.93) differ from the text (0.89, 0.903) |
| P2 | Uses coupling coefficients as an explanation in biology (Explainability side chat) | verified | Coupling coefficients between primary capsules and cell-type capsules are averaged over 100 test cells per type and shown as heatmaps and box plots (Fig. 4A-B, section "Relation of primary capsules with marker gene expression") |
| P2 | (context: how the explanation is validated) | note | Validated against CellMarker marker genes for six of 13 cell types: the model is re-run with only marker-gene inputs, and a one-sided Fisher exact test, Bonferroni-corrected, links specific primary capsules to each type (Fig. 4C, "Cell specific marker capsules"). For the other seven types the capsules are only proposed as marker candidates. Input is scRNA-seq expression, not sequence. It compares with a two-conv-layer CNN baseline and published tools (Methods, Fig. 5); 8:1:1 random splits, 10-fold CV. It claims to be the first capsule approach for this task (Introduction, contribution 1). For the thesis this is a validation against an external database, in biology, which the "explanations are not validated" wording must account for |
| P3 | Loss function (open after the main text) | not found | Neither the typeset article nor the supplement states the loss. The supplement has GC content (Fig. S1), FCGR examples (Fig. S2), PR curves (Fig. S3), the hyperparameter grid (Table S1: FCGR 64, kernel 9, 8 or 4 primary capsules, 2 routing iterations, 32-dimensional type capsules), an SNP case study and the routing algorithm (Algorithm 1). "Margin or cross-entropy" in `docs/capsule_decoder_literature_review.md:333,417` stays unconfirmed; the code repository is gone |
| P5 | Depicter has no decoder (`docs/capsule_decoder_literature_review.md:333,417`) | verified | Two 1-D conv layers, a 1-D convolutional capsule layer and a classification capsule; trained with Adam and the separate margin loss ("Deep capsule neural network training"); no decoder described |
| P5 | No RC structure (`specs/oriented_rc_capsule_proposal.md:238-239`) | verified | One-hot input, no reverse-complement handling or augmentation described (One-hot encoding, Architecture design). The spec's "(abstracts)" is stale: the full text has now been read |
| P5 | (context for T30) | note | EPD promoters of four species, 300 bp (-249 to +50); negatives are exons or introns (Data, Table 1). CD-HIT-EST at 0.8 on positives and negatives, then a random 9:1 split into training and independent test, so training and test share at most 80% identity (redundancy reduction, not a grouped partition). CNNProm, DeePromoter and others are compared as published tools or web servers on the independent test, not retrained on the same splits ("Performance comparison on the independent test datasets"); the only model retrained on the same data is an attention model (Table 2). Interpretation is t-SNE only (Fig. 2D) |

### New source: Zhang et al. 2022, promoter tool assessment (2026-12-11)

Zhang M, Jia C, Li F, Li C, Zhu Y, Akutsu T, Webb GI, Zou Q, Coin LJM, Song J. Critical assessment of
computational tools for prokaryotic and eukaryotic promoter prediction. Brief Bioinform 23(2):bbab551,
2022. doi:10.1093/bib/bbab551. Metadata verified against Crossref. PDF at
`literature/pdfs/zhang2022_promoter_tools_assessment.pdf`, downloaded by the owner. Not yet cited in the
repository. Proposed for chapter 3 (positioning and evaluation practice); the proposal was sent to EDA,
which owns the thesis text.

| Point | State | What the source says (location) |
|---|---|---|
| Scope | verified | Reviews 106 promoter predictors published from 2000 (40 prokaryotic, 61 eukaryotic, 5 both) and benchmarks the 19 with working servers or tools on 58 curated test sets for seven species (Abstract) |
| Test-set construction | verified | Test sets are built by cross-referencing databases and removing sequences that overlap the compared tools' training data ("Construction of independent test datasets"). For *E. coli* and *B. subtilis*, sequences above 80% identity to those training sets are removed with CD-HIT-EST. For the eukaryotic sets (EPDnew, 251 bp, -200 to +50), only an 80% redundancy removal within each set is described |
| 80% threshold for DNA | verified | The authors note that four-letter DNA makes high similarity between unrelated sequences possible, so comparing DNA below 80% identity may not be effective (same section) |
| Capsule versus CNN | verified | On *A. thaliana*, Depicter (capsule) ranks first, with MCC 0.977 for TATA-containing and 0.876 for TATA-less promoters, and CNNProm second (Fig. 5A). On *D. melanogaster*, Depicter ranks first, with MCC 0.962 and 0.909; CNNProm is not in that comparison (Fig. 5B). The tools run as published, not retrained on common splits |
| Authorship overlap | note | Five Depicter authors (Zhu, Li, Akutsu, Song, Jia) co-author this assessment |
| Table 2 (tool list) | pending | Columns are misaligned in text extraction (the "CNN and capsule network" cell lands on the wrong row); check it in the PDF before citing any row |
| Negative sets and reproducibility | verified | Negatives are mostly coding and convergent intergenic regions, and random negative selection should be repeated and averaged (Discussion). Many tool web servers are no longer maintained (Fig. 3D, Discussion) |

### Content checks of iPromoter-CLA (P4, 2026-12-11)

| Claim in the project | State | What the source says (location) |
|---|---|---|
| Architecture unconfirmed beyond the abstract (`specs/external_baselines_proposal.md:35,196-202`) | verified | One-hot 81 x 4 input; three 1-D conv layers, a 1-D convolutional primary-capsule layer and a digit-capsule layer with dynamic routing; then Bi-LSTM (32 units) and self-attention (32 units) (§2.2, Fig. 2). Two-layer predictor: promoter versus non-promoter, then strong versus weak |
| Decoder "unknown" (`docs/capsule_decoder_literature_review.md:418`) | verified (none) | Cross-entropy loss with Adam, early stopping, dropout and batch normalization (§2.3). No decoder or reconstruction network is described |
| RC handling | verified (none) | No reverse-complement handling or augmentation is described (§2.2.1) |
| 86% CV accuracy | verified | First layer: Sn 0.8687, Sp 0.8513, Acc 0.86, MCC 0.7211, AUC 0.9291, averaged over five-fold CV (§3.1, Fig. 3). Second layer: Acc 0.7346, MCC 0.47 |
| Validates any explanation | verified (none) | No interpretation or explanation analysis |
| Code availability ("no code found") | verified | No code or data availability statement in the article |
| (context for T30, capsule vs CNN) | note | **It does compare capsules with a CNN.** CNN+Bi-LSTM against CapsNet+Bi-LSTM, first-layer MCC 0.6952 versus 0.7159 (§3.2.1, Table 2). The comparison is one five-fold CV on the iPSW(2L)-PseKNC benchmark (RegulonDB, 3382 promoters and 3382 non-promoters, CD-HIT at 0.85 on the whole set, §2.1). There is no independent test, no parameter matching, no repeated seeds and no statistical test. Hyperparameters are searched on random 4:1 splits of the same data (§2.3, Table 1). By the thesis's own standard (ch. 3 calls the iPro2L-Kresidual benchmark, CD-HIT 0.85 plus random CV, "without homology-aware grouping"), this is not a homology-aware split, so the ch. 3 claim holds. Still, ch. 3 should cite this as the one capsule-versus-CNN comparison in promoter work and say why it differs. Comparisons with other tools reuse published numbers on the same benchmark (Table 5) and on Liu et al.'s set (Table 6) |
| Internal consistency | note | Table 2 rows are misprinted (CapsNet+Bi-LSTM appears under "Second layer"), and its capsule first-layer MCC (0.7159) differs from the full model (0.7211) because the full model adds self-attention (Table 3) |

Decision kept (M-2, R-805): iPromoter-CLA is related work only, not an external baseline, because
without code a reimplementation could not be checked against the original. This section is the current
reading; `specs/external_baselines_proposal.md` section 8.4 keeps its earlier abstract-only text because
the approved frozen-encoder pilot contract pins that file by hash (R-936).

Review of the iPromoter-CLA checks (LiteratureCheck, 2026-12-11). The section above was committed by
another session (81c35b0d). Every row was re-read against the PDF and matches: architecture (§2.2,
Fig. 2), cross-entropy loss with Adam (§2.3), no decoder, no reverse-complement handling, the
first-layer and second-layer scores (§3.1), Table 2 (MCC 0.6952 versus 0.7159), and the benchmark (3382
promoters and 3382 non-promoters, CD-HIT 0.85, five-fold CV, §2.1). Corrections:

- "the one capsule-versus-CNN comparison in promoter work" overstates it. CapsProm (arXiv 2112.03710,
  §4.2) also trains a CNN on the same folds. Proposed wording: "together with CapsProm, one of two
  capsule-versus-CNN comparisons in promoter work, both under random cross-validation".
- "Comparisons with other tools reuse published numbers" is not settled by the text. §2.3 says the
  model was trained on the same dataset partition as the existing models, which does not say whether
  the other tools were re-run.
- The article itself names the model both iPromoter-CLA (title) and iPro2L-CLA (body and Table 4).

### Content check: Pribnow 1975, chapter 2 (2026-12-11)

`pribnow1975nucleotide` (PNAS 72(3):784-788, doi:10.1073/pnas.72.3.784, PMC432404). Metadata match
Crossref. PDF at `literature/pdfs/pribnow1975_t7promoter.pdf`, downloaded by the owner. Text checked:
`docs/thesis/chapters/02_background.tex:24-29`, as committed in 005b3c70.

| Clause | State | What the source says (location) |
|---|---|---|
| Sequenced the DNA that RNA polymerase protects at a T7 promoter | verified | Polymerase bound at the early T7 A3 promoter protects 41-43 bp from DNase I; the fragment and its mRNA are sequenced (Abstract; Results) |
| Compared it with five other promoters of known sequence | verified | fd, SV40, lambda PL, *E. coli* Tyr-tRNA and lac are aligned with T7 A3 at their initiation points (Discussion; Fig. 4) |
| A homologous seven-base sequence, TATPuATG, upstream of the initiation points | verified | A homologous 7-base sequence, 5' T-A-T-Pu-A-T-G 3', lies to the left of (upstream of) the initiation points (Discussion; Fig. 4). The abstract calls it "apparently common to all promoters". "Every" is the thesis's word, and "a few bases" upstream is read from Fig. 4, not stated in the text |
| Proposed to be involved in tight polymerase binding | verified | Implicated in forming a tight binary complex with RNA polymerase (Abstract; Discussion) |

## Targeted check: positional features and ensembles for classical models (2026-12-13)

Asked by the Experiments side chat. Targeted search (Europe PMC, web), not systematic. "Full text"
means the cited sections were consulted.

| Source | Read | Finding |
| --- | --- | --- |
| Abbas, Mohie-Eldin & El-Manzalawy 2015, 10.1371/journal.pone.0119721 | full text | *E. coli* σ70, 81 nt, similarity above 45% removed. Naive Bayes on positional dinucleotides versus 4-mers, independent tests: mean AUC 0.82 versus 0.69 (Table 3); 0.89 versus 0.88 on coding negatives. Averaging with a structure-based random forest: 0.84 |
| Promotech 2021, 10.1186/s13059-021-02514-9 | full text | Random forest, 40 nt. One-hot versus 4-mer frequencies: AUPRC 0.802 versus 0.593 on held-out training data (Table 3); 0.720 versus 0.732 on four unseen species (Table 8) |
| 70ProPred 2018, 10.1186/s12918-018-0570-1 | full text | PSTNPss with SVM: jackknife MCC 0.90 (Table 4); about 0.62 in the third-party test of 10.1093/bib/bbab551 (read from the bars of Fig. 4A) |
| iProEP 2019, 10.1016/j.omtn.2019.05.028 | full text | *E. coli* accuracy 80.7% with PseKNC alone (Table 1), 92.1% with a positional score added (Table 2), cross-validation |
| iPro70-FMWin 2019, 10.1007/s00438-018-1487-5 | abstract | Multi-window features; best σ70 tool in 10.1093/bib/bbab551 (MCC 0.733). Pending PDF |
| SELECTOR 2021, 10.1093/bib/bbaa049 | abstract | Stacking of five tree models; lowest MCC of eight tools in 10.1093/bib/bbab551 (Fig. 4B). Pending PDF |
| iPromoter-FSEn 2019, 10.1016/j.ygeno.2018.07.011 | abstract | Voting ensemble, AUC 0.9319, below iPro70-FMWin. Pending PDF |

Not found: a source that documents label leakage from PSTNP computed before cross-validation (treat it
as a methodological inference); a controlled comparison of −35/−10 PWM and spacer features with k-mers
in logistic regression or XGBoost; homology-group partitions or GC-matched genomic negatives in the
sources consulted.
