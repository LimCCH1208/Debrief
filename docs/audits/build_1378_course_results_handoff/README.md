# Build 1378 Course Results Handoff

## Scope

This round closes the dead end shown after all course quests are complete.

- The completed course map now shows one clear `查看复盘轨迹` action.
- The action opens the replay calendar for the current project.
- Due spaced-review work still takes priority over the completed-course handoff.
- Restarted course state preserves the completed route and the results entry.

## Evidence

- `14a-complete-course-map.png`: completed route with the visible results action.
- `14b-course-results-handoff.png`: current-project replay trail opened from that action.
- `15-process-restarted-complete-course.png`: completed route after a separate-process restart.

## Verification

- Source revision: `0fb017a46bc4`
- Installed application: `/Applications/debrief.app`
- Installed build: `1378`
- Full test suite: `1189 passed`
- Live-model course flow: passed
- Separate-process resume: passed
- Spaced-review completion: passed
- Course refresh history and restart: passed
- Product flow and project-switch guards: passed
- Exercise sandbox: passed
- Native crash gate: passed
- DMG checksum verification: passed
- Foreground motion CPU: `3.616%` of one core
- RSS growth during motion sample: `0.016 MB`

The installed app also resumed the existing `debrief` course into the model-key
recovery screen without losing the selected DeepSeek route, consent, or course
progress. A real vendor request remains intentionally blocked until the user
re-enters a valid API key.
