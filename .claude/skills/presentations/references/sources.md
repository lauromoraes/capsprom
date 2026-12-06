# Sources and divergences

## Sources

- Chartosaur, *Present with Data Playbook* (online, modules 0.0-3.10), consulted
  December 2026 at https://www.chartosaur.com/playbook. Used: chart choice (1.1),
  credibility killers (1.2), emphasis (1.3), audience context (1.4), tables (1.5),
  guiding the eye (1.6), small multiples (1.7), framing the first slide (2.1), slide
  jobs (2.2), technical audiences (2.3), language (2.4), pushback (2.5), re-engagement
  (2.6), chart checklist (3.1), slide layouts (3.2), cognitive slide structures (3.3),
  colour vision (3.4), storyboard worksheet (3.5), fonts (3.6), power titles (3.7),
  colour palettes (3.10). Not used: LinkedIn templates (3.8) and resume checklist
  (3.9), outside the scope of presentations. All rules are restated in this skill's
  own words; no text or figure is reproduced.
- The figure-to-slide rules (`figure-to-slide.md`) come from the technical-figures
  skill and its sources.
- Colour validation, marks and the default palette: the dataviz skill.

## Where this skill departs from the playbook

The playbook targets business audiences; this project presents research to scientific
committees and collaborators.

| Playbook | Here | Why |
|---|---|---|
| power words ("skyrockets", "crashes", "dominates") for chart titles | measured verbs only (`layouts.md`, Titles) | the playbook's own "drop the hype" rule and the thesis's academic register |
| clean sans-serif fonts for charts | Latin Modern, as in the thesis | visual continuity with the thesis; a venue template may override |
| text ≥ 12 px | ≥ 18 pt on a 254 mm slide, ≥ 11 pt on a 160 mm Beamer frame | projection distance; stricter rule kept from technical-figures |
| executive pressure types (credibility, priority, organisational) | credibility, relevance, scope (`language-and-qa.md`) | the committee's questions map to the same three concerns |
| interactive tools (polls, chat, reactions) | one specific question to the room, short examples | defenses and conference talks rarely allow polls; used only in workshops |
| downloadable slide themes | `templates/deck.tex` with thesis colours | one design language across thesis and talk |
| uncertainty mentioned only for scientific audiences | uncertainty wherever a claim depends on it | every audience here judges a research claim |
