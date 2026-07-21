# Build 1125 credential recovery audit

## Scope

Build 1125 makes the one-time macOS Keychain upgrade state visible in the
model-selection workflow. The saved provider, API Base, model ID, current
lesson, and pending answer remain in place while the learner re-enters only the
API Key.

Source commit: `a5e2d7d` (`Clarify model credential recovery`).

## Product behavior

- A full-width recovery band explains why the old secure slot cannot be read.
- The recovery copy uses 13 px body text instead of the former 11 px status
  line.
- The model picker opens with keyboard focus on the API Key field.
- The ordinary first-time model setup flow remains unchanged.
- No macOS permission dialog is triggered and no insecure fallback attempts to
  extract the inaccessible legacy credential.
- Saving once writes the key to the upgrade-safe v3 slot used by later builds.

## Verification

- Focused model-picker, settings, and shell tests: 76 passed.
- Full source and clean package suites: 906 passed.
- Model recovery, grading, repair, settlement, replay, and separate-process
  course resume passed against the frozen app and deterministic model relay.
- Keychain cross-build, exercise sandbox, product flow, idle power, and native
  crash gates passed.
- Installed Build 1125 recognized the real legacy Keychain state without a
  permission prompt. The real database SHA-256 remained
  `c5e534193c58fdd901ad6aa481005fb779096c13d2e47884d3b9ccd88187232d`.
- The locked desktop prevented an installed-window screenshot; the committed
  image is the same Build 1125 widget rendered offscreen from the frozen source
  state, with no mock styling.

## Evidence

- `model-picker-credential-recovery.png`
- DMG: `dist/qa/debrief-0.1.0-1125-arm64-local-qa.dmg`
- SHA-256: `3aa02133ecd6eebf83670c5316881123b8624383fcce7d60303ec7e31b28add0`
