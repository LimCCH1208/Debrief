# Build 924 privacy release gate

Date: 2026-07-19
Source commit: `a8c9bd1`

## Purpose

Promote the remote-model privacy fix from source-test evidence to the current
macOS frozen product. The build contains the fail-closed endpoint consent gate
used by course generation, grading, repair exercises, project naming,
knowledge-debt summaries, and code replay.

## Build evidence

- Full source suite: `761 passed`.
- PyInstaller application and independent exercise worker: arm64.
- Product-flow smoke: passed.
- Deterministic live-model flow, injected `503` recovery, and separate-process
  course resume: passed.
- Native crash gate for `debrief` and `debrief-exercise-worker`: no new reports.

## QA DMG evidence

- Artifact: `dist/qa/debrief-0.1.0-924-arm64-local-qa.dmg`.
- Bundle ID: `ai.debrief.app`.
- Version/build: `0.1.0` / `924`.
- Signature: ad-hoc; notarized: false.
- DMG CRC and read-only mount: passed.
- Seatbelt exercise contract: safe code returned `12`; outside-file and local
  network access were denied.
- Quest flow, five-route product flow, live-model flow, and separate-process
  recovery: passed from the mounted image.
- Three isolated installed launches completed; reinstall preserved both the
  database hash and user-data marker.
- Native foreground-motion idle gate: `4.381%` of one core, `284.578 MB` peak
  RSS, `0.0 MB` growth, three active visual timers; all within release limits.
- No new macOS crash reports for either release process.

SHA-256:

```text
c1ddfc926e3f62df6e7a8e2fca7a7ae13b737acb0b20b26423ad3118178ea624
```

## Remaining external gates

- This is a local QA build, not a public distribution artifact.
- Developer ID signing and Apple notarization still require owner credentials.
- Windows and Linux frozen sandbox evidence still requires the first hosted
  GitHub Actions run.
- Public source publication still requires an owner-selected SPDX license and a
  GitHub remote.
