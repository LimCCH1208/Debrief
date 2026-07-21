# Build 1081 model catalog recovery audit

- Product source commit: `ab29bba8d634a523777bbaf7dd144f3b01a5c469`
- Build: `1081`
- QA DMG SHA-256: `dc4ec0da2d846531e2e99b2a23d6f84d1c37bbf28cf98518cad217607872dc0d`
- Installed app: `/Applications/debrief.app`

## Result

The model picker now gives the catalog pane explicit idle, API-key recovery,
loading, empty, error, and ready states. When macOS cannot reuse the previous
Keychain item, the installed app says that the model ID and API Base are still
preserved, asks for the API key again, and no longer leaves a blank model list.

The fresh-machine package gate can run before `.venv` exists by selecting a
usable Python interpreter. Bounded QA shutdown now re-arms its exit timer while
startup workers drain, removing the event-loop race that could leave a smoke
process alive after the first timer fired.

Build 1081 completed with 876 tests, DMG verification, exercise sandbox, quest
flow, live-model recovery, idle-power, and native-crash gates passing. The
standalone cross-platform verifier hit one 30-second cold-run timeout directly
after packaging; controlled native-keychain and no-key reproductions exited in
1.6 and 11.6 seconds, and the complete verifier then passed on the same bundle.

The installed app also passed the isolated real-state audit:

- 9 Agent providers and 15 projects discovered in 0.233 seconds
- original user database unchanged
- isolated database copy unchanged
- network denied by the audit sandbox
- no native crash report or residual process

## Evidence

- `01-installed-model-recovery.png`: installed Build 1081 recovery state
- `build-provenance.json`: provenance copied from the packaged bundle
- `real-state/report.json`: isolated real-user-state result
- `real-state/source-pre-run-state.json` and `source-post-run-state.json`:
  matching source database fingerprints
- `real-state/native-crash-gate.json`: native crash audit
