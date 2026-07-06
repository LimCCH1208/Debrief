# debrief iF 2026 Strict Jury Review

Date: 2026-07-06

Reviewer: iF DESIGN AWARD 2026 strict jury Agent

Status: current UI is a very strong award candidate at 91 / 100, still not Gold-ready.

## Award Basis

This review uses the real iF DESIGN AWARD 2026 evaluation frame:

- Criteria: Idea, Form, Function, Differentiation, Sustainability.
- Process: online preselection followed by Final Jury.
- Gold: special recognition, not a default high-score label.
- Scorecard: five main criteria and sub-criteria are used to compare entries and provide feedback.

Official references checked on 2026-07-06:

- `https://assets.ctfassets.net/9el74s703hin/5VCdStVTvyVhJ8NL68bWCg/5ec192ffd2f0af03918be6cd94427e2c/iF_DESIGN_AWARD_2026_-_Overview_-_English.pdf`
- `https://ifdesign.com/en/if-design-award-jury`
- `https://ifdesign.com/en/faqs`

## Submitted Evidence

- Latest knowledge ledger overview: `tools/test_reports/ui_audit/268_knowledge_ledger_overview_dock.png`
- Compact knowledge ledger overview: `tools/test_reports/ui_audit/269_knowledge_ledger_overview_dock_compact.png`
- Knowledge lineage surface: `tools/test_reports/ui_audit/270_knowledge_lineage_surface.png`
- Compact knowledge lineage surface: `tools/test_reports/ui_audit/271_knowledge_lineage_surface_compact.png`
- Concept focus lens: `tools/test_reports/ui_audit/272_concept_focus_lens.png`
- Compact concept focus lens: `tools/test_reports/ui_audit/273_concept_focus_lens_compact.png`
- Connected knowledge focus: `tools/test_reports/ui_audit/274_knowledge_connected_focus.png`
- Compact connected knowledge focus: `tools/test_reports/ui_audit/275_knowledge_connected_focus_compact.png`
- Submission rationale: `docs/design/award_submission_rationale_2026-07-05.md`
- Accessibility proof: `docs/design/accessibility_proof_2026-07-05.md`
- Reference research: `docs/design/reference_ui_research_2026-07-06.md`
- Historical award review log: `docs/design/if_award_ui_review_2026-07-05.md`

## Jury Role

The judge evaluates debrief as an international software / app design entry, with Gold reserved for exceptional execution. The review intentionally rejects inflated internal scoring when the evidence still shows traditional desktop-tool patterns, over-dense information, or decorative future-facing motifs that do not reshape the product experience.

## Scorecard

| Criterion | Score | Strict Jury Rationale |
| --- | ---: | --- |
| Idea | 18 / 20 | The "knowledge debt for AI-assisted beginners" premise remains timely, memorable, and more specific than a generic course app or chatbot. This pass improves execution, not the conceptual ceiling; the remaining gap is real-use proof that this becomes a new learning behavior. |
| Form | 18 / 20 | The top FOCUS state, selected lineage row, and Concept Focus Lens now share color and semantic direction, making the page feel more like one system. The remaining weakness is still spatial: three rectangular containers, visible panel boundaries, and scrollbars keep the surface below Apple-level unity. |
| Function | 19 / 20 | Domain and subdomain rows are nonselectable, selection now always lands on a concept, and the same selected concept updates the top Knowledge Ledger and right Concept Focus Lens. This solves the core focus-break problem. The deduction is that the page still synchronizes state more than it reorganizes around the selected repair focus. |
| Differentiation | 18 / 20 | The selected-repair system is beginning to feel debrief-specific: a concept is carried into evidence, practice, and memory write-back rather than merely selected. The visual identity is stronger but still not so singular that it could only belong to debrief. |
| Sustainability | 18 / 20 | Contrast, reduced-motion behavior, text-backed states, semantic row roles, accessible focus-lens descriptions, and long-session comfort remain strong. The missing proof is final-submission evidence: production Mac footage, VoiceOver walkthrough, and continuous workflow recordings. |

Total: 91 / 100

## Verdict

The previous internal 99 / 100 Gold-readiness claim remains superseded by this stricter review. The strict score moved from 84 / 100 to 88 / 100 after the concept-lineage pass, then to 90 / 100 after the Concept Focus Lens pass, and now to 91 / 100 after the connected selected-focus pass. debrief has moved beyond the "course-selling dark page" problem and now has a credible product direction, but it is not yet iF Gold / Red Dot Best of the Best quality.

Current state: very strong award candidate, not Gold-ready.

Gold-level target: turn the synchronized selected-repair system into one continuous Concept Repair Stage. The page should feel spatially unified around concept -> project evidence -> practice proof -> memory write-back, not like three containers that happen to share state.

## Largest Risks

1. The selected-repair state is synchronized, but the page still lacks one continuous stage-like spatial composition.
2. Container borders, scrollbars, and panel boundaries still keep some ordinary desktop-tool residue.
3. The focus lens is readable, but not yet interactive or spatially connected enough to feel like an inevitable debrief-only experience.

## Next UI Priorities

1. Convert the knowledge tree body into a Concept Repair Stage where the selected left row extends visually toward the right focus lens.
2. Visual reduction: remove more nonessential rectangular boundaries and let only knowledge relationships carry the linework.
3. Submission proof: capture production Mac walkthrough, reduced-motion behavior, and VoiceOver evidence when the UI reaches the next score threshold.
