# Checkpoint runtime acceptance

Build 903 connects Python `predict_output` checkpoints to the existing macOS exercise sandbox. The course shell and Agent entry are unchanged.

## Observable behavior

- Submitting an eligible Python prediction starts the fixed exercise snippet in the isolated worker while model grading continues independently.
- A successful run makes bounded stdout the validated result and labels the receipt `安全沙箱 + 课程模型 + 项目证据`.
- The first output difference is derived from the learner prediction and real stdout.
- Runtime errors show only the final exception line. Local paths and full tracebacks are not rendered in the lesson.
- A runtime failure stays distinct from the learning grade and does not blame the learner for generated code that cannot run.
- TypeScript and other non-Python checkpoints keep their native course evidence and never claim Python sandbox execution.
- Course runtime attempts flow through the existing `exercise_attempt` persistence route.
- Lesson changes and app shutdown cancel active checkpoint workers through the bounded shutdown protocol.

## Evidence

- `01-runtime-repair.png`: real stdout differs from the prediction.
- `02-runtime-aligned.png`: prediction is confirmed by real execution.
- `03-runtime-failure-narrow.png`: concise runtime failure at 720 px.
- Focused course, sandbox, lifecycle, and shell tests: 141 passed.
- Full suite: 665 passed.
- Source Seatbelt execution, packaged worker smoke, quest flow, product flow, live-model relay, DMG install/reinstall, and native crash gate passed.

## Artifact

`dist/qa/debrief-0.1.0-903-arm64-local-qa.dmg`
