# Build 1051 lesson entry action QA

## Problem

The full lesson page already had a command that jumped directly to the active checkpoint, but it lived below the lesson cockpit. Inside the real `1280 x 820` main window, the lesson viewport is only about `790 x 333`, so the command fell below the first screen. A beginner entering the second quest saw a readable summary but no obvious next action.

## Change

- Moved the single primary command into the lesson cockpit beside the route explanation.
- Kept the checkpoint rail as navigation and progress only, removing its duplicate command.
- Preserved the same jump behavior: the command scrolls to and focuses the active checkpoint.
- Updates the command to `继续当前检查` after an attempted or restored answer and `查看归档条件` after completion.
- Added a deterministic `790 x 333` scene matching the real main-window lesson viewport.

The product change is commit `ec3e435ff48e` (`Keep the lesson action visible on entry`).

## Evidence

- `deterministic-main-viewport.png`: exact compact viewport with the command visible before scrolling.
- `live-model/screenshots/10-process-restarted-next-lesson.png`: installed Build 1051 after completing quest one, restarting in a separate process, entering quest two, and rendering its real lesson screen.
- `live-model/journey.json`: transfer gate, settlement, same-process restart, separate-process restart, next-quest entry, checkpoint roles, and failed-prefetch suppression all passed.
- `real-state/report.json`: installed App restored 9 providers and 10 projects in 0.119 seconds; source and copied databases remained unchanged.

## Verification

- Focused lesson, rendering, accessibility, and live-flow tests: 61 passed.
- Full source suite: 849 passed in 22.07 seconds.
- Clean package suite: 849 passed in 44.31 seconds.
- Frozen product, exercise sandbox, quest, and live-model recovery chains passed.
- Foreground motion idle: 2.431% of one CPU core, 290.562 MB RSS peak, 0 MB RSS growth.
- No new native crash reports for `debrief` or `debrief-exercise-worker`.
- Real-state audit ran with Seatbelt network denial and left no residual process.

## Artifact

- Installed App: `/Applications/debrief.app`, Build 1051
- DMG: `debrief-0.1.0-1051-arm64-local-qa.dmg`
- SHA-256: `1c2c3c0dab2a2278285465e3d72ad746e4c6d857dc03e35cd8b31d2e8f3feee3`
- Rollback copy: `/Applications/debrief.app.build1049-pre1051-20260720-174504`

This round changes lesson entry hierarchy only. Course content, grading, persistence, Agent selection, and the retained home page are unchanged.
