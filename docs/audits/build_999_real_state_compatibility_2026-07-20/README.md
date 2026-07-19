# Build 999 audit: installed Build 996 against current user state

The installed `/Applications/debrief.app` (`CFBundleVersion=996`) was launched
against an isolated copy of the current macOS debrief user-state directory.
The 372 MB source directory was only read for the copy and the final logical
database comparison. Keychain access was disabled, common provider-key
environment variables were removed, and macOS Seatbelt denied all network
access during the run.

## State under test

- Projects: 12
- Sessions: 4
- Messages: 10
- Agent history rows: 8,611
- Concepts: 13,735
- Learning node states: 69
- Quest runs: 1
- Active database: 30,048,256 bytes
- Database and parent-directory permissions: `0600` and `0700`

## Installed runtime

- App: `/Applications/debrief.app`
- Version: `0.1.0 (996)`
- Runtime: offscreen, normal motion enabled, automatic exit after 8 seconds
- Agent discovery: 9 providers / 11 projects in 0.121 seconds
- Process exit code: 0
- Residual `debrief` processes: 0
- Runtime `ERROR`, `CRITICAL`, traceback, abort, or segmentation-fault entries: 0
- External network: denied by `/usr/bin/sandbox-exec`

## Data and crash verification

- Pre-run database `integrity_check`: `ok`
- Post-run database `integrity_check`: `ok`
- Post-run foreign-key violations: 0
- Database byte size remained unchanged.
- Every table count remained unchanged.
- Pre-run and post-run logical dump SHA-256 remained identical:
  `1f02083c8ea40630d4f74a86ed0947295cac40f6eb7bcfa92d1a0230d0f4303a`.
- A fresh read of the original user database produced the same logical hash.
- No new native crash report appeared for `debrief` or
  `debrief-exercise-worker` after the audit marker.

Machine-readable evidence is retained in `pre-run-state.json`,
`post-run-state.json`, `state-comparison.json`, `source-data-check.json`, and
`native-crash-gate.json`; `verification-summary.json` combines the release
checks into one final boolean result. `startup-diagnostics.txt` contains only
startup diagnostics from the isolated copy.

## Boundary

This proves that the currently installed Build 996 can recover the current
real user-state shape, perform Agent discovery, remain alive for the bounded
runtime, and exit without corrupting the copied or original database. It does
not replace a physical pointer walkthrough of the installed UI, a paid-provider
request, Developer ID signing/notarization, or hosted Windows/Linux execution.
