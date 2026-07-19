# Build 987 Current QA Delivery

Build 987 packages commit `35be3fd` after enabling SQLite project foreign-key
enforcement. It replaces the locally installed Build 978 without changing the
user data directory.

## Artifact

- App version: `0.1.0 (987)`
- Architecture: native `arm64`
- Bundle identifier: `ai.debrief.app`
- Signature: ad-hoc local QA only
- DMG: `dist/qa/debrief-0.1.0-987-arm64-local-qa.dmg`
- SHA-256: `0d6effccadfc1c80431a92fe5ef93861f65e9be8340d15674dabb176ed8a21c4`
- Installed app: `/Applications/debrief.app`, `CFBundleVersion=987`

## Package Gate

- Frozen dependency install and source suite: `801 passed`.
- Native arm64 main executable and exercise worker verified.
- Mounted read-only DMG passed exercise-sandbox, quest-flow, product-flow, and
  deterministic live-model relay smokes.
- Three isolated installed launches preserved the database across reinstall.
- Foreground-motion idle CPU: `1.819%` of one core.
- RSS: `289.25 MB` peak, `0 MB` growth.
- No new native crash report for `debrief` or `debrief-exercise-worker`.

## Data Integrity

- The newly installed App created an isolated database with
  `integrity_check=ok` and zero foreign-key violations.
- The existing macOS user database remained `integrity_check=ok` with zero
  foreign-key violations.
- The previous Build 978 App bundle was moved to `/tmp` as a local rollback
  copy; user data was never moved or rewritten during installation.

## Remaining Boundary

The Mac was locked during this run, so the visible Agent selection to course
quest click-through remains pending. This artifact is not Developer ID signed
or notarized and is not a public distribution release.
