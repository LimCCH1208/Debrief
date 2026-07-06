# debrief iF 2026 Strict Jury Review

Date: 2026-07-06

Reviewer: iF DESIGN AWARD 2026 strict jury Agent

Status: current UI is a finalist-quality prototype at 88 / 100, still not Gold-ready.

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
- Submission rationale: `docs/design/award_submission_rationale_2026-07-05.md`
- Accessibility proof: `docs/design/accessibility_proof_2026-07-05.md`
- Reference research: `docs/design/reference_ui_research_2026-07-06.md`
- Historical award review log: `docs/design/if_award_ui_review_2026-07-05.md`

## Jury Role

The judge evaluates debrief as an international software / app design entry, with Gold reserved for exceptional execution. The review intentionally rejects inflated internal scoring when the evidence still shows traditional desktop-tool patterns, over-dense information, or decorative future-facing motifs that do not reshape the product experience.

## Scorecard

| Criterion | Score | Strict Jury Rationale |
| --- | ---: | --- |
| Idea | 18 / 20 | The "knowledge debt for AI-assisted beginners" premise remains timely, memorable, and more specific than a generic course app or chatbot. A single knowledge-index pass does not change the conceptual ceiling; the remaining gap is real-use proof that this becomes a new learning behavior. |
| Form | 17 / 20 | The knowledge index now moves beyond a four-column backend table. Hidden headers, semantic domain/subdomain/concept rows, concept nodes, and inline concept -> evidence -> practice rails make the surface feel more product-native. The remaining weakness is still visual density: rectangular shells, scrollbars, and side-panel boundaries keep the page below Apple-level proportion and restraint. |
| Function | 18 / 20 | The one-column concept lineage is more useful for recall than a table because it shows what the project taught, where it came from, and how it moves toward practice. The right inspector is lighter, and semantic row roles support accessibility. The deduction is that first-time users still have to parse many compact labels. |
| Differentiation | 17 / 20 | This pass starts embedding the DNA/repair language into information structure instead of leaving it as decoration. However, the UI can still read as a refined dark productivity tool; the selected concept, evidence path, and practice proof do not yet form an unmistakably debrief-only experience. |
| Sustainability | 18 / 20 | Contrast, reduced-motion behavior, text-backed states, semantic row roles, and long-session comfort remain strong. The missing proof is final-submission evidence: production Mac footage, VoiceOver walkthrough, and continuous workflow recordings. |

Total: 88 / 100

## Verdict

The previous internal 99 / 100 Gold-readiness claim remains superseded by this stricter review. The previous strict score was 84 / 100; after the concept-lineage pass, the score rises to 88 / 100. debrief has moved beyond the "course-selling dark page" problem and now has a credible product direction, but it is not yet iF Gold / Red Dot Best of the Best quality.

Current state: strong award-candidate / finalist-quality prototype, not Gold-ready.

Gold-level target: the selected concept must become a product-native focus lens, not a lighter property panel. The page should make concept -> project evidence -> practice proof -> memory write-back feel like one continuous debrief-specific system.

## Largest Risks

1. Right-side concept detail still reads partly as a property inspector.
2. Left selection, right evidence, and top ledger still feel like adjacent modules rather than one continuous focus system.
3. The dark minimal style sometimes reads as generic premium productivity UI rather than a distinct debrief language.

## Next UI Priorities

1. Right-side concept inspector: turn it into a Concept Focus Lens that narrates concept -> project evidence -> practice proof -> memory write-back instead of listing fields.
2. Knowledge tree selection: make the selected lineage row, right focus lens, and top Knowledge Ledger respond as one connected spatial state.
3. Visual reduction: remove more nonessential rectangular boundaries and let only knowledge relationships carry the linework.
