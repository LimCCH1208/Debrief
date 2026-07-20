# Build 1032 empty Git project filter

## Problem

The installed Agent project list treated a directory containing only `.git`
metadata as a replayable project. On this Mac, `/Users/a1-6/Documents/学习`
therefore appeared under Codex even though it had no supported source or
documentation files.

## Fix

- Removed `.git` itself from the shallow project markers.
- Added a bounded Git evidence probe that accepts a Git project only when
  `git ls-files` exposes at least one safe, supported replayable file.
- Kept the discovery path non-recursive so large and unavailable repositories
  do not block application startup.

## Verification

- Commit under test: `99c11a445f00d9445432fc0143e2adc163a90f35`
- Clean build: `debrief-0.1.0-1032-arm64-local-qa.dmg`
- SHA-256: `e17e0914e95ab7578407bb2c1e364984a06badfc73baa1b9120583120d3d9cde`
- Automated tests: 832 passed.
- Targeted discovery/scanner tests: 72 passed.
- Broader discovery, import, privacy and cross-platform suite: 105 passed.
- Real source discovery: 9 providers / 10 projects in 0.234 seconds.
- Before/after comparison: only the empty `/Users/a1-6/Documents/学习`
  entry disappeared; the four real Codex projects remained.
- Real-state compatibility audit: passed; source and copied databases remained
  byte-for-byte unchanged; no residual process and no new native crash report.
- Foreground motion idle gate: 2.141% of one CPU core, 0 MB RSS growth.
- The full packaged product, model recovery and failure-retry flow passed.

The installed app is now Build 1032. Build 1030 remains available at
`/Applications/debrief.app.build1030-backup-20260720-143020`.

## Visual evidence

`agent-entry.png` is the deterministic current Agent entry surface rendered
from the same Build 1032 source. The real installed Codex project-list capture
is intentionally not claimed here because macOS was locked during the final
desktop pass; the installed binary and real data path were still exercised by
the isolated compatibility audit above.
