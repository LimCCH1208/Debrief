# Build 1368 abrupt-exit recovery verification

## Scope

- Audited the current SQLite implementation instead of relying on the older review.
- Verified WAL, per-connection busy timeout, foreign keys, single-instance locking,
  transactional writes, two verified recovery snapshots, and corruption isolation.
- Added a regression test that commits a learning checkpoint and XP, kills the writer
  process, reopens the database, and verifies the exact learning state and integrity.

## Results

- `tests/test_db_migration.py`: 19 passed.
- Full source and packaged suite: 1182 passed.
- Installed app: `/Applications/debrief.app`, Build 1368.
- Real project: `/Users/a1-6/Documents/debrief` (539 files, 1859 concepts).
- Installed live-model journey passed, including direct lesson resume after restart,
  project switching, course completion, spaced review, model recovery, and Keychain
  recovery.
- DMG verification, exercise sandbox, quest motion, curriculum cache recovery,
  cross-platform model flow, and native crash gates passed.
- Idle gate passed at 2.51% of one core with 0.016 MB RSS growth.
- No residual installed-app process remained after the journey.

## Evidence

- `journey.json`: structured installed-app assertions.
- `release-manifest.json`: Build 1368 release gates and source commit.
- `idle-power.json`: bounded foreground-motion idle measurements.
- `native-crash-gate.json`: no new crash reports for the app or exercise worker.
- `screenshots/05b-restart-resumed-quest.png`: restart returned directly to the
  persisted lesson.
- `screenshots/08-process-restarted-course-map.png`: completed checkpoint and next
  course position remained visible after a separate process restart.
