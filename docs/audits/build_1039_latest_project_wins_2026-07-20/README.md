# Build 1039 latest-project-wins audit

Build 1039 closes three cross-project races that could make the visible project disagree with background work:

- Selecting project B while project A is importing now interrupts A and processes B next. Late progress, success, or failure from A cannot publish into B's UI.
- A daily-summary worker is stamped with its source project. Switching projects retires the worker, drops late callbacks, and persists only to the captured project ID.
- A lesson sandbox run is stamped with its source project. A receipt from the previous project cannot update an exercise with the same lesson ID in the new project.

The frozen product-flow smoke deliberately starts a delayed import for A, selects B, verifies that A receives a cancellation request and cannot own completion, then verifies that B is processed next.

## Build provenance

- Source commit: `029f22eb163117d378d81b4c32342472770e992d`
- Bundle: `/Applications/debrief.app`
- Version/build: `0.1.0 (1039)`
- Architecture: `arm64`
- QA DMG: `dist/qa/debrief-0.1.0-1039-arm64-local-qa.dmg`
- SHA-256: `7e34c233c520c97f036e1f3ea61c62032b72f5961a716a4c474a7f4c2f0f0b48`
- Rollback copy: `/Applications/debrief.app.build1037-backup-20260720-153750`

## Verification

- Clean detached-worktree suite: `841 passed`.
- Frozen product flow: passed, including latest-import-wins and project-switch isolation.
- Installed live-model flow: passed through course map, recovery, repair, settlement, same-process restart, separate-process restart, and the next lesson.
- Real user-state compatibility: Build 1039 discovered 9 providers and 10 projects in 0.220 seconds; source and copied databases remained unchanged.
- Sandbox boundary: network denied by Seatbelt; no residual processes.
- Foreground-motion idle: 1.934% of one core; RSS 293.703 MB start/peak; 0 MB growth.
- Native crash gate: no new reports for `debrief` or `debrief-exercise-worker`.

## Visual evidence

- `live-model/screenshots/01-course-map.png`
- `live-model/screenshots/01b-lesson-generation-recovery.png`
- `live-model/screenshots/03-repair-route.png`
- `live-model/screenshots/04-settlement.png`
- `live-model/screenshots/10-process-restarted-next-lesson.png`

Machine-readable reports are retained in `live-model/journey.json`, `real-state/report.json`, and the DMG sidecars under `dist/qa/`.
