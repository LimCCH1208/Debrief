# Build 1130 curriculum recovery audit

## Scope

- Replace direct curriculum JSON overwrites with same-directory temporary files, `fsync`, and atomic replacement.
- Maintain a complete backup copy for every save.
- Select the newest parseable primary or backup copy on startup and repair the primary after recovery.
- Preserve completed lessons, user answers, grades, runtime receipts, and project-list progress when the primary cache is truncated.
- Seed a backup automatically when an older installation opens a valid primary-only cache.

## Evidence

- Persistence implementation commit: `74f7d0a`
- Frozen-app gate commit: `b236537`
- Focused cache, course, discovery, and shell tests: `135 passed`
- Full suite: `911 passed`
- Mounted DMG `--curriculum-cache-smoke`: passed
- Installed `/Applications/debrief.app --curriculum-cache-smoke`: passed
- Cross-platform bundle smoke: passed, Build `1130`, source `b2365376365995565eefa195fecb264b7c45838b`
- Product flow, live-model recovery/resume, sandbox, Keychain, DMG, and native crash gates: passed
- Foreground motion idle gate: `2.47%` of one core, `0.0 MB` RSS growth

The frozen smoke saves a completed lesson with an answer, grade, and runtime receipt, deliberately truncates the primary JSON, then verifies both route preview and full curriculum recovery before confirming that the primary file was repaired.

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1130-arm64-local-qa.dmg`
- SHA-256: `8929e6ffcc0e4e6b3ad8611f992fe89a3ae8ab0974dae1d83cada3f915844f4b`
- Installed app: `/Applications/debrief.app`, bundle build `1130`

## Visual checkpoint

`lesson-review-checkpoint.png` records the current lesson checkpoint whose answer and runtime evidence are now protected by the recovery path. This round intentionally changes persistence behavior rather than visual styling.
