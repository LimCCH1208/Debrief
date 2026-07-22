# Build 1163 concept-bound exercise audit

## Result

- Installed app: `/Applications/debrief.app`, Build 1163.
- Source commit: `40fdd45` (`Bind exercises to lesson concepts`).
- Every generated core exercise now carries non-empty `concept_refs` drawn only
  from the current lesson's `LessonSpec.concept_refs`.
- Missing or cross-lesson bindings fail the teaching quality gate and trigger
  one provider-neutral regeneration attempt.
- Existing learner activity remains preserved during cache migration; unstarted
  stale lesson detail is regenerated on demand.

## Verification

- Focused lesson, prompt, cache, and live-flow tests: 53 passed.
- Curriculum failure, progression, product-flow, and view tests: 107 passed.
- macOS soak tests: 5 passed. Full mode now covers two lightweight feedback
  cycles before starting the heavier worker roundtrip.
- Full suite: 939 passed.
- Packaging gates passed: source identity, product flow, live SSE model flow,
  model interruption recovery, separate-process resume, Keychain cross-build,
  exercise sandbox, curriculum cache recovery, idle power, and native crash.
- Installed Build 1163 product-flow smoke passed.
- Installed Build 1163 OpenAI-compatible local QA relay journey passed. The
  relay returns concept-bound exercises; production quality validation must
  accept them before the journey can enter, complete, persist, restart, and
  open the next quest.

## Journey evidence

`journey.json` records a completed transfer checkpoint, 55 XP, one archived
lesson, the second lesson in progress, replay-trail persistence, same-process
and separate-process restart recovery, and the next quest's understanding then
transfer checkpoint order.

Key screenshots:

- `screenshots/01-course-map.png`: generated course map.
- `screenshots/01b-lesson-generation-recovery.png`: recoverable generation
  interruption.
- `screenshots/03-repair-route.png`: adaptive repair after a wrong answer.
- `screenshots/04-settlement.png`: transfer-aware completion receipt.
- `screenshots/08-process-restarted-course-map.png`: persisted route after a
  separate process restart.
- `screenshots/09-process-restarted-next-quest.png`: next-quest entry.
- `screenshots/10-process-restarted-next-lesson.png`: restored next lesson.

The screenshots also confirm that the accepted graphite and warm-white visual
baseline remains intact; this round did not reintroduce the retired saturated
blue course treatment.
