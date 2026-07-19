# Build 987 Real-State Compatibility

The installed Build 987 App was launched against an isolated copy of the
current macOS debrief user-state directory. The original 372 MB data directory
was read only for this audit. Keychain access and external model requests were
disabled.

## State Under Test

- Projects: 12
- Sessions: 4
- Concepts: 13,735
- Learning node states: 69
- Quest runs: 1
- Database permissions: `0600`
- Parent data directories: `0700`

## Installed Runtime

- App: `/Applications/debrief.app`
- Version: `0.1.0 (987)`
- Runtime: offscreen with normal motion enabled
- Agent discovery: 9 providers / 11 projects in 0.133 seconds
- Runtime duration: 8 seconds
- Keychain: disabled
- External model traffic: unavailable because no session API key was loaded

## Verification

- Process exit: clean, with no installed App process left behind.
- Runtime log: no `ERROR`, `CRITICAL`, or traceback entry.
- Native crash gate: no new report for `debrief` or
  `debrief-exercise-worker`.
- Post-run database: `integrity_check=ok`.
- Post-run foreign-key violations: 0.
- All table counts listed above remained unchanged.
- Original and post-run copied database logical dump SHA-256:
  `99856f9de65736097a5c2c34c854fb4573f99d8e4f1f9acca9eea2ed85f80333`.

The historical `crash.log` in the copied state remained unchanged at its July
17 timestamp; its old packaged-smoke `PySide6.QtTest` failure was not repeated.

## Remaining Boundary

This proves Build 987 can recover the real data shape without corrupting it or
crashing during startup. It does not replace the visible Agent-to-course click
walkthrough, which still requires an unlocked desktop session.
