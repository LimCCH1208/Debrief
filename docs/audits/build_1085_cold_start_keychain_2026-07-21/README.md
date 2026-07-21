# Build 1085 cold-start and Keychain audit

## Scope

This round separates a real first-run failure from a delivery-gate false negative. Fresh PyInstaller file trees can take substantially longer on their first macOS launch while the visible app and startup worker binaries are cold. The bundle verifier now allows 60 seconds, reports elapsed time, emits a readable timeout error, and uses an isolated QA credential identity instead of touching the user's production debrief Keychain slot.

The macOS Security Framework bridge now binds searches to the default login Keychain with `kSecMatchSearchList`; additions still target the default Keychain with `kSecUseKeychain`. Before this change an isolated read returned `errSecParam (-50)`. The same read now returns the correct missing-item result `errSecItemNotFound (-25300)`.

## Source and package

- Source commit: `3f9c87e93fb0e95680fbedff15dadc95c4325196`
- Installed build: `1085`
- QA DMG SHA-256: `ca66cab42d26327a98c51a1ba7c8495a33647c8bfbc10137b4509a53606cd5d6`
- Full package suite: `878 passed`
- Focused startup, credential, and delivery suite: `60 passed`

## Acceptance evidence

- Fresh frozen-bundle startup: `16.392s`, passed on the first run under the new 60-second gate.
- `01-installed-model-keychain-recovery.jpeg`: installed Build 1085 opened the model picker without an operating-system permission dialog.
- The installed ad-hoc build correctly reported that macOS denied the changed app identity access to the previous API Key, while preserving provider, endpoint, consent, and model ID.
- `real-state/report.json`: 9 providers and 15 projects discovered; source and copied databases unchanged; no crash or residual process.
- Native crash gate: passed for `debrief` and `debrief-exercise-worker`.
- Foreground-motion idle gate: 0.041% of one CPU core, 279.656 MB peak RSS, 0 MB RSS growth.

## Remaining product gate

The QA manifest still reports `keychain_identity_stable: false` because Build 1085 is ad-hoc signed. The recovery path is now accurate and nonblocking, but seamless API Key reuse across rebuilt app identities requires a stable signing identity. This remains explicit future product work and is not treated as completed by this audit.

