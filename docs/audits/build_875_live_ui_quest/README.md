# Build 875 frozen live-model UI quest gate

## Scope

This round closes the largest remaining gap in the packaged course acceptance:
the real provider-neutral model pipeline and the production Qt course UI now
complete one quest in the same frozen-App process.

The release-blocking live-model gate now performs this observable path:

1. discover `debrief-qa-learning` from a loopback OpenAI-compatible relay;
2. generate and render a five-node course map through SSE workers;
3. finish the three-step first-run guide through its visible action;
4. open the only available quest and confirm its mission beat;
5. answer the first checkpoint correctly through the exercise widget;
6. deliberately answer the second checkpoint incorrectly;
7. generate and render a distinct same-type repair checkpoint;
8. answer the repair correctly and enable the real settlement action;
9. archive the lesson, show the blocking settlement beat, and unlock only the
   next quest; and
10. return to the map, close every worker, reopen the database and curriculum
    cache, and verify that archive and unlock state survived.

The older `debrief-qa-teacher` internal identifier was retired. The QA model is
now `debrief-qa-learning`, matching the shipped teacherless product contract.
No virtual character, portrait, or teacher dialogue was added.

## Why this gate matters

Build 874 separately proved the engine-level model loop and Qt navigation. That
could not prove that a learner-visible wrong answer actually reached the grade
worker, produced a repair widget, enabled settlement, and persisted the same
state shown on screen. Build 875 drives those production widgets and controller
signals directly.

Visual inspection of the first source run also found that onboarding remained
over the course while programmatic clicks continued underneath it. The gate was
rejected and corrected: it now completes onboarding through all three visible
steps and refuses to start the quest while any onboarding overlay remains.

## Installed visual evidence

These images were captured by `/Applications/debrief.app` Build 875 during its
installed live-model gate with isolated data and reduced motion:

- [Generated course map after onboarding](01-course-map.png), starting at
  `TODAY 0/1` and `0 XP`;
- [Wrong-answer repair route](02-repair-route.png)
- [Visible settlement and next-quest unlock](03-settlement.png), with the daily
  goal advanced and XP awarded.

## Verification

- Focused model, relay, release, quest, and controller tests: 69 passed.
- Full suite: 616 passed.
- Frozen-App live-model gate: passed with at least 12 streamed model calls.
- Mounted-DMG exercise, quest, product-flow, and unified live-model gates:
  passed.
- Isolated install and reinstall data-preservation gates: passed.
- Installed `/Applications/debrief.app` Build 875 quest, product-flow, unified
  live-model UI quest, worker shutdown, and restart-recovery gates: passed.
- QA DMG: `dist/qa/debrief-0.1.0-875-arm64-local-qa.dmg`.
- SHA-256: `ee9fbc0c733a82efe7cb371d3ea5728de0ff9e7eed5243a3e9b19f71343cb635`.

The relay is loopback-only, deterministic, records no prompt content, and does
not spend a user API key. This remains an ad-hoc local QA build; Developer ID
signing and Apple notarization still require the external release credentials.
