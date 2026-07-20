# Build 1041 canonical database audit

> **WITHDRAWN / DO NOT INSTALL**
>
> Build 1041 passed its isolated migration checks, but a later rollback audit found
> that Build 1039 and Build 1041 would write different database files. A user who
> rolled back after a crash could therefore create two diverging progress histories.
> The migration was withdrawn before continued use. Build 1043 restores the shared
> historical database path and supersedes this build. This document is retained as
> evidence of the rejected approach, not as a current release claim.

Build 1041 moves durable learning state out of the historical `temp` directory and into the user-state root at `debrief.db`.

Existing users are migrated once through SQLite's backup API. The migration reads committed WAL data, verifies source and target integrity, compares their logical SHA-256 dumps, flushes the new file, and only then atomically publishes it. The historical `temp/debrief.db` is retained unchanged as a rollback snapshot. A failed copy leaves both original paths untouched.

## Provenance

- Source commit: `dc2865a17a35018ecea041851aad960002f5eff6`
- Withdrawn bundle: `/Applications/debrief.app.build1041-withdrawn-20260720-160816`
- Version/build: `0.1.0 (1041)`
- Architecture: `arm64`
- QA DMG: `dist/qa/debrief-0.1.0-1041-arm64-local-qa.dmg`
- SHA-256: `b04bde4be160bf37c09dc0cd212d8882869491ddaa4ccd07d1388d489975afac`
- Rollback bundle: `/Applications/debrief.app.build1039-backup-20260720-160031`

## Withdrawal finding

- Build 1039 writes `Application Support/debrief/temp/debrief.db`.
- Build 1041 writes `Application Support/debrief/debrief.db`.
- Rolling back after either build records new progress makes the two files diverge.
- Exit-time mirroring cannot make this safe because a rollback is most likely after
  an abnormal exit, when no final synchronization runs.
- Build 1043 therefore keeps the pre-1041 path for all rollback-compatible versions.
- The Build 1041 copy was retained as
  `debrief.db.build1041-withdrawn-20260720.bak`; it is no longer an active database.

## Verification

- Focused migration, lifecycle, real-state audit, and packaging suites: `61 passed`.
- Full source and clean detached-worktree suites: `847 passed`.
- Frozen product, quest, sandbox, model-recovery, same-process resume, and separate-process resume flows: passed.
- Real-state copy: migrated to the canonical path; logical database unchanged; original legacy copy unchanged; source database unchanged.
- Real-state discovery: 9 providers and 10 projects in 0.226 seconds; Seatbelt denied network; no residual process or native crash.
- Installed user state: old, canonical, and retained rollback databases share logical SHA-256 `4d65f344367bc7f507722af2506ab20a97c7d3fb80076614a29d0e99d63928e9`.
- Installed user state remains readable: 13 projects, 14,971 concepts, 82 lesson states, `integrity_check=ok`, and no foreign-key violation.
- Final `/Applications` live-model flow: passed through recovery, repair, settlement, process restart, and the next lesson.
- Final installed foreground-motion idle: 3.472% of one core; RSS 293.297 MB start/peak; 0 MB growth.
- Final installed native crash gate: no new report for `debrief` or `debrief-exercise-worker`.

The Mac remained locked during this round, so native mouse-click evidence could not be added. The final installed executable, not only the temporary build path, completed the frozen interaction and model-recovery flows.

## Evidence

- `real-state/report.json`
- `real-state/copy-pre-run-state.json`
- `real-state/copy-post-run-state.json`
- `real-state/copy-legacy-post-run-state.json`
- `installed-state-migration.json`
- `installed-live-model/journey.json`
- `installed-live-model/screenshots/01-course-map.png`
- `installed-live-model/screenshots/03-repair-route.png`
- `installed-live-model/screenshots/04-settlement.png`
- `installed-live-model/screenshots/10-process-restarted-next-lesson.png`
- `installed-runtime/idle-power.json`
- `installed-runtime/native-crash-gate.json`
