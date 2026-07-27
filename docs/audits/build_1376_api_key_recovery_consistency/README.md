# Build 1376 API Key recovery consistency

Date: 2026-07-27

## Scope

Verify the installed application when the saved model route, consent, and course
progress are still present but the old macOS Keychain item must be entered once
again.

## Installed-app journey

1. Open `/Applications/debrief.app` Build 1376.
2. Open Codex and resume the `debrief` project.
3. Confirm the 14-lesson course route is preserved.
4. Confirm the shell command, route handoff, and current-quest command all
   identify `API Key` verification instead of asking the user to select a model
   again.
5. Open the recovery command and confirm the existing DeepSeek endpoint and
   model ID remain populated.
6. Cancel recovery and confirm the current course map remains visible.

## Evidence

- `01-course-map-api-key-recovery.jpeg`
  - Shell command: `验证 API Key`
  - Route next step: `验证 API Key`
  - Current quest command: `验证 API Key`
  - Existing 14-lesson route remains visible.
- `02-model-picker-recovery.jpeg`
  - DeepSeek official endpoint remains selected.
  - Existing model ID `deepseek-v4-pro` remains populated.
  - The dialog asks only for API Key re-entry and explains that the route is
    preserved.

## Automated gates

- Test suite: 1188 passed.
- Real-project model flow: passed.
- Separate-process resume: passed.
- Course refresh and spaced-review persistence: passed.
- macOS Keychain roundtrip and cross-build identity: passed.
- Exercise sandbox and quest-motion smoke: passed.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Idle foreground motion: 3.647% of one core, 281.859 MB peak RSS, 0 MB growth.

## Package

- Build: 1376
- Git commit: `88196098f87129945bedb1d538442ee8e9b33f3b`
- DMG: `dist/qa/debrief-0.1.0-1376-arm64-local-qa.dmg`
- SHA-256:
  `3f38d2dd60df52d161080cd032ab5d6a66efafe051b60014e2843ac0448c38d3`

The user's real DeepSeek API Key was not entered or fabricated during this
audit. That remains the only external credential boundary.
