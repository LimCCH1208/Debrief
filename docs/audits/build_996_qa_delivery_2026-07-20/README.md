# Build 996 QA delivery

Build 996 freezes source commit `906f5704` from a detached clean worktree and
delivers the restrained course palette plus the legible course action icon in a
current native macOS QA artifact.

## Artifact

- Version: `0.1.0 (996)`
- Architecture: native `arm64`
- Bundle identifier: `ai.debrief.app`
- Signature: ad-hoc local QA only
- DMG: `dist/qa/debrief-0.1.0-996-arm64-local-qa.dmg`
- Size: `84,283,904` bytes
- SHA-256: `66fff2f8f8d3d2ae29cd5e3cf03c0917568e11b1890306d68664e43c3a87ae15`
- Installed app: `/Applications/debrief.app`, `CFBundleVersion=996`
- Rollback app: `/tmp/debrief-build991-backup.SUPiR9/debrief.app`

The 84 MB DMG remains outside Git history. This directory stores its manifest,
checksum-bound measurements, crash reports, and the current rendered course
surface.

## Clean package gate

- Detached source commit: `906f5704`
- Independent virtual environment and frozen dependency lock
- Full source suite: `802 passed`
- Native arm64 app and non-Qt exercise worker
- Read-only DMG verification
- macOS exercise sandbox denial smoke
- Quest and five-route product flow smokes
- Deterministic model relay, injected `503` recovery, and separate-process
  course resume
- Three isolated installed launches with database and marker preservation
- Foreground-motion idle CPU: `3.519%` of one core
- RSS peak: `290.672 MB`; growth: `0 MB`
- No new crash report for `debrief` or `debrief-exercise-worker`

## Installed application gate

The verified app replaced Build 991 atomically. The existing application was
moved to the rollback path before Build 996 was installed. The real user data
directory was not opened during installation or validation.

The installed app then passed an isolated launch, product-flow smoke, exercise
sandbox smoke, SQLite `integrity_check=ok`, zero foreign-key violations, clean
process exit, and a second native crash gate.

## Visual evidence

![Build 996 course route](course-route.png)

The course palette remains graphite/eucalyptus with a restrained warm chapter
accent. The primary action uses a small cool-white source glyph rather than a
platform icon that disappears against the dark button.

## Remaining release boundary

This is not a public distribution release. Developer ID signing and Apple
notarization require owner credentials. The locked Mac also prevents a new
physical pointer walkthrough, although the installed binary itself passed the
complete deterministic product flow.
