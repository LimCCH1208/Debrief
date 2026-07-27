# Build 1366 direct course resume verification

## Result

The Agent-memory home action now opens the exact persisted quest named by its
label. A button such as `继续第 2 关` no longer stops at the course map and asks
the learner to select the same quest again.

The route remains conservative when the project source or curriculum prompt
needs an update: those actions still open the course update flow instead of
entering a potentially stale lesson.

## State contract

- `project_course_status` carries the current lesson ID for ready, active,
  between-quest, review-due, and waiting-model states.
- The home resume band emits the project path and persisted lesson ID through a
  dedicated signal.
- Import and project-switch code preserves the requested lesson while an older
  project scan is winding down.
- Ordinary Agent project cards keep their existing map-first behavior.

## Verification

- Focused interaction suite: 190 passed.
- Full source suite: 1181 passed.
- Packaged suite: 1181 passed.
- Installed Build 1366 real-project model flow: passed.
- Restart resume entry: passed.
- Direct persisted-quest resume: passed.
- Return to complete course map with progress preserved: passed.
- Local code runtime attempts, separate-process restart, course refresh,
  Keychain cross-build, sandbox, idle-power, and native-crash gates: passed.

The final Computer Use pass was unavailable because macOS was locked. No unlock
or authorization boundary was bypassed. The installed executable had already
completed the same restart-and-click journey in an isolated application process
and produced the screenshots in this folder.

## Evidence

- `01-resume-entry.png`: persisted course entry before activation.
- `02-resumed-quest.png`: exact second quest immediately after activation.
- `03-course-map-after-resume.png`: full route after returning from that quest.
- `installed-flow-journey.json`: installed application journey assertions.
- `dmg-manifest.json`: Build 1366 package manifest.
- `idle-power.json`: foreground motion idle result.
- `native-crash-gate.json`: crash-report gate result.
