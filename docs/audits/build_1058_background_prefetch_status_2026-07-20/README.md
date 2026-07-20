# Build 1058 background prefetch status

Build 1058 makes lesson-generation status match the work that is actually
running. Before this build, entering an already usable lesson could leave the
global status saying that node content was connecting to the model, even though
the worker was silently preparing a later lesson.

## Product behavior

- User-facing lesson generation is labelled with the current lesson title.
- Speculative generation is labelled `后台准备「关卡名」`, so it cannot be
  mistaken for a blocked current page.
- Successful prefetch settles to `后台已准备「关卡名」`.
- Failed prefetch clears the future lesson row's stale `生成中` state and
  settles to a non-blocking status.
- A later background result cannot overwrite a newer foreground model task such
  as answer grading.

## Evidence

- Source commit: `ca6d1e9`.
- Source suite: `851 passed`.
- Clean package suite: `851 passed`.
- Installed package smoke: product flow, quest flow, exercise sandbox, live
  model outage/retry, same-process restart, separate-process restart, relay
  evidence, and data-preserving reinstall all passed.
- The journey report records both
  `background_prefetch_status_scoped=true` and
  `background_prefetch_status_settled=true`.
- Idle power: `3.642%` of one core, `290.672 MB` peak RSS, `0 MB` growth.
- Native crash gate: no new reports for `debrief` or
  `debrief-exercise-worker`.
- Installed app: `/Applications/debrief.app`, build `1058`.
- Rollback app:
  `/Applications/debrief.app.build1056-pre1058-20260720-182857`.
- QA DMG: `dist/qa/debrief-0.1.0-1058-arm64-local-qa.dmg`.
- SHA-256: `7e010739aa96e8f5e160357c9b9bda87696f7e9e75e34ab038df865b63dad4a0`.

## Screenshot

- `live-model/screenshots/10-process-restarted-next-lesson.png`: the second
  lesson is usable while the bottom status explicitly identifies the later
  lesson being prepared in the background.
