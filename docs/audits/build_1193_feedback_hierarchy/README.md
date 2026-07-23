# Build 1193 - Neutral feedback hierarchy acceptance

Date: 2026-07-23
Commit: `b50e16ef4239b27c13bb64326613f066467755a4`
Installed app: `/Applications/debrief.app`

## Scope

- Keep the accepted neutral graphite visual baseline; no broad blue treatment.
- Render repair feedback as one opaque, near-full-width status band.
- Restore real course progress after model recovery instead of leaving the UI in
  the stale "waiting for model" state.
- Make the native motion budget sample robust to a timer pausing at one sample
  boundary without weakening CPU or memory limits.

## Acceptance

- Full test suite: `962 passed`.
- Real repository flow: passed with 520 files, 1848 concepts, and 5 lessons.
- Model picker, model-key recovery, retry recovery, project switching, progress
  restoration, code replay, replay trail, settlement, and process restart:
  passed.
- Database integrity: `ok`; source fingerprint unchanged after the journey.
- Native crash gate: passed for `debrief` and `debrief-exercise-worker`.
- Native foreground motion budget: passed at 0.077% of one CPU core, 284.734 MB
  peak RSS, and 0 MB RSS growth.
- Bundle code signature: valid local ad-hoc signature. This is a local QA build,
  not a notarized public release.

## Visual evidence

Primary acceptance frame:

- `screenshots/03-repair-route.png`

The top course status shows `0/5`, and the repair message is isolated from the
course content behind it.
