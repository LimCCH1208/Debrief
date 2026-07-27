# Build 1395 Course-first Concept Ledger

## Result

- Installed app: `/Applications/debrief.app`
- Build: `1395`
- Source commit: `7a2980618bc1f14324a8bb78457851baf2edd23b`
- Real project: `/Users/a1-6/Documents/debrief`
- The concept ledger now distinguishes `36` current-course concepts from `800`
  project index entries.
- Existing indexed concepts are grouped back into the current course in the view.
- Course concepts use the course-bound code evidence when opened.
- Existing project index data and learner progress remain unchanged.

## Verification

- Focused UI and controller tests: `148 passed`
- Full test suite: `1199 passed`
- Packaged full test suite: `1199 passed`
- Product flow smoke: passed
- Live model course journey and recovery gates: passed
- Quest motion gate: passed
- Keychain round-trip and cross-build gates: passed
- Exercise sandbox gate: passed
- Native crash gate: passed
- Foreground motion idle CPU: `2.239%` of one core
- Foreground motion RSS growth: `0.0 MB`

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1395-arm64-local-qa.dmg`
- SHA-256: `64b02984ec987be5d9610f0e44650480eaffaef6e07837be8974efa5ac1526c1`

## Screenshot

- `01-course-first-concept-ledger.jpeg`
