# Build 1332 installed click-through

- App: `/Applications/debrief.app`
- Build: `1332`
- Git commit: `3845a465f5e0c36315b149f91321c7fde7db356b`
- Date: `2026-07-27`

## Verified

- Agent overview loaded 9 detected providers and exposed project counts.
- Codex opened a three-project detail view with stable course actions.
- Hermes opened a three-project detail view instead of remaining on the overview.
- Gemini CLI opened a specific zero-project state and offered local folder selection.
- Model settings opened the dedicated model picker without changing credentials.
- The model picker exposed official/relay selection, API Base, API Key, live catalog,
  manual model ID, outbound-data notice, and consent state.
- Cancelling both dialogs returned to the original Agent detail state.
- No new entry was appended to the application crash log during the click-through.

## Supporting gates

- Full source suite: `1173 passed`.
- Frozen live-model flow: passed.
- Project switch and original-course return: passed.
- Real-state compatibility: 15 projects, 9 providers, database and curriculum cache unchanged.
- Idle power: 2.501% of one core, 0.062 MB RSS growth over the measured interval.
- Native crash gate: passed for `debrief` and `debrief-exercise-worker`.
