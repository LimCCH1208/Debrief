# Build 1426 background cancellation audit

- Source commit: `f20f0f22a43ae2a40bf86c56214abbda4b29a652`
- Installed bundle: `/Applications/debrief.app`
- Bundle version: `0.1.0 (1426)`
- Local QA DMG: `dist/qa/debrief-0.1.0-1426-arm64-local-qa.dmg`

## Change

- Agent history import now checks project-switch and shutdown cancellation while
  reading bounded Claude Code, Codex, Cursor, Hermes, and compatible trace files.
- Model catalog discovery now checks cancellation before and after requests,
  between official-provider pages, and during transient retry waits.
- Cancelled work remains generation-gated, so a late response cannot overwrite
  the currently selected project or model route.

## Verification

- Source suite: `1221 passed`.
- Clean packaged suite: `1221 passed`.
- Model catalog, picker, parser, startup, import, model-failure, and main-window
  focused regressions: `180 passed`.
- Clean Mac QA package passed signing, DMG verification, Keychain migration,
  exercise sandbox, five-lesson course, model 401/429/503/timeout recovery,
  project switching, restart/resume, course refresh history, and native crash
  gates.
- Installed-app real-state audit found 9 Agent providers and 15 projects while
  preserving both the source and copied database/curriculum fingerprints.
- Installed-app real-project audit imported the debrief repository in 3.823
  seconds: 593 files, 1,852 concepts, 1,431 Agent-history rows across Codex,
  Cursor, and Hermes. Restart preserved all 14 lesson nodes.
- Idle foreground-motion gate: 2 visual timers at 800 ms, 2.7% of one CPU core,
  and 0 MB RSS growth.
- No residual installed-app process and no new native crash report.

## Evidence

- `real-project-course.png`
- `real-project-report.json`
- `real-state-report.json`
- `idle-power.json`
- `native-crash-gate.json`
