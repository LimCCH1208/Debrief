# Build 869 model resume and import publication audit

## User-facing problem

The course map could already remain visible without a configured model, but
three resume paths still exposed stale UI after model setup:

- an unopened quest could keep showing the old model-required panel while its
  detail worker had already started;
- a saved answer could resume grading without first restoring its exercise;
- a pending repair question could resume generation without first restoring
  the lesson surface.

The package gate also exposed a separate import-thread race. The UI could
receive `finished_ok` immediately before Qt emitted the native thread's
`finished` signal, so an import was observable as complete while the controller
still retained the active worker.

## Result

- The selected quest is preserved while the unified model picker is open.
- Accepting a model immediately replaces the stale recovery panel with the
  current quest generation queue.
- Saved answers and pending repair questions restore their cached lesson before
  grading or repair generation resumes.
- Import results are staged until Qt confirms the worker has stopped. Only then
  does debrief clear worker references, publish the completed project, and start
  the queued project.
- The frozen-App product-flow smoke now verifies the complete no-model route:
  local course map -> first quest -> model picker -> exact quest resume.

## Visual evidence

- [First quest waiting for a model](01-first-quest-model-required.png)
- [The same quest resuming after model setup](02-first-quest-resuming.png)
- [Installed Build 869 first-quest recovery](03-installed-first-quest-model-required.png)
- [Installed Build 869 model picker](04-installed-model-picker.png)

The first two images use the production `CurriculumView`, the installed user's
real debrief project index, and its generated 14-quest local route. The last two
are direct Computer Use captures from `/Applications/debrief.app` Build 869.

## Verification

- Focused model, curriculum, shell, package, and product-flow tests: 99 passed.
- Focused import/model/product state-machine tests after the race fix: 39 passed.
- Real QThread queued-switch regression: 40 consecutive runs passed, covering
  960 project imports without a retained active worker.
- Full suite after the fix: 613 passed.
- Mounted-DMG exercise sandbox, course quest, and enhanced product-flow smokes:
  passed.
- Installed app: `/Applications/debrief.app`, Build 869; strict code-signature
  verification passed and its executable byte-matches `dist/debrief.app`.
- Installed app launched with the real user database, discovered 9 agent sources
  and 8 projects, exited normally, and produced no new crash report.
- Real installed-window acceptance passed Codex -> debrief -> 14-quest course
  map -> first quest -> unified model picker. Cancelling the picker returned to
  the same pending quest without dropping the course map.
- QA DMG: `dist/qa/debrief-0.1.0-869-arm64-local-qa.dmg`.
- SHA-256: `30be7563db85cd273e4d4c5a33be789f4ceb3f2d0fb292348b22b8fd315163e4`.
