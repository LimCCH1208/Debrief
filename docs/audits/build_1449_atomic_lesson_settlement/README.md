# Build 1449: Atomic Lesson Settlement

Date: 2026-07-28

## Scope

- Make lesson XP, mastery evidence, quest state, and route-node state commit as
  one SQLite transaction.
- Roll back the whole settlement when any step fails or the process is killed.
- Prevent an interrupted grade worker from writing progress after a project
  switch.
- Restore stale curriculum completion flags from authoritative SQLite route
  state when the course cache could not be written.

## Acceptance Evidence

- `uv run python -m py_compile src/debrief/data/db.py src/debrief/app/curriculum_controller.py src/debrief/app/workers.py src/debrief/engine/learning_progress.py`
- `uv run pytest -q tests/test_learning_progress.py tests/test_curriculum_controller_gamification.py -x`
  - 126 passed
- `uv run pytest -q tests/test_db_migration.py -x`
  - 21 passed
- `uv run pytest -q`
  - 1239 passed in 67.51s
- `git diff --check`

## Notes

This round changes persistence behavior only. It does not change UI layout or
visual assets, so no new application screenshot or installed build was
produced.
