# Build 1037 project task isolation QA

Build 1037 closes a cross-project state isolation defect. Model work started
for project A can no longer publish debt summaries, curriculum results, lesson
content, grading results, repair progress, or concept mastery into project B
after the learner switches projects.

## Product changes

- Every project-bound worker is stamped with the active project id, root, and
  project epoch. Late callbacks are discarded when that ownership no longer
  matches the visible project.
- Project switches retire running debt, curriculum, lesson, grading, retry,
  prefetch, and chat tasks before the new project context is published.
- The old project's debt summary, curriculum, selected lesson, chat session,
  code context, and transient banner state are cleared together.
- The frozen product-flow smoke now creates two indexed projects, delays a debt
  result from project A, switches to project B, and proves the stale result is
  stopped and cannot reach project B's database or UI.

Source commit:

- `97bee11 Isolate model work across project switches`

## Verification

- Red regression proof: before the fix, a delayed debt result from project A
  was written into project B. The same test passes after the ownership guard.
- Clean detached-worktree build: 839 tests passed.
- Packaged product flow: first import, local-index restore, two-project stale
  callback isolation, model selection, course generation, lesson entry, code
  evidence, concepts, calendar, and clean shutdown passed.
- Installed live-model flow: model discovery, streamed course generation, nine
  injected HTTP 503 responses, manual recovery, repair, settlement, and
  same-process plus separate-process resume passed.
- Real-state compatibility: 9 Agent providers and 10 projects discovered from
  an isolated copy of the current user state in 0.215 seconds.
- Data protection: source database and isolated-copy logical state were
  unchanged; no task left a residual process.
- Runtime isolation: Seatbelt denied network access and no new native crash
  report was written for `debrief` or `debrief-exercise-worker`.
- Foreground-motion idle gate: 3.642% of one CPU core; 293.266 MB peak RSS;
  0 MB RSS growth.

## Artifact

- Installed app: `/Applications/debrief.app` (Build 1037, arm64)
- Previous app backup:
  `/Applications/debrief.app.build1035-backup-20260720-151900`
- QA DMG: `dist/qa/debrief-0.1.0-1037-arm64-local-qa.dmg`
- SHA-256:
  `d607fede2f43a28ec6c44914ec25e9f1ac8c801f04b54cd5a618ff2fb52c113c`

The current course route is captured in
`live-model/screenshots/01-course-map.png`; the adaptive repair state is in
`live-model/screenshots/03-repair-route.png`. The full journey, request log,
restart screenshots, real-state report, database fingerprints, power report,
and native crash report are stored beside this document or the QA artifact.
