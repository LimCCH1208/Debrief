# Build 1157 graphite course feedback audit

## Scope

- Restored the visible course flow to the restrained graphite language used by the classic split curriculum page.
- Removed the full-field blue/cyan cast from the next-quest and completion feedback overlay.
- Kept game-state motion and feedback, but limited color to route lines, endpoints, and state accents.
- Replaced visible `MISSION`, `OBSERVE`, `PREDICT`, and `VERIFY` labels with direct Chinese learning language.
- Retired active code replay streams on project switch so late output from the previous project cannot reach the new project UI or database.

## Verification

- Git commit: `7af590d9`
- Installed app: `/Applications/debrief.app`
- Installed build: `1157`
- Test suite: `932 passed`
- Packaged product-flow smoke: passed
- Packaged live-model recovery and separate-process resume: passed
- Exercise sandbox and curriculum cache recovery: passed
- Native crash gate: passed, no new `debrief` or `debrief-exercise-worker` reports
- Foreground motion idle: `2.614%` of one core; RSS growth `0.062 MB`
- DMG SHA-256: `14824a93b3befa92701cf6b74f405d493891a272cc20d2f031eed0e91f6773cc`

## Visual evidence

- `screenshots/01-course-map.png`: classic black/graphite split course view remains the primary route.
- `screenshots/09-process-restarted-next-quest.png`: next-quest feedback uses a neutral graphite field and direct Chinese labels, without a blue panel wash.
- `screenshots/10-process-restarted-next-lesson.png`: the next lesson returns to the same restrained split layout after process restart.
