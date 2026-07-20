# Build 1045 Agent launch audit

Build 1045 removes Git subprocesses from startup Agent discovery. A normal
LaunchServices launch had been spending about 16 seconds waiting for Git to
inspect projects under macOS-protected Documents folders.

## Artifact

- Version/build: `0.1.0 (1045)`
- Source commit: `2ccd8b213d52b88479f0f9fec5e19b8c756833ca`
- QA DMG: `debrief-0.1.0-1045-arm64-local-qa.dmg`
- SHA-256: `5333a0e69a9b584650a7083d103b20683ec8316dcf97112a8d9f4d90da4fbdc4`
- Installed App: `/Applications/debrief.app`
- Rollback bundle: `/Applications/debrief.app.build1043-pre1045-20260720-163821`

## Root cause and fix

The pre-fix App launched by `open -na` scanned 9 providers / 9 projects in
16.184-16.217 seconds. Process sampling found two sequential, eight-second Git
waits for `quant-New-project-2` and an empty `学习` directory.

Startup discovery now uses only bounded shallow markers, `PROJECT_MEMORY.md`,
or an existing local Git index. Full Git validation remains on the explicit
project import path. The post-fix LaunchServices run scanned 9 providers / 10
projects in 0.152 seconds and spawned no Git child process.

## Verification

- Clean package suite: 843 tests passed.
- Focused discovery suite: 43 tests passed.
- Installed LaunchServices scan: 0.152 seconds, 9 providers / 10 projects.
- Isolated real-state scan: 0.121 seconds, 9 providers / 10 projects.
- Real 29 MB database: source and isolated copy unchanged; integrity checks
  passed and no residual process remained.
- Live-model flow: lesson generation recovery, network retry, repair route,
  transfer check, settlement, same-process recovery and separate-process
  recovery passed; 55 XP and the next quest were persisted.
- Foreground-motion idle gate: 2.232% of one CPU core, 290.219 MB peak RSS,
  0 MB RSS growth.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.

Evidence is stored in `launch-services.json`, `real-state/`, `live-model/`,
`idle-power.json`, `native-crash-gate.json`, and the DMG manifest/checksum in
this directory.
