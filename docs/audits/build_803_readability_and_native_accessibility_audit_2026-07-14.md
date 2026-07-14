# Build 803 readability and native accessibility audit

Date: 2026-07-14

## Scope

This pass audited the packaged macOS app at 1159 x 768 across the five primary routes. The project-memory entry screen already met the approved readability target, so its layout and typography were left unchanged. Changes were limited to small, continuously read text in the course, code-evidence, concept-ledger, replay-trail, and shell-status surfaces.

## Findings and corrections

1. Course quest: the teacher sentence, project handoff labels, progress readout, part heading, and recovery route labels were below the surrounding reading scale. These custom-painted labels now use 9-12 pt fonts.
2. Code evidence: file names and evidence metadata, review-route stages, viewport headings, practice stages, and practice editor labels now use 8-10 pt fonts instead of 6-9 pt.
3. Concept ledger: mastery stages, source trace, concept metadata, status labels, focus details, action labels, and tree-row metadata now use 9-11 pt fonts.
4. Replay trail: heat-map labels, empty-trail stages, day-summary stages, and recent-replay ledger text now use 9-10 pt fonts.
5. Global status floor: actionable status and project-memory state now use 10 pt and 9 pt fonts.

The deliberately decorative pixel codes remain small. They are not the only carrier of an action, state, or explanation.

## Visual evidence

- Course before: `font_readability_2026-07-14/01-course-before.png`
- Course final: `font_readability_2026-07-14/10-course-final.png`
- Code evidence before: `font_readability_2026-07-14/03-code-before.png`
- Code evidence final: `font_readability_2026-07-14/11-code-final.png`
- Concept ledger before: `font_readability_2026-07-14/04-concept-before.png`
- Concept ledger final: `font_readability_2026-07-14/12-concept-final.png`
- Replay trail before: `font_readability_2026-07-14/05-calendar-before.png`
- Replay trail final: `font_readability_2026-07-14/13-calendar-final.png`

The final screenshots show no text clipping, overlap, broken row height, or navigation shift after the font increases.

## macOS accessibility evidence

`KnowledgeTreeView` and `CalendarPanel` are custom-painted document pages. A native `QAccessible.Role.Document` bridge now exposes both pages to macOS Accessibility.

The packaged build returned:

- Concept ledger: page name, total/domain/learning/mastered counts, an eight-concept preview, and the current concept focus with status and source.
- Replay trail: page name, page description, generation path, empty-state title and explanation, source, record format, and next action.

Tree items also carry accessible text and descriptions. macOS Computer Use did not enumerate every individual `QTreeWidget` row, so the document summary intentionally exposes the preview and current focus as a reliable fallback.

## Verification

- Focused UI suite: 87 passed.
- Full build suite: 491 passed.
- Packaged app: build 803, arm64, ad-hoc signed.
- Real app traversal: course, code evidence, concept ledger, and replay trail captured from the packaged app.
- Crash check: no new `debrief*.ips` report after the build 803 traversal.
- QA DMG: CRC valid, read-only mounted app launch passed, exercise sandbox smoke passed.
- SHA-256: `3aa26c7bb4beb83e1ad5cc035ddb80c9fe23def5260c6405b069aa8714855688`.

## Remaining boundary

VoiceOver's final spoken order and rotor grouping still require a manual VoiceOver session. Public distribution remains blocked on Developer ID signing and Apple notarization, not on this UI pass.
