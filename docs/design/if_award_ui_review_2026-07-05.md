# debrief UI Award Review

Date: 2026-07-05

Reviewer: iF Design Award Judge Agent

Status: Current UI is not award-ready.

## Review Basis

This review uses the public iF DESIGN AWARD evaluation framework:

- Idea
- Form
- Function
- Differentiation
- Sustainability

The iF DESIGN AWARD FAQ describes these as the five clear criteria used for more objective and comparable judging. The iF award page further breaks them down into task/relevance/fit for purpose, emotional appeal/execution/aesthetics, usability/efficiency/user benefit, innovation/brand differentiation, and social benefit/sustainability.

Official references:

- https://ifdesign.com/en/faqs
- https://ifdesign.com/en/if-design-award-and-jury
- https://ifdesign.com/en/if-design-award-jury
- https://ifdesign.com/en/sustainability-if-design-award

## Submitted UI Evidence

Screenshots generated from the current PySide6 UI:

- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/01_agent_discovery_current.png`
- `/Users/a1-6/Documents/debrief/tools/test_reports/ui_audit/02_curriculum_current.png`

## Score

Total: 67 / 100

| Criterion | Score | Jury Summary |
| --- | ---: | --- |
| Idea | 15 / 20 | The product idea is valuable: turning AI coding history into knowledge-debt review and lessons. The UI does not yet make the knowledge-debt concept visually central. |
| Form | 11 / 20 | The interface is restrained, but still feels like an engineering prototype: large black surfaces, heavy borders, weak type hierarchy, and mechanical blue accents. |
| Function | 15 / 20 | The project picker and lesson outline are usable. The information density and beginner readability need stronger hierarchy. |
| Differentiation | 13 / 20 | The product concept is distinctive, but the UI still resembles a generic IDE, course player, or project picker. |
| Sustainability | 13 / 20 | The learning mission has social value, but contrast, small gray text, color semantics, and long-session readability need improvement. |

## Verdict

The current UI does not reach this year's international award level.

Award-candidate threshold: 85+

Near Gold-level threshold: 92+

Current score: 67

The core idea has award potential, but the product thinking has not yet been translated into a high-craft visual and interaction language. The current interface communicates "useful developer MVP" more strongly than "premium Mac learning product."

## Main Deductions

1. The agent selection screen lacks emotional pull. Claude Code, Codex, and Cursor cards are visually reduced to letter placeholders, so the screen feels like choosing a data source instead of rediscovering one's AI development history.

2. The project list reads like console output. Project title, date, tech stack, entry cues, and memory cues are stacked as raw text instead of becoming a review-ready project summary.

3. The curriculum page hierarchy is too flat. Sidebar, section header, code reference, paragraph cards, exercise, and actions compete in the same dark-blue system, making it hard for beginners to know where they are and what to do next.

4. The current Apple-like simplicity is mostly surface-level. The UI uses black, thin lines, and blue accents, but lacks Apple's spacing discipline, material layering, softened contrast, and precise type hierarchy.

5. Accessibility and long-session comfort are not strong enough. Several gray labels are low contrast, text is small, code blocks are dense, and blue carries too many meanings.

## Award-Level Design Direction

1. Make knowledge debt the core visual model. Each project should show a restrained review state: likely knowledge-debt count, most important concept gap, recommended learning path, and source agent history.

2. Redesign agent cards as source portraits. Each card should express project count, latest activity, recoverable context, and learning value, while still staying visually quiet.

3. Build a refined dark material system. Reduce hard borders and pure black blocks. Use two or three surface levels, softer separators, calibrated contrast, and lower-frequency accent color.

4. Turn the lesson page into a learning cockpit. The top of each lesson should show objective, estimated time, knowledge gap being repaired, completion condition, and next action.

5. Create debrief's own brand micro-language. Use a consistent loop such as Debt -> Understand -> Practice -> Archive, expressed through stable icons, state words, progress, and subtle motion.

## Next Design Gate

The next UI pass should target at least 85 / 100:

- Idea: 17+
- Form: 17+
- Function: 17+
- Differentiation: 17+
- Sustainability: 17+

The first implementation pass should focus on the highest leverage screens:

1. Agent discovery / project memory index screen.
2. Curriculum lesson page.
3. Shared theme tokens and component surfaces.

Only after these screens feel coherent should the rest of the app be normalized.
