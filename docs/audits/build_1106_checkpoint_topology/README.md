# Build 1106 Checkpoint Topology Audit

## Problem

Runtime repair and delayed-review exercises are appended after the authored lesson checkpoints. The cache quality gate treated the physical last row as the lesson's transfer endpoint, so a valid repaired lesson emitted a stale-course warning after restart even though settlement still used the correct root checkpoints.

## Result

- Authored `understanding`, `practice`, and `transfer` checkpoints now define lesson quality.
- Runtime repair and delayed-review rows remain persisted but no longer alter the authored lesson topology.
- Newly appended rows are explicitly stored as `repair` or `review`.
- Legacy rows with mismatched runtime roles are normalized without changing answers, grades, or runtime receipts.
- A repeated untouched transfer can still be repaired even when runtime rows follow it.
- Installed Build 1106 resumed the real first lesson with the saved answer and project-grounded `main.py:14` transfer checkpoint unchanged.
- The new installed-app log contains no stale-lesson or missing-transfer warning.

The pre-install course file is preserved at `/private/tmp/curriculum_9-before-build1106.json`.

## Verification

- Targeted curriculum, gamification, and live-model recovery tests: 87 passed.
- Full suite: 893 passed.
- Frozen live-model flow passed injected 503 recovery, repair generation, settlement, same-process restart, and separate-process restart.
- Product flow, quest flow, exercise sandbox, DMG verification, and native crash gates passed.
- Foreground motion idle power: 3.0% of one CPU core; RSS peak 282.359 MB; growth 0.031 MB.
- DMG: `dist/qa/debrief-0.1.0-1106-arm64-local-qa.dmg`
- SHA-256: `36d4c96bcbb631367d97bca52c4c55adab295060e434dc9aebbe3b5e51ca6912`

## Evidence

- `installed-course-recovery.jpeg`: installed Build 1106 resumed the real course without resetting the learner's route or answer.
