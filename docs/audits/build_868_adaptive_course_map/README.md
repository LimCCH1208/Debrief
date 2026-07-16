# Build 868 adaptive course map audit

## Problem

Build 867 removed the no-model dead end, but every indexed project received the
same small route. The real debrief index contains more than 3,000 concept rows;
compressing it to seven quests did not provide enough project coverage to call
the route complete.

## Behavior

- Local project quests now scale with indexed complexity.
- Projects with fewer than 30 meaningful concepts keep a short 3-4 quest core.
- Projects with at least 30, 100, or 500 meaningful concepts receive 6, 8, or
  10 project-specific quests respectively.
- Source areas are sampled before a second pass fills the remaining route, so a
  large project is not represented by several neighboring symbols from one file.
- Private implementation symbols are excluded from learner-facing quest titles.
- Projects with test evidence receive a separate validation and error-path quest.
- The language entry, cross-module data-flow quest, and final integrated review
  remain present for every route.

The real debrief project now produces 14 ordered quests:

- 1 language/entry quest
- 10 project-specific quests
- 2 architecture and validation quests
- 1 integrated review quest

## Evidence

- [Course map top](01-course-map-top.png)
- [Validation and integrated review](02-course-map-validation-and-review.png)
- Focused course tests: 74 passed.
- Full suite: 613 passed.
- Product flow, quest flow, and exercise sandbox package smoke: passed.
- Installed app: `/Applications/debrief.app`, Build 868, executable byte-matches
  `dist/debrief.app`, strict code-signature verification passed.
- QA DMG: `dist/qa/debrief-0.1.0-868-arm64-local-qa.dmg`.
- SHA-256: `cf610494410dd802fc42b5ab2088b139b953f5ce0c63a6c299f15f05c43f5878`.
- No new debrief crash report appeared during package or installed-app launch.

macOS remained locked for the final Computer Use pass. The two screenshots use
the production `CurriculumView` and the real debrief database, but are recorded
as deterministic visual evidence rather than an unlocked installed-window claim.
