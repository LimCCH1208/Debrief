# Build 911 concept-specific code playfields

Date: 2026-07-17

## Product gap

Build 910 made a graded checkpoint spatial and animated, but every concept still
used the same route. A variable update, a conditional, a loop, and a function
call therefore felt different in the lesson copy but identical in the code world.

## Implemented behavior

- the engine parses the real exercise source before choosing a scene vocabulary
- assignments expose restrained state cells and bounded `name <- value` cues
- conditionals expose two muted candidate branches without claiming which branch ran
- loops expose a return arc without inventing an iteration count
- calls expose nested transfer frames around the actual source-line route
- non-Python source receives a bounded syntax fallback instead of Python-only claims
- the verified signal still moves through the original L1-L4 source order
- screen-reader text explicitly distinguishes static structure from runtime evidence
- reduced motion still resolves directly to the final state; no timer was added

## Verification

- full suite: `681 passed`
- focused release, packaging, scene, and lesson regression: `59 passed`
- five wide/narrow rendered states and a 13-frame loop animation inspected
- packaged quest, product, model failure/recovery, relay, sandbox, DMG mount,
  reinstall, and data-preservation gates: passed
- foreground idle power: `0.101%` of one core, `268.5 MB` peak RSS,
  `0 MB` RSS growth, one active visual timer
- native crash gate: no new reports for `debrief` or `debrief-exercise-worker`
- installed `/Applications/debrief.app`: Build `911`, arm64, ad-hoc signature verified
- rollback copy: `build/install-backups/debrief-build910-pre911-20260717-173012.app`
- local QA DMG SHA-256:
  `44c3b07cee20fb5cedfe8e375c7791ac894b9760805761cad36b71df8da8e424`

## Evidence

- `01-state-change.png`
- `02-branch-structure.png`
- `03-loop-route.gif`
- `04-loop-complete.png`
- `05-call-transfer.png`
- `06-loop-narrow.png`
- `qa-manifest.json`
- `idle-power.json`
- `native-crash-gate.json`
- `dmg.sha256`

Formal distribution remains blocked by the missing Developer ID identity, Apple
notarization profile, first GitHub-hosted arm64 run, and a paid real-provider
acceptance chain. Those external gaps are not represented as completed.
