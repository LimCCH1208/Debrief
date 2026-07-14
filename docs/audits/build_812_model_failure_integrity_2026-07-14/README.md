# Build 812 model failure integrity audit

## Scope

- Transport failures (401, 403, 408, 429, timeout, connection and 5xx) do not become `wrong` or `partial` learning evidence.
- A transport failure ends the current request instead of entering the semantic JSON-repair path.
- Malformed grading output remains retryable and is not recorded as a learner mistake.
- The submitted answer remains visible, and the lesson returns to the `predicting` state with a clear retry action.

## Evidence

- `01-grade-retry-state.png`: rendered retry state with the answer preserved.
- Test suite: `505 passed`.
- Package: `dist/qa/debrief-0.1.0-812-arm64-local-qa.dmg`.
- SHA-256: `06b4b5f56f97dd0853f3d7ce6cacf629abdc6f243d33732726da196506ca4d73`.
- Package verification: DMG checksum, exercise sandbox smoke, app launch smoke and strict code-sign verification passed.
