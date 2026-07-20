# Build 1049 pending grading recovery QA

## Scope

Build 1049 fixes two persistence gaps in the course-first learning flow:

1. A saved answer waiting for model grading now routes back to its exact lesson when the course is reopened or the process restarts.
2. A grading transport failure now persists `grading_interrupted`, so a later restart still presents the saved answer and explicit retry/model-selection actions.

The source fix is commit `1c1d4992e158` (`Resume persisted grading after restart`).

## Real-state reproduction

The current user database contained project `9` (`debrief`), lesson `lesson_01`, and a stale `learning_quest_run.beat=waiting_model_grade` record from `2026-07-19T17:58:43`. The pending answer was still present in the cached curriculum JSON.

The complete real data directory was copied to an isolated temporary directory before launching the source build. No credentials were copied into the process environment. The recovered view met every assertion in `real-pending-grade-assertions.json`:

- exact lesson `lesson_01` opened automatically;
- saved answer remained intact;
- the recovery body was visible;
- the model setup requirement remained active;
- the visible title and button explained the next action.

The screenshot is `real-pending-grade-recovery.png`. The deterministic renderer captured the same state in `deterministic-pending-grade.png`.

## Verification

- Focused regression tests: 6 passed.
- Related curriculum and shell tests: 99 passed.
- Full source suite: 846 passed in 21.81 seconds.
- Clean Build 1049 package suite: 846 passed in 42.41 seconds.
- Product, course, and live-model recovery chains passed in the clean frozen package.
- Installed Build 1049 real-state audit restored 9 providers and 10 projects in 0.128 seconds; source and copied databases were unchanged.
- LaunchServices startup discovery completed in approximately 0.150 seconds.
- Installed live-model smoke passed the cross-platform model flow.
- Seatbelt denied network access during the real-state compatibility audit.
- No new native crash reports appeared for `debrief` or `debrief-exercise-worker`.
- Foreground motion idle: 2.507% of one CPU core, 290.516 MB RSS peak, 0 MB RSS growth.

## Artifact

- DMG: `debrief-0.1.0-1049-arm64-local-qa.dmg`
- SHA-256: `3bb35411072eb35d0cd220df7dce6ff49a46b8a2e1b378f604d48de85db69f6d`
- Installed app: `/Applications/debrief.app`, Build 1049
- Rollback copy: `/Applications/debrief.app.build1047-pre1049-20260720-172329`

This round changes recovery and routing behavior only. It does not add a new lesson mechanic or alter the retained Agent-selection home page.
