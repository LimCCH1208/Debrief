# Build 1054 code replay recovery

Build 1054 closes one contradictory recovery state in the code evidence page.
Before this build, a successful retry appended a new answer below the complete
failure receipt and the unfinished draft. The page therefore showed failure and
success at the same time.

## Product behavior

- A failed replay keeps the original user cue and replaces the unfinished draft
  with one recoverable error receipt.
- Retrying removes that failed attempt without duplicating the user cue.
- A successful retry leaves one complete answer and its three follow-up learning
  branches; the stale failure text is no longer visible.
- Database behavior is unchanged: the failed partial assistant response is not
  persisted, while the recovered complete answer is persisted once.

## Evidence

- Source commits: `66d07ab4`, `2abe0706`.
- Source suite: `850 passed`.
- Clean package suite: `850 passed`.
- Installed package smoke: product flow, quest flow, exercise sandbox, live model
  outage/retry, same-process restart, separate-process restart, and data-preserving
  reinstall all passed.
- Idle power: `3.108%` of one core, `290.531 MB` peak RSS, `0 MB` growth.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `/Applications/debrief.app`, build `1054`.
- Rollback app: `/Applications/debrief.app.build1053-pre1054-20260720-180301`.
- QA DMG: `dist/qa/debrief-0.1.0-1054-arm64-local-qa.dmg`.
- SHA-256: `f754bdc29ea4329acc2ea5120eb05518c34adae8a345da2f6e25f0824a03beb2`.

## Screenshots

- `live-model/screenshots/06-code-replay-network-retry.png`: one user cue and one
  recoverable failure receipt; no unfinished AI draft.
- `live-model/screenshots/07-code-replay-recovered.png`: the recovered answer and
  learning branches; no stale failure receipt.
