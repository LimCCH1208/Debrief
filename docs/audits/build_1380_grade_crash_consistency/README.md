# Build 1380 Grade Crash Consistency

## Scope

This round closes the remaining grading crash window between the durable
curriculum answer cache and the SQLite grading-intent marker.

- A submitted, ungraded answer is now treated as an interrupted grading request
  after restart, even when the process died before SQLite recorded `validating`.
- The course reopens the affected lesson and asks the learner to regrade the
  preserved answer.
- An in-flight worker or queued callback is not mistaken for a crashed request.
- A process exit after the XP event commits still repairs mastery and quest
  derivatives without awarding XP twice.

## Evidence

- `01-grade-crash-recovery.png`: preserved answer and explicit regrade action.
- `02-installed-build-1380.jpeg`: installed application launch with the real
  local Agent/project inventory intact.

## Verification

- Source revision: `e40f839`
- Installed application: `/Applications/debrief.app`
- Installed build: `1380`
- Full test suite: `1192 passed`
- Actual child-process termination after answer persistence: passed
- Actual child-process termination after XP commit: passed
- Duplicate XP after restart: `0`
- Live-model course flow and separate-process resume: passed
- Course refresh, spaced review and project-switch guards: passed
- Exercise sandbox: passed
- DMG checksum verification: passed
- Native crash gate: passed
- Foreground motion CPU: `3.295%` of one core
- RSS growth during motion sample: `0.016 MB`

The installed app detected that the local `debrief` source changed and offered
to update the retained course. The update was not triggered during acceptance,
so the user's saved course remains untouched until a valid model key is
available.
