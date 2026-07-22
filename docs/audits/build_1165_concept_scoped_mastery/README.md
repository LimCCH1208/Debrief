# Build 1165 concept-scoped mastery audit

Date: 2026-07-22

## Why this round existed

The course generator already binds each checkpoint to explicit lesson concepts,
but the runtime mastery ledger still advanced every concept declared by the
lesson whenever any one checkpoint passed. That made the concept ledger,
spaced-review queue, and later course decisions overstate what the learner had
actually demonstrated.

Build 1165 advances only the canonical concepts attached to the persisted
checkpoint evidence:

- a correct core checkpoint advances only its own `concept_refs`;
- a generated repair inherits the original checkpoint's concept scope;
- lesson completion advances only concepts covered by resolved core checks;
- a delayed review advances and reschedules only the reviewed concepts;
- malformed or out-of-lesson cached refs cannot promote the whole lesson;
- completely untagged legacy lessons retain the previous whole-lesson fallback.

Implementation commit: `9af6a0a Bind mastery to verified checkpoint concepts`

## Automated evidence

- Focused curriculum, repair, lesson-quality, and gameful tests: `109 passed`.
- Live-model, product-flow, cache, and soak tests: `30 passed`.
- Full repository suite before packaging: `942 passed in 25.10s`.
- The packaging pipeline repeated the full suite: `942 passed in 25.91s`.

The focused tests prove that one checkpoint cannot advance a sibling concept,
that duplicated coverage does not invent mastery for an uncovered concept,
that one delayed review leaves another due concept untouched, and that repair
questions preserve the source concept binding.

## Installed-app evidence

`/Applications/debrief.app` was replaced with Build 1165 through the safe
installer. Build 1163 was retained under `build/app-backups/`.

The installed bundle completed the cross-platform live-model flow and the
native `--product-flow-smoke` flow. The recorded journey proves:

- external OpenAI-compatible model discovery and selection;
- five-lesson course generation with background prefetch;
- visible recovery from injected lesson-generation and grading `503` failures;
- wrong-answer repair generation after sandbox evidence becomes available;
- transfer verification and first-lesson settlement;
- same-process and separate-process course recovery;
- entry into the next quest with understanding and transfer checkpoints;
- replay-trail persistence and no repeated failed prefetch.

The injected `503` responses in `requests.jsonl` are deliberate recovery
fixtures, not production failures.

## Package and runtime gates

- Local QA DMG: `debrief-0.1.0-1165-arm64-local-qa.dmg`
- DMG checksum verification: passed
- Credential-store round trip and cross-build Keychain identity: passed
- Exercise sandbox and quest-flow smoke: passed
- Corrupt curriculum cache recovery: passed
- Installed launch and data-preservation gate: passed
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`
- Foreground motion power sample: passed, `2.279%` of one CPU core and
  `0.0 MB` RSS growth during the recorded sample

## Visual acceptance

This round does not redesign the UI. Screenshots retain the approved graphite,
warm-white, muted green, and restrained warm repair accents. No large saturated
blue field was reintroduced.

Primary screenshots:

- `screenshots/01-course-map.png`
- `screenshots/03-repair-route.png`
- `screenshots/04-settlement.png`
- `screenshots/09-process-restarted-next-quest.png`
- `screenshots/10-process-restarted-next-lesson.png`
