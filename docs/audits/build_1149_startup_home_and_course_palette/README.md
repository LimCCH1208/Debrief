# Build 1149 startup home and course palette audit

- Git commit: `928d36b`
- Installed bundle: `/Applications/debrief.app`
- Bundle build: `1149`
- QA DMG: `dist/qa/debrief-0.1.0-1149-arm64-local-qa.dmg`
- Full tests: `926 passed`
- Focused shell, curriculum, product-flow, and knowledge tests: `104 passed`
- Installed product-flow smoke: passed
- Installed live-model flow: passed, including generated course, recovery,
  repair, settlement, restart, code replay, and separate-process resume
- Native crash gate: passed

## Acceptance result

The application now treats Agent project memory as the startup home even when
the previous configuration recorded another project route. Project-dependent
navigation stays disabled until the learner selects a project again. Persisted
course, XP, mastery, and review state remain in the database and are restored
when that indexed project is selected.

The current course surface uses the restrained graphite layout in the attached
screenshots. Large saturated blue fields from the earlier quest experiment are
not present; color is limited to small state signals and completion feedback.

`screenshots/01-course-map.png` is the initial installed course route.
`screenshots/05-restarted-course-map.png` shows the next route after completion
and restart. `screenshots/10-process-restarted-next-lesson.png` shows the
separate-process lesson recovery state.

The real-user-state compatibility audit could not be repeated in this round
because an older installed debrief process remained open while macOS was
locked. Build 1146 previously passed the same isolated-data audit; Build 1149
also passed the packaged product, crash, and separate-process recovery gates.
