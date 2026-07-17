# Build 917 learning-transfer gate

## Scope

Build 917 separates a lesson's root checks into explicit `understanding`,
`practice`, and `transfer` roles. The first check must confirm the taught rule;
the final check must move to a scenario that is absent from the worked examples
and project snippet. Reusing a worked example now fails the lesson quality gate
and triggers the existing regeneration path.

Existing v8 lesson caches migrate in place to v9. Learner answers, grades, and
lesson status are retained. Roles on legacy exercises are inferred from their
position; legacy lesson wording is preserved rather than silently rewritten.

## Evidence

- `01-understanding-check.png`: first actionable checkpoint.
- `02-transfer-check.png`: second checkpoint after the user explicitly
  continues from the understanding check.
- `03-real-mac-build-917.jpeg`: installed `/Applications/debrief.app` using the
  real debrief project and migrated user cache.

## Verification

- `PYTHONPATH=. .venv/bin/pytest -q`: 693 passed.
- Local OpenAI-compatible relay: model discovery, SSE, course generation,
  transfer-role validation, grading, retry, and recovery passed.
- Product-flow, exercise-sandbox, quest-flow, DMG launch, install/relaunch,
  idle-power, and native-crash gates passed.
- Installed bundle: `0.1.0 (917)`; deep code-sign verification passed.
- DMG: `dist/qa/debrief-0.1.0-917-arm64-local-qa.dmg`.
