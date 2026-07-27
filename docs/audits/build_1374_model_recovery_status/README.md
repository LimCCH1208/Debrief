# Build 1374 Model Recovery Status

## Scope

This audit verifies the installed application's recovery path when a saved
DeepSeek route remains valid but macOS Keychain refuses the legacy credential
to the current application identity (`-25293`).

## Product Result

- Installed app: `/Applications/debrief.app`
- Build: `1374`
- Git commit: `acdcd36eff42c5a62e1b6576412f75b58b8f55cd`
- The shell now names the actual blocker as `验证 API Key`.
- The shell states that the model route, data consent, and course progress are
  preserved.
- Opening recovery retains DeepSeek, the official API Base, the saved model ID,
  and the current data-sharing consent.
- Focus moves directly to the secure API Key field.
- Cancelling returns to project memory without changing the saved route or
  course state.

No real credential was displayed, copied, or written during this audit. The
legacy DeepSeek credential still requires one user re-entry because macOS
Keychain denies the old item to the current signed application identity.

## Evidence

- `01-installed-agent-home.png`: installed Build 1374 with the corrected shell
  recovery state and preserved project/course entry.
- `02-key-recovery-route.png`: installed recovery dialog with the saved route,
  consent, and course continuation context.

## Gates

- Unit and integration suite: `1187 passed`
- Package source bound to Git HEAD: passed
- Live-model course and recovery smoke: passed
- Separate-process course resume: passed
- Keychain round trip and cross-build identity: passed
- Quest motion and exercise sandbox: passed
- DMG checksum and mounted-app validation: passed
- Native crash gate: passed
- Idle power gate: passed
  - CPU: `4.071%` of one core
  - RSS growth: `0.031 MB`

Artifact:
`dist/qa/debrief-0.1.0-1374-arm64-local-qa.dmg`
