# Build 874 runtime contract

## Scope

This round freezes the current teacherless, course-first product contract as a
repeatable macOS runtime baseline. No product UI or course behavior changed.
The soak drives the production Qt views and workers with isolated fixture data
and a deterministic local model, so it does not read or spend a user API key.

The executable contract covers:

1. all five primary routes;
2. wrong and correct lesson feedback;
3. provider-neutral learning signals;
4. settings and model-selection dialogs;
5. curriculum generation workers; and
6. code-panel chat and sandbox tasks.

Older July 13 audit records called the learning-signal cycle a "teacher event."
That is historical terminology only. The current executable and report use
`learning_signal_cycles`; virtual teachers remain removed.

## Runtime result

The current source completed a 90.115-second full-workflow sample:

- 381 primary-route transitions;
- 2 lesson-feedback and 2 learning-signal cycles;
- 1 settings and 1 model-picker cycle;
- 1 worker roundtrip across 4 worker threads and 4 model calls;
- 1 panel roundtrip across chat and sandbox tasks;
- 0 retained dialogs and 0 runtime errors;
- 2.766 MB RSS growth after warmup, below the 96 MB gate; and
- 0 live-widget growth after warmup, below the 96-widget gate.

The machine-readable evidence is in
[`runtime-soak-90s.json`](runtime-soak-90s.json). This current sample does not
replace the older four-hour soak; it proves that the latest course-first build
still conforms to the same stability harness after the teacher system was
removed.

## Visual evidence

No styling changed in this round. macOS remained locked during final Computer
Use acceptance, so these are deterministic offscreen renders from the Build 874
production widgets, not a claimed live GUI walkthrough:

- [Agent project-memory entry](00-agent-entry.png)
- [Course map with one active route](01-curriculum-segments.png)
- [Project-derived lesson](02-lesson-segments.png)

## Verification

- Focused runtime and product-flow tests: 6 passed.
- Full suite: 616 passed.
- Frozen-App product-flow and live-model gates: passed.
- Mounted-DMG exercise, quest, product-flow, and live-model gates: passed.
- Isolated install and reinstall data-preservation gates: passed.
- Installed `/Applications/debrief.app` Build 874 quest, product-flow, and
  live-model gates: passed.
- QA DMG: `dist/qa/debrief-0.1.0-874-arm64-local-qa.dmg`.
- SHA-256: `1312535aab11af71918a20f8a8f6abee51c1859c16d1615ae2581d14b989272d`.

This is an ad-hoc-signed local QA build. A notarized public release remains
blocked by the unavailable Developer ID Application identity and notary
keychain profile; the release script fails at that credential boundary instead
of producing a falsely labeled public artifact.
