# Build 1399 Exact Course Concept Evidence

## Result

- Installed app: `/Applications/debrief.app`
- Build: `1399`
- Source commit: `d7761ca040797a9fe7111f21b824fbcc052bcb10`
- Real project: `/Users/a1-6/Documents/debrief`
- Course concepts retain their exact indexed project evidence.
- Opening a concept prefers its exact occurrence inside the lesson's evidence files.
- `pathlib.Path` now opens `main.py:5 — from pathlib import Path`.
- The generic lesson reference at `main.py:14` is only a fallback when no exact
  concept occurrence exists.
- Returning from evidence restores the preserved 14-quest course map.

## Verification

- Focused concept tests: `18 passed`
- Related UI tests: `149 passed`
- Full test suite: `1200 passed`
- Packaged full test suite: `1200 passed`
- Product and live-model flow gates: passed
- Course recovery and project identity gates: passed
- Quest motion and exercise sandbox gates: passed
- Keychain round-trip and cross-build gates: passed
- Native crash gate: passed
- Foreground motion idle CPU: `1.933%` of one core
- Foreground motion RSS growth: `0.031 MB`
- Installed-app route: concept ledger -> `main.py:5` -> 14-quest course map

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1399-arm64-local-qa.dmg`
- SHA-256: `5b6c791b48f37709ed7131907a7ddfce725cfc5476341cea84f77bcb2651c795`

## Screenshot

- `01-pathlib-path-exact-evidence.jpeg`
