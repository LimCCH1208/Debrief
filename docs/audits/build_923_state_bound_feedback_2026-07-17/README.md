# Build 923 state-bound feedback gate

## Scope

Build 923 tightens the gameful feedback already connected to the course-first
learning loop. A wrong or partial answer now produces a compact route pulse
instead of a wide magenta band that obscures the lesson. Lesson settlement
reveals `EVIDENCE`, `TRANSFER` or `MASTERY`, and `NEXT ROUTE` in sequence, then
exposes the explicit next-quest action.

The copy and sequence still come from the persisted grading, exercise,
transfer, XP, and next-lesson state. This round does not introduce teachers,
new pages, or decorative idle animation.

## Evidence

- `01-repair-route.png`: compact repair feedback in the lesson context.
- `02-settlement-sequence.gif`: one-shot settlement sequence.
- `03-settlement-final.png`: final evidence-backed receipt.
- `04-settlement-narrow.png`: narrow-window receipt without clipping.
- `05-repair-before-after.png`: same-size comparison against Build 919.
- `06-real-mac-build-923.jpeg`: installed `/Applications/debrief.app` after
  verifying bundle Build 923.
- `package-manifest.json`, `idle-power.json`, and `native-crash-gate.json`:
  package and runtime gates.

## Verification

- `PYTHONPATH=. QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`: 702 passed.
- Focused overlay and gameful-learning tests: passed.
- Mounted DMG exercise sandbox, quest flow, product flow, live model flow,
  injected `503` recovery, and separate-process resume: passed.
- Foreground-motion idle gate: 4.566% of one CPU core, 267.547 MB peak RSS,
  0 MB growth, and three event-bound visual timers.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed bundle: `0.1.0 (923)`, ad-hoc signed and verified.
- DMG: `dist/qa/debrief-0.1.0-923-arm64-local-qa.dmg`.
- SHA-256: `15feef1920aa48a8955bd216f0d59cd5bb68b1f01dc68b50a68df7813eee2efd`.

## macOS consent boundary

The installed app launched normally. Opening a project under the user's
`Documents` folder reached the macOS Files and Folders consent dialog. The
dialog, rather than a crash or busy loop, blocked the automated click-through.
No permission choice was made automatically. The temporary ungraded answer
created before the dialog was identified was removed from both the curriculum
cache and `learning_quest_run`, leaving the user's course progress clean.

## External release boundary

This remains a local arm64 QA build with an ad-hoc signature. A stable
Developer ID signature and Apple notarization are still required for a normal
distribution identity and durable macOS privacy consent across releases.
