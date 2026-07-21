# Build 1127 exercise ownership audit

## Scope

- Bind each freeform sandbox run to the project epoch, project ID, and session that started it.
- Drop a late result after the user switches projects instead of writing it into the new project.
- Persist a valid result to its starting session even if the active session changes during the run.
- Cancel and bounded-wait for an active sandbox worker when the exercise panel closes.

## Evidence

- Source commit: `1d864854208f34fcc5fbf136a0793e05776d2e42`
- Focused runtime and lifecycle tests: `135 passed`
- Full suite: `908 passed`
- Frozen package, product flow, live-model recovery, resume, DMG, Keychain, sandbox, power, and native crash gates: passed
- Cross-platform bundle smoke: passed, Build `1127`, source commit matched
- Installed app sandbox smoke: passed
- Foreground motion idle gate: `2.472%` of one core, `0.0 MB` RSS growth

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1127-arm64-local-qa.dmg`
- SHA-256: `ea62b96f3634c6169dcf7cbd884b7bbb82dc768bece652cc2758763f5edc70f4`
- Installed app: `/Applications/debrief.app`, bundle build `1127`

## Visual checkpoint

`code-evidence.png` records the current code evidence workspace containing the freeform practice entry point. This round changes lifecycle and persistence behavior, so no new decorative UI was introduced.

## Remaining platform boundary

The Windows AppContainer path and frozen bundle contract are covered by repository tests and the cross-platform bundle smoke. A native Windows machine acceptance run remains necessary before calling the Windows package release-ready.
