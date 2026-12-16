# Sources consulted

Every rule in this skill was seen in more than one source unless marked otherwise.
Figures were inspected visually (mostly through ar5iv renderings or the publisher page);
none is reproduced here. Consulted in December 2026.

## Empirical guidance on neural network diagrams

- Marshall, G. C., Freitas, A., Jay, C. (2025). An evidence-based guidance framework for
  neural network system diagrams. *PLOS ONE*. doi:10.1371/journal.pone.0318800.
  Twelve guidelines (Table 6): A conventional graphical objects; B one arrow type for
  information flow; C precision with care; D include input and output of the whole
  system; E a single consistent example; F meaningful visual encodings; G easy
  navigation; H no colour for aesthetics; I use available conventions; J show what
  readers expect; K be specific; L usable without the text. Compliance with ≥ 10/12
  trends with more citations; "specific" and "self-contained" correlate with citations
  (p < 0.05, 119 ACL 2017 diagrams); 8/12 interviewees want overview + detail; 54 % of
  diagrams show an input example. Note: the paper names different "least useful"
  guidelines in two sections (B, E, H, L vs B, C, I).
- Marshall, Jay, Freitas. Interview study of how researchers read and draw neural
  network system diagrams (descriptive label; check the arXiv title). arXiv:2008.12566 v3 (2022). 120 stimuli from CVPR 2019, ICCV 2017,
  ECCV 2018, ACL 2019, NAACL 2019, EMNLP 2018.
- Marshall, Jay, Freitas (2021a). Structuralist analysis of neural network system
  diagrams (descriptive label). arXiv:2104.14810. 40 diagrams (COLING, EMNLP, NAACL, NIPS 2016-18): 92.5 %
  directional arrows, 42.5 % dotted arrows, 60 % ellipsis, 47.5 % labelled layers,
  52.5 % no dimensionality, 42.5 % explicit input example, no UML/SysML.
- Marshall, Jay, Freitas (2021b). Study of why scholars diagram neural networks
  (descriptive label). arXiv:2104.14811 v2. Circles-for-vectors can mislead; schematics lose information.

## Venue rules

- IEEE Author Center, "Create graphics for your article" (graphics guidelines).
- IEEE Computer Society, Transactions art guide (author instructions for figures).
- `IEEEtran.cls` and `bare_jrnl.tex`, TeX Live 2026 (caption style, geometry).
- NeurIPS 2025 style files, `neurips_2025.tex` (Styles.zip).
- ICML 2024 example paper (`example_paper.pdf`) and ICML 2025 author instructions
  (partially readable).
- ICLR 2027 template (`iclr2027_conference.tex`).
- CVPR author kit (`main.tex` / formatting instructions).

## Exemplar figures (by family)

CNN and residual
- He et al. (2016). Deep residual learning for image recognition. CVPR.
  doi:10.1109/CVPR.2016.90. Figs 2, 3, 5.
- Szegedy et al. (2015). Going deeper with convolutions. CVPR.
  doi:10.1109/CVPR.2015.7298594. Fig 3.
- Huang et al. (2017). Densely connected convolutional networks. CVPR.
  doi:10.1109/CVPR.2017.243. Figs 1-2.
- Hu et al. (2020). Squeeze-and-excitation networks. TPAMI.
  doi:10.1109/TPAMI.2019.2913372. Figs 1-3.
- Ren et al. (2017). Faster R-CNN. TPAMI. doi:10.1109/TPAMI.2016.2577031. Fig 2.

Attention
- Vaswani et al. (2017). Attention is all you need. NeurIPS. arXiv:1706.03762. Figs 1-2.
- Dosovitskiy et al. (2021). An image is worth 16×16 words. ICLR. arXiv:2010.11929. Fig 1.
- Bahdanau et al. (2015). Neural machine translation by jointly learning to align and
  translate. ICLR. arXiv:1409.0473. Fig 1.

Capsules
- Sabour, Frosst, Hinton (2017). Dynamic routing between capsules. NeurIPS.
  arXiv:1710.09829. Figs 1-2.
- Rajasegaran et al. (2019). DeepCaps. CVPR. arXiv:1904.09546. Figs 1-2.
- Mazzia et al. (2021). Efficient-CapsNet. *Scientific Reports*. arXiv:2101.12491.
  Figs 2, 4.

Recurrent and encoder-decoder
- Greff et al. (2017). LSTM: a search space odyssey. TNNLS.
  doi:10.1109/TNNLS.2016.2582924. Fig 1.
- Sutskever et al. (2014). Sequence to sequence learning with neural networks. NeurIPS.
  arXiv:1409.3215. Fig 1.
- Ronneberger et al. (2015). U-Net. MICCAI. doi:10.1007/978-3-319-24574-4_28. Fig 1.
- Badrinarayanan et al. (2017). SegNet. TPAMI. doi:10.1109/TPAMI.2016.2644615. Fig 2.

Workflows, protocols, flowcharts
- Amershi et al. (2019). Software engineering for machine learning: a case study.
  ICSE-SEIP. doi:10.1109/ICSE-SEIP.2019.00042. Fig 1.
- Sculley et al. (2015). Hidden technical debt in machine learning systems. NeurIPS.
  Fig 1.
- Raschka (2018). Model evaluation, model selection, and algorithm selection in machine
  learning. arXiv:1811.12808. Figs 12, 13, 16, 22, 23.
- Varoquaux et al. (2017). Assessing and tuning brain decoders. *NeuroImage* (2018).
  doi:10.1016/j.neuroimage.2017.06.061. Fig A2.
- Page et al. (2021). The PRISMA 2020 statement. *PLOS Medicine*.
  doi:10.1371/journal.pmed.1003583. Fig 1.

## Not opened or not verified

- Hinton, Sabour, Frosst (2018). Matrix capsules with EM routing. ICLR (not opened).
- GoogLeNet Fig 2 (not inspected).
- PRISMA 2020 in the BMJ (doi:10.1136/bmj.n71) refused access; the PLOS Medicine copy
  was used.
- Marshall et al. (2025) on PubMed Central (blocked by a CAPTCHA); the PLOS page was used.
- ICML 2025 instructions only partly readable; the 2024 example paper was used.
- ICLR rules read from the 2027 template only.
- The IEEE caption style comes from `IEEEtran`, not from an IEEE web page.
- ar5iv renderings can differ from the published PDFs.
