# Screening protocol: title/abstract stage

Version 1.0, confirmed by the project owner on 2026-12-11 ("Concordo com as propostas; sem limite de data"). Source: Explainability session report of 2026-12-11 and the
owner's request for a formal screening ("Monte o protocolo de triagem formal com o sr-screener").

Review (scoping review, PCC): "Validation of explanations derived from capsule-network internals".
Question: which published studies present explanations or interpretations built from the internal
quantities of capsule networks, and how, if at all, were those explanations validated?

## Eligibility (full protocol)
- Population (the models): capsule networks, meaning neural networks whose units are vectors or
  matrices ("capsules") combined by routing (dynamic routing, EM routing, attention or
  self-attention routing, or a fixed/uniform coupling), in any application domain (images, text,
  biological sequences, omics, signals, graphs).
- Concept: an explanation, interpretation or attribution that uses at least one capsule internal:
  coupling or routing coefficients, capsule lengths or norms, capsule poses or instantiation
  parameters, activations of primary or class capsules, masks or relevance paths derived from
  routing, or reconstructions from perturbed capsule vectors.
- Context: any publication year (no date limit, owner decision 2026-12-11) and any venue; peer-reviewed articles, conference papers and
  preprints.
- Full-text-only criterion: the kind of validation reported (model-parameter randomization,
  label or data randomization, uniform or random routing baseline, ablation or removal of
  capsules, deletion or insertion faithfulness, comparison with ground truth or known markers or
  motifs, seed or fold stability, comparison with a non-capsule model or attribution method, or
  none). This is charted at the full-text stage and must NOT be used to exclude at this
  title/abstract stage.

## "Capsule network" (interpret broadly at screening)
Counts: CapsNet, capsule neural network, dynamic routing between capsules, EM routing, matrix
capsules, Efficient-CapsNet or self-attention routing, graph capsule networks, capsule layers
inside a larger model (for example CNN plus capsule layer, capsule plus LSTM).
Does not count on its own: "capsule" in another sense (capsule endoscopy, drug capsules,
pharmaceutical capsules, bacterial capsules, joint capsule, capsule hotels, "capsule" as a
product name); attention or transformer models without capsules; mixture-of-experts gating.
Exception, treat as unclear: the abstract names a "capsule" module without saying whether it
uses vector units or routing.

## "Explanation from capsule internals" (interpret broadly at screening)
Counts: the abstract says the model is interpretable, explainable or transparent and links this to
capsules, routing, coupling, agreement, capsule length or pose; visualizations of capsule
activations or routing; "relevance path", "part-whole", "parse tree" read from routing; capsule
vectors used to identify motifs, genes, regions or features; capsule length used as an explanation
of a decision.
Does not count on its own: capsule length used only as a class probability or confidence score;
only accuracy, robustness or efficiency results; a t-SNE of capsule outputs presented only as
evidence of class separation.
Exception, treat as unclear: the abstract claims the capsule model is "interpretable" or
"explainable" without saying which quantity is interpreted; or post-hoc attribution (Grad-CAM,
integrated gradients, SHAP) applied to a capsule network, because the full text may also read
capsule internals.

## Decisions
- "include" (code INC): the record is clearly about a capsule network and clearly presents an
  explanation, interpretation or analysis of capsule internals (routing or coupling coefficients,
  lengths or norms, poses, routing masks).
- "unclear" (code UNC): plausibly eligible but the title/abstract is insufficient, for example:
  (a) a capsule network described as interpretable without naming the quantity; (b) post-hoc
  attribution on a capsule network; (c) an analysis of what capsules or routing learn that may or
  may not be framed as explanation; (d) no abstract, but the title suggests a capsule network and
  interpretability.
- "exclude": give ONE code, the first criterion that clearly fails, checked in this order:
  - E1 publication type: editorials, comments, errata, book front matter, tutorials without
    original analysis, patents, theses and dissertations, conference abstracts without a paper.
    Narrative or systematic reviews and surveys are E1 too (their reference lists are searched
    separately).
  - E2 not a capsule network: "capsule" in another sense, or no capsule model at all.
  - E3 no explanation from capsule internals: a capsule network is used, but only for
    performance, robustness, efficiency or architecture work, with no interpretation,
    explanation or analysis of capsule internals in the title/abstract and no unclear signal
    above.
  - E9 other reason (explain).

## Principles
- Sensitive: missing an eligible study is worse than an extra full-text check; when in doubt,
  "unclear".
- Decisive: most records are capsule papers that report only accuracy; those are E3. "unclear"
  only when a capsule network and some interpretability signal are both plausible.
- Judge content, not language. Use the publication type in the record header for E1.

## Amendment log
| Date | Change | Reason | Records to re-screen |
|------|--------|--------|----------------------|
