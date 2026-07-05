# debrief UI Award Review

Date: 2026-07-05

Reviewer: iF / Red Dot UI Award Judge Agent

Status: split-view material and archive-transition pass complete. The latest UI is a stronger award-candidate direction, but it is still not Gold-level.

## Review Basis

This review uses public international award references:

- iF DESIGN AWARD criteria: Idea, Form, Function, Differentiation, Sustainability.
- iF 2026 jury process: online preselection, Final Jury, and Gold as special recognition.
- Red Dot Product Design distinction language: Red Dot: Best of the Best is the highest distinction for pioneering designs.
- Red Dot Communication Design context: Interface & User Experience Design is a recognized communication-design category.
- Apple HIG calibration: dark mode, color, motion, and material should support usability, hierarchy, and comfort rather than decoration.

Official references:

- https://ifdesign.com/en/faqs
- https://ifdesign.com/en/if-design-award-jury
- https://www.red-dot.org/pd
- https://www.red-dot.org/magazine/communication-design-at-the-highest-level-awarded-interface-user-experience-design
- https://developer.apple.com/design/human-interface-guidelines/color
- https://developer.apple.com/design/human-interface-guidelines/dark-mode
- https://developer.apple.com/design/human-interface-guidelines/materials
- https://developer.apple.com/design/human-interface-guidelines/motion

## Calibration Correction

The earlier "92 / 100 Gold-level" verdict is withdrawn.

That score treated a clearer product concept and a usable visual model as if they were already international-award craft. Under a stricter iF Final Jury / Red Dot Best of the Best lens, that was too generous. A Gold-level claim requires exceptional execution, mature interaction detail, accessibility proof, and a visual language that feels inevitable rather than merely improved.

## Submitted UI Evidence

Baseline screenshots:

- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/01_agent_discovery_current.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/02_curriculum_current.png`

Withdrawn loose-score attempt:

- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/15_agent_discovery_gold_attempt.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/16_curriculum_gold_attempt.png`

Previous strict re-review screenshots:

- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/17_agent_discovery_dna_star.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/18_curriculum_dna_star.png`

Latest accessibility and motion evidence:

- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/20_agent_discovery_accessible_dna.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/21_curriculum_accessible_dna.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/22_debt_map_motion_strip.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/23_debt_map_reduce_motion.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/24_agent_discovery_1024_accessibility.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/25_curriculum_1024_accessibility.png`

Latest split-view and archive-transition evidence:

- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/26_split_view_material_pass.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/27_lesson_archive_transition.png`

## Latest Strict Re-Review

Total: 90 / 100

| Criterion | Score | Jury Summary |
| --- | ---: | --- |
| Idea | 18 / 20 | The knowledge-debt recovery idea is strong, and the product now makes the diagnosis -> repair path visible in both project discovery and lessons. |
| Form | 18 / 20 | The lower-saturation system now extends into the code/chat split view, and the archive transition gives lessons a more polished state change. |
| Function | 18 / 20 | Keyboard activation, recursive layout cleanup, reduced-motion behavior, small-viewport checks, and completion feedback make the main flow more robust. |
| Differentiation | 18 / 20 | The repair star is a clearer product signature, and the archive feedback starts to extend the metaphor beyond a single widget. |
| Sustainability | 18 / 20 | Contrast tests, motion preference support, smaller viewport evidence, and reduced color load improve inclusive long-session use. |

Verdict: strong award-candidate quality, not Gold-level. The score is capped below 92 because the current evidence still lacks a real interaction video, full chat/code workflow coverage inside the running app shell, and a complete brand-motion system across loading, completion, archive, and project switching.

## Earlier Strict Re-Review

Total: 88 / 100

| Criterion | Score | Jury Summary |
| --- | ---: | --- |
| Idea | 18 / 20 | The knowledge-debt recovery idea is strong, and the product now makes the diagnosis -> repair path visible in both project discovery and lessons. |
| Form | 17 / 20 | The lower-saturation system, larger DNA-star diagnosis panel, quieter focus color, and motion strip improve craft. It still lacks the inevitability of a top award visual system. |
| Function | 18 / 20 | Keyboard activation, recursive layout cleanup, reduced-motion behavior, and small-viewport checks make the main flow more robust. |
| Differentiation | 18 / 20 | The repair star is now a clearer product signature and no longer reads as generic project/course UI alone. |
| Sustainability | 17 / 20 | Contrast tests, motion preference support, and smaller viewport evidence improve inclusive design, but full accessibility coverage is still incomplete. |

Verdict: credible award-candidate quality, not Gold-level. The score was capped below 92 because the evidence was mostly static screenshots and a frame strip; the product still needed richer transition behavior, more integrated brand motion, and broader accessibility proof before a finalist-level claim was credible.

## Previous Strict Re-Review

Total: 84 / 100

| Criterion | Score | Jury Summary |
| --- | ---: | --- |
| Idea | 18 / 20 | The knowledge-debt recovery idea is strong, and the product now makes the diagnosis -> repair path visible. |
| Form | 16 / 20 | The DNA-star graphic, lower-saturation palette, and calmer surfaces are much better. The interface still has some generic desktop-app patterns and a few strong blue controls. |
| Function | 17 / 20 | The project-to-lesson flow is understandable, and a layout-cleanup bug was fixed. The interaction evidence still needs stronger motion, reduced-motion, and state coverage. |
| Differentiation | 17 / 20 | The repair star gives debrief a memorable visual model, but the surrounding layout still resembles a polished project picker plus course reader. |
| Sustainability | 16 / 20 | Readability and cognitive load improved, but accessibility proof, motion preferences, and long-session comfort are not yet documented enough. |

Verdict: award-candidate direction, not Gold-level. The DNA-star pass moves the product away from a generic dark IDE and toward a distinct "knowledge repair" identity. It should not be submitted as Gold-ready yet.

## Remaining Deductions

1. Motion evidence is still a frame strip, not an in-product capture. A jury would need a short live clip showing transitions, hover/focus behavior, and the DNA phase in the actual workflow.

2. The visual system is calmer, but the product still relies on familiar desktop panels, sidebars, and reader cards. Gold-level differentiation needs stronger spatial identity across the whole app.

3. The repair star is stronger in the diagnosis panel, but the curriculum cockpit still treats it as one module. The metaphor should influence transitions, empty states, completion states, and progress.

4. Accessibility evidence now covers contrast, reduced motion, keyboard activation, and a 1024px viewport, but it does not yet cover screen-reader labels comprehensively or all secondary screens.

5. The score remains capped below finalist level because the current submission package lacks a real app-shell interaction video, written design rationale, and coverage of secondary screens such as calendar, knowledge tree, onboarding, and settings.

## Next Design Gate

Target the next strict gate at 92+ before claiming finalist readiness:

- Add in-product animated transitions from project diagnosis -> lesson cockpit.
- Extend the DNA repair metaphor to loading, project switching, and long-running generation states.
- Generate a short motion capture and include it in the review evidence.
- Add screen-reader accessible names for remaining secondary controls and panels.
- Bring calendar, knowledge tree, onboarding, and settings into the same calm material system.
