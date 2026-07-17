# Execution Theatre acceptance

Build 902 adds a focused, gameful result layer to course checkpoints without changing the homepage, Agent selection, or the professional application shell.

## Observable behavior

- A submitted prediction is retained and shown beside the validated course result.
- Correct answers use a restrained mint/cyan alignment signal.
- Partial or incorrect answers branch into an amber repair path and identify the first meaningful divergence.
- The animation runs once and stops. Reduced-motion mode renders the same information without the sweep.
- The source is labelled `课程模型 + 项目证据`. The interface does not claim that code was executed in the sandbox when it was not.
- Model failures keep the existing retryable feedback instead of showing a fabricated trace.

## Evidence

- `wrong-repair.png`: wide repair state.
- `correct-aligned.png`: wide aligned state.
- `wrong-repair-narrow.png`: 760 px narrow-layout check.
- Focused tests: 80 passed.
- Full suite: 657 passed.
- Packaged live-model smoke verifies both recovered-correct and deliberate-wrong backend grades are bound into the trace.
- Build 902 packaging, mounted-DMG smoke, install/reinstall smoke, and the native crash gate passed.

## Artifact

`dist/qa/debrief-0.1.0-902-arm64-local-qa.dmg`

Sandbox stdout is still a separate exercise capability. Binding its first changed value into this theatre is a later extension and is not claimed by this round.
