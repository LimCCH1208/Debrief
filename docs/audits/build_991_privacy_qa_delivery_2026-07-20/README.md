# Build 991 Privacy QA Delivery

Build 991 packages source commit
`23b514fcefd06d0fae871699648156f87fede969`. It carries the structured
outbound-redaction fix into the locally installed macOS application.

## Artifact

- App version: `0.1.0 (991)`
- Architecture: native `arm64`
- Bundle identifier: `ai.debrief.app`
- Signature: ad-hoc local QA only
- DMG: `dist/qa/debrief-0.1.0-991-arm64-local-qa.dmg`
- DMG size: `84,287,488` bytes
- SHA-256: `a0de81279fa7d965c06a74e6d7e61f0dd2d2c178a06f15f3ebe980c268d65c15`
- Installed app: `/Applications/debrief.app`, `CFBundleVersion=991`
- Rollback app: `/tmp/debrief.app.build-987-backup.41463.app`

## Package Gate

- The package was built from a detached clean worktree with an independent
  virtual environment; it did not reuse the main repository `.venv`.
- Frozen dependency install and source suite: `802 passed`.
- Native arm64 main executable and exercise worker verified.
- Mounted read-only DMG passed the exercise-sandbox, quest-flow, product-flow,
  deterministic live-model relay, injected `503` recovery, and separate-process
  course-resume smokes.
- Three isolated installed launches preserved application data and the
  database across reinstall.
- Foreground-motion idle CPU: `1.884%` of one core.
- RSS: `293.844 MB` peak, `0 MB` growth.
- No new native crash report for `debrief` or `debrief-exercise-worker`.

## Installed-App Verification

The application was atomically installed over Build 987 and then launched for
eight seconds with an isolated data directory and Keychain access disabled.
Agent discovery completed, the process accepted a normal termination, and no
process remained afterward.

- SQLite `integrity_check=ok`
- Foreign-key violations: `0`
- New native crash reports: `0`
- Residual application processes: `0`

## Privacy Boundary

Build 991 includes recursive redaction for structured message content,
credential-bearing non-HTTP URLs, common service tokens, and JWT-shaped bearer
material. Provider-boundary tests intercept the exact message object given to
LiteLLM and confirm that the original prompt remains unchanged while secrets
are removed from the outbound copy. The package's deterministic live-model
relay also passed after freezing.

## Remaining Boundary

The Mac was locked during this run, so the visible Agent selection to course
quest click-through remains pending. This round contains no UI change and
therefore does not claim a new visual screenshot. The artifact is not
Developer ID signed or notarized and is not a public distribution release.
