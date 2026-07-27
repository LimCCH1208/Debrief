# Build 1356 readability verification

## Scope

- Preserve the existing project-memory home and navigation structure.
- Reduce unused vertical space in Concept Replay.
- Raise secondary text readability in Concept Replay and Code Replay.
- Stabilize the full-workflow soak budget without weakening its assertions.

## Automated evidence

- Full test suite: `1177 passed in 66.56s`
- Focused UI tests: `98 passed`
- Git discovery and compatibility tests: `65 passed`
- Live-model course generation, completion, refresh, history, and restart smokes: passed
- Cross-platform live-model flow from mounted DMG: passed
- macOS Keychain cross-build identity gate: passed
- Exercise sandbox and product-flow smokes: passed
- Native crash gate: no new `debrief` or `debrief-exercise-worker` reports
- Foreground motion idle gate: `2.246%` of one core, `0.031 MB` RSS growth
- QA image: `debrief-0.1.0-1356-arm64-local-qa.dmg`

## Installed-app verification

Build 1356 was installed at `/Applications/debrief.app` over Build 1352. The
existing `debrief` project was resumed from Project Memory, then Concept Replay
and Code Replay were opened through the real bottom navigation.

- Concept Replay: compact overview, larger secondary labels, no overlap.
- Code Replay: larger file-index and viewport labels, no overlap.
- Both routes remained interactive and the application stayed running.

## Screenshots

- `01-concept-ledger.png`
- `02-code-evidence.png`
