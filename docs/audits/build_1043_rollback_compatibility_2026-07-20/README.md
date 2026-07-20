# Build 1043 rollback compatibility audit

Build 1043 withdraws the Build 1041 database-location migration. All supported
rollback versions continue to use `Application Support/debrief/temp/debrief.db`,
so a crash followed by a rollback cannot split learning progress across two active
SQLite files.

## Provenance

- Source commit: `107d7ab69e7061b703c4aa112072c427110ab051`
- Installed bundle: `/Applications/debrief.app`
- Version/build: `0.1.0 (1043)`
- Architecture: `arm64`
- QA DMG: `debrief-0.1.0-1043-arm64-local-qa.dmg`
- SHA-256: `b0b1a2a7b3570d984e31659bfa16beb3692c10a0d1c9b733b7192b57780f4000`
- Rollback bundle: `/Applications/debrief.app.build1039-pre1043-20260720-161831`
- Withdrawn Build 1041 bundle:
  `/Applications/debrief.app.build1041-withdrawn-20260720-160816`

## Verification

- Source suite and clean detached-worktree suite: `842 passed` in each run.
- Product, quest, exercise sandbox, model-recovery, same-process resume, and
  separate-process resume flows: passed.
- New regression test leaves a root-level Build 1041 database copy byte-for-byte
  untouched and initializes the active database only at the historical path.
- Installed real-state audit: 9 providers, 10 projects, 0.229 second discovery,
  network denied by Seatbelt, clean exit, no residual process, and no native crash.
- Real database remained unchanged and readable: 13 projects, 14,971 concepts,
  82 learning-node states, `integrity_check=ok`, and zero foreign-key violations.
- The withdrawn copy had the same logical contents before it was renamed to
  `debrief.db.build1041-withdrawn-20260720.bak`; no data was deleted.
- Installed live-model flow passed injected 503 recovery, repair generation,
  settlement, process restart, and next-lesson entry.
- Frozen foreground-motion idle: 2.919% of one core; RSS 293.516 MB start/peak;
  0 MB growth.
- Native crash gate: no new report for `debrief` or
  `debrief-exercise-worker`.

## Evidence

- `real-state/report.json`
- `real-state/source-pre-run-state.json`
- `real-state/source-post-run-state.json`
- `installed-live-model/journey.json`
- `installed-live-model/screenshots/01-course-map.png`
- `installed-live-model/screenshots/03-repair-route.png`
- `installed-live-model/screenshots/04-settlement.png`
- `installed-live-model/screenshots/10-process-restarted-next-lesson.png`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`
- `dmg.manifest.json`
