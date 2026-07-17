# Build 895: provider-native model selection

## Scope

- Keep provider model IDs separate from LiteLLM routing prefixes.
- Preserve existing official-provider and relay configurations without rewriting them.
- Verify the installed app keeps the active course checkpoint when model setup is cancelled.

## Result

- The picker shows `deepseek-v4-pro`, while the saved runtime route remains `deepseek/deepseek-v4-pro`.
- Live `/models` results place the provider-returned `model_id` in the editable field; routing is added only when values are saved.
- A saved relay route such as `openai/anthropic/claude-opus-4-6` round-trips as the provider model ID `anthropic/claude-opus-4-6` in the UI.
- The installed Build 895 flow remained on the same lesson after `Codex -> quant-New-project-2 -> lesson 1 -> choose model -> cancel`.

DeepSeek's current official documentation names `deepseek-v4-pro` and `deepseek-v4-flash` as API model parameters, so the picker now mirrors the provider-native value instead of exposing debrief's routing prefix: <https://api-docs.deepseek.com/updates/>.

## Verification

- Focused model picker and route tests: `31 passed`.
- Full source suite: `644 passed`.
- QA packaging suite: `644 passed`, product-flow smoke, live-model flow, relay evidence, exercise sandbox, quest flow, and native crash gate passed.
- Installed app: `0.1.0 (895)`, `arm64`, strict ad-hoc signature verification passed.
- Post-walkthrough native crash gate: no new `debrief` or `debrief-exercise-worker` reports.
- QA DMG SHA-256: `402ef6c50970cc4b395747a1a5917156273b14107ac17597f40b077dad87bbf4`.

## Evidence

- `model-picker-native-id.png`
- `native-crash-gate.json`
- `package-native-crash-gate.json`
- `debrief-0.1.0-895-arm64-local-qa.dmg.sha256`
- `debrief-0.1.0-895-arm64-local-qa.dmg.manifest.json`
