# Build 843 Quest Flow Audit

## Scope

- Kept teaching and course-first progression after removing character teachers.
- Removed the second mandatory confirmation after every graded checkpoint.
- Kept mission entry and lesson settlement as explicit learner-controlled story beats.
- Changed checkpoint, streak, repair, and repair-complete beats into short,
  click-through transient signals that dismiss automatically.
- Replaced the centered modal-card treatment with an open cinematic field for
  story beats and an unboxed lower signal band for transient feedback.
- Removed the broken teacher-motion renderer and repaired the provider-neutral
  course quest animation audit tool.
- Added a frozen-App `--quest-flow-smoke` and made the mounted-DMG QA gate run
  it without network, database, credentials, or a paid model request.

## Evidence

- `01-course-map.png`: course-first route before entering a lesson.
- `02-mission-entry.gif`: learner-controlled mission entry sequence.
- `02-mission-entry-mid.png`: readable midpoint of the mission entry animation.
- `03-chain-feedback.gif`: non-blocking, auto-dismissing correct-chain signal.
- `03-chain-feedback-mid.png`: readable midpoint of transient feedback.
- `04-mastery-receipt.png`: explicit lesson settlement and next-quest action.
- `05-live-build843-course-map.jpg`: frozen Build 843 running the real local
  `screen-assistant` 23-quest route without requesting paid model output.

## Interaction Contract

- `story_intro` and `lesson_complete` keep focus, keyboard activation, and an
  explicit action button.
- `checkpoint_clear`, `correct_chain`, `repair_open`, and `repair_complete` do
  not steal focus, accept no mouse input, show no duplicate continue action,
  and dismiss after their event-specific duration.
- Reduced-motion mode still presents the complete state without route motion.

## Verification

- `545 passed` in the complete test suite.
- The mounted DMG passed both the exercise sandbox smoke and the new
  network-free quest-flow smoke.
- The installed app launched twice while preserving the existing user data and
  SQLite database.
- Real Mac foreground acceptance opened the local `screen-assistant` course map
  and exited cleanly. Lesson details were intentionally left unopened because
  the current cache would regenerate them through the selected paid provider.
- QA image: `debrief-0.1.0-843-arm64-local-qa.dmg`
- SHA-256: `e3a61b6386cc909b6827b5dd7bd5072f006183dbaa18e06960e3fa6cb9b90ed8`
- The QA build is arm64 and ad-hoc signed. Developer ID signing and Apple
  notarization remain release-channel requirements.
