# Language, questions and attention

## Language of authority

How a result is said is part of the analysis. These apply to titles, on-slide text,
speaker notes and answers. The numbers in the examples are illustrative, not results.

| Rule | Instead of | Write |
|---|---|---|
| Insight first, then the support | "Repeat folds varied, contributing to a lower mean MCC" | "Mean MCC fell 0.04, mostly from two folds" |
| Hard news before the resolution, so the sentence ends in control | "Accuracy is back up, though it dropped earlier" | "Accuracy dropped after the dataset fix, then recovered with re-tuning" |
| One clear hedge, not a pile of them | "this might kind of suggest the routing maybe has some effect" | "routing likely explains the gain; the fold spread leaves the size uncertain" |
| Short sentences for the key point | one long sentence with three clauses | "The change did not move MCC. We expected it to. It did not." |
| Numbers instead of hype | "massive improvement", "exploded" | "rose from 0.71 to 0.78 MCC" |

Take a position, then mark the boundary of what is still unknown. In the thesis
context, "likely", "consistent with" and "we did not test" are precise, not soft.

## Plain language and layered context

- Use the simplest word that keeps the meaning; plain is not shallow. Define each
  technical term the first time, on the slide or aloud.
- In a mixed room, open with an outcome everyone cares about, then layer the analysis:
  outcome → evidence → method → detail in backup. Specialists can ask for depth without
  losing the others.
- Check the order of a proof sequence: observation → consequence → cause → explanation
  → action. Rehearse it; reorder until each step follows from the last.
- Gauge the audience's fluency: people who use statistical terms correctly, ask for
  definitions or methods, or jump to details want more method on the slides; people
  who ask what a result means for a decision want the outcome first.

## Rehearsing questions

Challenging questions test whether the claim will hold when the asker has to defend it.
Classify the likely ones and prepare an answer and, where needed, a backup slide.

| Type | Underlying question | Examples (committee) | Answer shape |
|---|---|---|---|
| Credibility | How do you know this is true? | Where does this dataset come from? How were folds formed? Is this difference beyond fold variance? Why does this differ from the published number? | acknowledge the challenge → name the source and how it was checked → bound the claim: scope, assumptions, open risks |
| Priority / relevance | Why does this matter, why this approach? | Why capsules and not a larger CNN? What does this add over the literature? | acknowledge → connect to the cost of not doing it → compare to the alternatives on effort, evidence and gain |
| Scope / system | How does this fit the rest? | Does this hold for eukaryotic windows? How does it affect the other experiments? | acknowledge → state what was checked and the limits found → say how the limit is handled (follow-up, stated threat to validity) |

A specific, sourced answer beats a general reassurance ("the method follows standard
practice"). Never be defensive; a follow-up question signals the claim is being taken
seriously.

## Keeping attention

Signs of a lost room and their cause:

| Cause | Signs | Recovery |
|---|---|---|
| Overload | puzzled faces, requests to go back, questions on basic terms, silence | simplify on the fly: "the one point to keep from this part is ..." |
| Relevance gap | screens, side talk, "interesting, but ..." | bridge: connect the slide to the audience's goal or question explicitly |
| Pacing | restlessness, "can we skip to ...", glances at the clock | reset the agenda: offer to go to the conclusion or to stay on the point that interests them |

Also: a specific question to the room (not "any questions?") to restart engagement; a
short concrete example or anecdote (under 45 s) at transitions. Plan one such moment
every 7-10 minutes in long talks. Do not call out inattention, speed up, apologise for
the content or blame the audience.
