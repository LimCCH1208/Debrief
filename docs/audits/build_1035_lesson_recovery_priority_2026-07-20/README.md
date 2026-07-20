# Build 1035 lesson recovery priority QA

Build 1035 closes the model-work priority gap in the course flow. A failed
current lesson no longer starts retrying behind the learner, active answer
grading cancels speculative work, and successful prefetch stops at the next
lesson instead of chaining through the remaining course.

## Product changes

- A user-visible lesson generation failure persists `prefetch_suppressed`.
  Background work cannot silently retry that lesson; the learner keeps the
  route and chooses when to regenerate it.
- An explicit retry clears the suppression and restores the current node.
- Answer submission cancels speculative lesson prefetch so visible grading has
  priority over future content.
- Prefetch is limited to N+1. Completing that request does not recursively
  start N+2 and later lessons.

Source commits:

- `fb4d490 Prioritize active lesson model work`
- `d8244b9 Extend lesson recovery release evidence`

## Verification

- Clean detached-worktree build: 835 tests passed.
- Packaged live-model flow: 9 injected HTTP 503 responses across current lesson
  generation, answer grading, and code replay; all three visible recovery paths
  completed.
- Persistence: same-process and separate-process restart passed. The failed
  N+1 prefetch for `lesson_03` stayed suppressed after restart.
- Real-state compatibility: 9 Agent providers and 10 projects discovered from
  an isolated copy of the current user state in 0.226 seconds.
- Data protection: source database and isolated-copy logical hashes were
  unchanged; SQLite integrity remained `ok` with zero foreign-key violations.
- Runtime isolation: Seatbelt denied network access, no residual process
  remained, and no new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- Foreground-motion idle gate: 2.867% of one CPU core; 293.625 MB peak RSS;
  0 MB RSS growth.

## Artifact

- Installed app: `/Applications/debrief.app` (Build 1035, arm64)
- Previous app backup:
  `/Applications/debrief.app.build1032-backup-20260720-145418`
- QA DMG: `dist/qa/debrief-0.1.0-1035-arm64-local-qa.dmg`
- SHA-256:
  `c7ed304d76dc5c71582ba729c05c0fbcb2164ada2244b27377369fa5fcf4cc33`

The visible recovery state is captured in
`live-model/screenshots/01b-lesson-generation-recovery.png`. The full journey,
request log, restart screenshots, real-state report, database fingerprints,
and native crash report are stored beside this document.
