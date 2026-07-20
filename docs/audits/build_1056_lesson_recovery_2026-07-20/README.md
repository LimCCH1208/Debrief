# Build 1056 lesson generation recovery

Build 1056 closes a contradictory state in the course quest page. A failed
lesson-detail request previously left the active lesson row and global status
showing generation or reconnection while the recovery panel already required a
manual retry.

## Product behavior

- A user-facing lesson generation failure now settles the active row to
  `待重试` and replaces stale network progress with `节点生成中断 · 当前位置已保留`.
- The course progress header and global status settle to the same recovery
  state instead of implying that background work is still active.
- Clicking `重新生成当前节点` immediately restores the loading state before
  dispatching the retry.
- Successful generation clears the temporary row progress and records a
  concise completion status.
- Background prefetch failures remain silent and do not take over the learner's
  current lesson.

## Evidence

- Source commit: `f626f35`.
- Source suite: `850 passed`.
- Clean package suite: `850 passed`.
- Installed package smoke: product flow, quest flow, exercise sandbox, live
  model outage/retry, same-process restart, separate-process restart, relay
  evidence, and data-preserving reinstall all passed.
- Idle power: `2.398%` of one core, `291.031 MB` peak RSS, `0 MB` growth.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `/Applications/debrief.app`, build `1056`.
- Rollback app:
  `/Applications/debrief.app.build1054-pre1056-20260720-181513`.
- QA DMG: `dist/qa/debrief-0.1.0-1056-arm64-local-qa.dmg`.
- SHA-256: `9ffb1c01966ab2f21eaa451b37c6e60914d30838eaa6bbdacd6a36ad6864dedf`.

## Screenshot

- `live-model/screenshots/01b-lesson-generation-recovery.png`: the header,
  active lesson row, recovery panel, and global status all show the same settled
  retry state; no stale `生成中` or `正在重新连接` text remains.
