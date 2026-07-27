# Build 1428 bounded database shutdown audit

- Source commit: `d7aa22fb107365dbb746b0faa08e697774717cdb`
- Installed bundle: `/Applications/debrief.app`
- Bundle version: `0.1.0 (1428)`
- Local QA DMG: `dist/qa/debrief-0.1.0-1428-arm64-local-qa.dmg`

## Change

- Recovery backups now copy SQLite pages in bounded batches and inspect the
  shutdown signal between batches.
- Snapshot `quick_check` and schema verification use SQLite's progress handler
  to stop promptly during shutdown.
- A cancelled snapshot removes only temporary files and never replaces the last
  verified recovery copy.
- The final shutdown snapshot has a one-second budget. When it cannot finish in
  that budget, debrief keeps the committed WAL database, removes the incomplete
  snapshot, and closes the connection cleanly.

## Verification

- Source suite: `1223 passed`.
- Clean packaged suite: `1223 passed`.
- Persistence-focused suite: `102 passed`.
- A 109.6 MB SQLite stress sample containing 25,000 rows completed final
  snapshot and close in 0.142 seconds. `PRAGMA quick_check` returned `ok`, all
  rows remained, and no temporary recovery file remained.
- Mid-backup cancellation preserved the previous verified snapshot byte for
  byte and removed both temporary paths.
- A deliberately stalled background snapshot stopped before the database
  connection closed and stayed under the 0.5-second test gate.
- Installed-app real-state audit found 9 Agent providers and 15 projects while
  preserving source and copied database/curriculum fingerprints.
- Installed-app real-project audit imported 594 files, 1,848 concepts, and
  1,425 Agent-history rows in 3.791 seconds. Restart preserved all 14 lesson
  nodes.
- Clean package passed signing, DMG verification, Keychain migration, exercise
  sandbox, five-lesson course, model outage recovery, project switching,
  restart/resume, idle power, and native crash gates.
- Idle foreground-motion gate: 2 visual timers at 800 ms, 1.912% of one CPU
  core, and 0 MB RSS growth.
- No residual installed-app process and no new native crash report.

## Evidence

- `real-project-course.png`
- `real-project-report.json`
- `real-state-report.json`
- `idle-power.json`
- `native-crash-gate.json`
