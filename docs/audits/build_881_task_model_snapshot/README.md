# Build 881 task model snapshot audit

## Result

Model-backed work now freezes the selected provider, model, API base, API key,
token limit, and temperature when the task starts. Changing the global model
setting while work is running only affects the next task.

The rule covers:

- project tagline and knowledge-debt analysis;
- curriculum skeleton and lesson generation;
- grading and same-concept repair exercises;
- daily summaries;
- normal code chat and inline review streams.

## Verification

- Focused regression: `49 passed`.
- Full repository suite: `626 passed`.
- QA packaging reran the same `626` tests.
- The installed `/Applications/debrief.app` reports Build `881` and passed
  ordinary startup, exercise sandbox, quest flow, product flow, and live model
  relay checks.
- Both QA packaging and the installed-app check found no new native crash report
  for `debrief` or `debrief-exercise-worker`.
- QA DMG SHA-256:
  `65979f1e8409fe621f368d70dce74bedde961b3cdb6933eee9ac297c2d0b7f18`.

## Evidence

- `model-picker.png`: current model selection surface; this backend correction
  introduces no extra UI controls.
- `qa-manifest.json`: Build 881 package identity and checksum.
- `qa-native-crash-gate.json`: packaged QA crash gate.
- `installed-native-crash-gate.json`: final `/Applications` crash gate.

The screenshot uses a synthetic relay URL and placeholder secret. It does not
contain a user credential and does not make a paid provider request.
