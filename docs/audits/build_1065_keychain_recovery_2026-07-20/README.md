# Build 1065 model credential recovery QA

## Scope

Build 1065 replaces the local QA certificate trust workflow with an explicit,
stable ad-hoc designated requirement. Local builds no longer change macOS trust
settings or the user's keychain search list. Developer ID signing remains the
release path.

## Installed product evidence

- `/Applications/debrief.app` reports Build 1065 and passes strict deep
  signature verification.
- Its designated requirement is `identifier "ai.debrief.app"`, without a
  build-specific `cdhash`.
- The installed UI restored the real debrief project at the persisted
  `waiting_model_grade` checkpoint.
- The answer remained saved. The lesson offered one direct `选择复盘模型`
  command and promised to continue grading after setup.
- The model picker retained the DeepSeek endpoint and model ID, explained that
  the old credential could not be read, and required one API Key re-entry.
- No credential was entered or recorded during QA.

See `01-installed-model-recovery.png` for the installed model recovery page.

## Real-state compatibility

The installed App was run against an isolated copy of
`~/Library/Application Support/debrief` with network access denied by macOS
Seatbelt and keychain access disabled.

- 9 Agent providers and 14 projects restored in 0.145 seconds.
- The copied database remained unchanged.
- The source database remained unchanged.
- No residual process remained.
- No new native crash report was produced.

The sanitized report is in
`../build_1065_real_state_2026-07-20/report.json`.

## Verification

- Full package suite: 859 passed.
- Mounted DMG quest, product, exercise sandbox, and live-model recovery flows
  passed.
- Foreground animation idle gate: 3.802% of one CPU core, 0.031 MB RSS growth.
- Installed Build 1065 passed strict signature verification and a fresh native
  crash gate.

Product changes are commits `5c2192f7` and `719adee5`.
