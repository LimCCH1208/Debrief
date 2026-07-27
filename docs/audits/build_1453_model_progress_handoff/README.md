# Build 1453 model progress handoff

## Failure mode

A completed local grade-progress write was stamped with both project and model
epochs. If the learner changed model while that SQLite write was finishing, the
database commit remained valid but its completion callback was discarded as
though it belonged to another project. The current window could therefore show
stale XP, mastery, quest state, and feedback until the course was reopened.

## Fix

- Keep model epochs on workers that actually depend on a model response.
- Treat grade-progress workers as local persistence work.
- Accept their completion across model-only changes.
- Continue rejecting them after project switches or course regeneration.
- Keep in-flight local progress writes alive when model tasks are retired.

## Verification

- Model-change and project-change progress dispatch tests: passed.
- Main-window model/project retirement tests: passed.
- Curriculum, shell, and product-flow group: `191 passed`.
- Full suite: `1244 passed in 63.36s`.
