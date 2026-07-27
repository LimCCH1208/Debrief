# Build 1364 course upgrade status verification

## Result

Build 1364 no longer presents an existing cached course as a brand-new project
when its prompt schema or project evidence needs an update.

- Existing routes are labelled `更新课程`, not `生成课程`.
- The UI states that learning progress will be preserved.
- Opening the update restores the existing 14-lesson course map.
- The installed executable used for desktop acceptance was
  `/Applications/debrief.app/Contents/MacOS/debrief`.

## Verification

- Targeted tests: 130 passed.
- Full source suite: 1181 passed.
- Packaged suite: 1181 passed.
- Packaged live-model flow: passed against the installed Build 1364 binary.
- QA DMG checksum, Keychain gate, sandbox gate, idle-power gate, and native
  crash gate: passed.
- Isolated stale-course desktop flow: update status shown, then 14 lessons
  restored.
- Real-user desktop flow: existing debrief route shown as updateable, then 14
  lessons restored.

## Evidence

- `01-existing-course-update-status.jpeg`: isolated stale cached-course status.
- `02-updated-course-map.jpeg`: isolated route after update.
- `03-real-user-existing-course.jpeg`: real local course update entry.
- `04-real-user-course-map.jpeg`: real local 14-lesson route after update.
- `05-installed-flow-course-map.png`: packaged course map smoke.
- `06-installed-flow-settlement.png`: packaged lesson settlement smoke.
- `07-installed-flow-restarted-course.png`: packaged restart persistence smoke.
- `installed-flow-journey.json`: complete packaged journey result.
- `installed-process.txt`: accepted executable and bundle build.

## Scope

This round changes only course-state inspection and its project-memory
presentation. It does not alter lesson content, progress records, provider
credentials, or the user's unrelated working-tree files.
