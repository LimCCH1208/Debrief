# Build 919 frozen quest restart gate

## Scope

Build 919 turns the course-first learning loop into a two-process release gate.
The first frozen App process generates a five-quest course, opens the first
mission, recovers from an injected model outage, clears the understanding
checkpoint, fails the transfer checkpoint, completes a targeted repair, and
shows a verified `EVIDENCE / TRANSFER / NEXT ROUTE` receipt. The second frozen
App process reopens the same database, restores the archived first quest and
the actionable second quest, then enters that next lesson with its
`understanding / transfer` checkpoint contract intact.

The settlement layout also reserves enough height for a four-line transfer
scenario, so the verified evidence is no longer clipped. No new page or visual
language was introduced.

## Evidence

- `frozen-journey/journey.json`: machine-readable quest state and transfer proof.
- `frozen-journey/screenshots/04-settlement.png`: complete transfer receipt.
- `frozen-journey/screenshots/08-process-restarted-course-map.png`: course map
  restored in the second frozen process.
- `frozen-journey/screenshots/09-process-restarted-next-quest.png`: next mission
  opened after restart.
- `frozen-journey/screenshots/10-process-restarted-next-lesson.png`: second
  lesson entered with both required checkpoints.
- `11-real-mac-build-919.jpeg`, `12-real-mac-course-map.jpeg`, and
  `13-real-mac-mission-intro.jpeg`: installed `/Applications/debrief.app` on
  the real Agent chooser, course map, and blocking mission intro.

## Verification

- `PYTHONPATH=src .venv/bin/python -m pytest -q`: 696 passed.
- Frozen local relay: model discovery, SSE generation, six injected `503`
  responses, preserved answer, adaptive repair with sandbox evidence, transfer
  receipt, same-process window recovery, and separate-process recovery passed.
- Mounted DMG: exercise sandbox, quest flow, product flow, and two-process live
  model flow passed.
- Overwrite install preserved the isolated user database and marker.
- Foreground-motion idle gate: 0.182% of one CPU core, 270.094 MB peak RSS,
  0 MB growth, and one active visual timer.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed bundle: `0.1.0 (919)`.
- DMG: `dist/qa/debrief-0.1.0-919-arm64-local-qa.dmg`.
- SHA-256: `e21138cec11171ba0206bf4302117625a6ca3f9ae118f137c0b02ecdbcf9fb4d`.

## External release boundary

This remains a local arm64 QA build with an ad-hoc signature. Developer ID,
Apple notarization, a hosted `macos-15` run, and a paid-provider request still
require external credentials or infrastructure and are not claimed complete.
