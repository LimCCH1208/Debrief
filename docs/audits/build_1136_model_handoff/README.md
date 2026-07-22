# Build 1136 model handoff audit

- Source commit: `a3989b539527ab06857043012db062ff5a0c5cc4`
- Full test suite: `918 passed`
- Frozen app: `/Applications/debrief.app` (`CFBundleVersion=1136`)
- Installed product-flow smoke: passed
- Local QA DMG: `dist/qa/debrief-0.1.0-1136-arm64-local-qa.dmg`
- SHA-256: `a9f75cceb222352894d80e7e9a15fca3d3167c271851fd7ae889ba9d63d671e5`

## Acceptance

1. Every curriculum worker is stamped with both project and model epochs.
2. Skeleton and lesson workers no longer write the shared cache before the main thread accepts their result.
3. Changing the model cancels and retains old workers safely, then resumes the visible skeleton, lesson, grade, or repair checkpoint with the new route.
4. Both the dedicated model picker and the model fields inside Settings use the same handoff path.
5. The existing course remains unchanged until the learner explicitly chooses `应用新模型` when no task is currently waiting.

## Visual evidence

- `01-model-ready-course-preserved.png`: new route is connected while the current course remains intact.
- `02-new-model-rebuilding.png`: explicit application enters a visible rebuilding state.
