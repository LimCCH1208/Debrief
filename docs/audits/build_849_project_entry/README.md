# Build 849 Project Entry

Date: 2026-07-16

## Defect Reproduced

The Build 848 packaged walkthrough showed two related entry risks:

- a secondary project row described itself as single-click navigation, while
  assistive activation still required selecting the row and pressing Enter;
- a click followed by keyboard confirmation could reach the project handler
  twice within a few milliseconds, producing duplicate import or curriculum
  calls.

This is more than cosmetic. Duplicate activation can start overlapping project
work and was therefore treated as part of the historical replay-crash family.

## Fix

- The visible `进入课程` gate is now a real, focusable `QToolButton`, not only a
  painted label.
- The embedded route owns pointer activation and the list owns keyboard
  activation, removing the duplicate pointer signal connection.
- `ImportController` rejects a second activation of the same resolved project
  within 500 ms as a final idempotency guard.
- The button exposes the project-specific accessible name and description.

## Packaged Mac Acceptance

The final Build 849 app was copied to an isolated bundle with a cloned Build 848
QA database. The app still opened on the Agent chooser. After opening Codex, the
visible `进入课程` control for `quant-New-project-2` was clicked once.

Observed result:

- the 203 GB project completed a fresh import without exiting the app;
- 1,081 code files, 12,884 concepts, and 3,336 Agent traces were indexed;
- the course route opened in the explicit `等待模型` state because this isolated
  run intentionally had no provider credentials;
- the app closed normally after the route appeared.

The captured application log contains exactly one of each transition:

```text
import_project 触发
on_import_done 触发
show_curriculum 触发
```

There is no second import, second curriculum open, crash traceback, or stale
worker shutdown message.

## Evidence

- `01-project-entry-button.png`: Codex detail with the larger visible course gate.
- `02-large-project-course-open.png`: the large project opened its course route.
- `03-single-import.log`: the isolated packaged-app transition log.

## Verification

- `45 passed` for Agent entry, import controller, and main-window route tests.
- `555 passed` in the complete packaging gate.
- exercise sandbox smoke passed.
- quest flow smoke passed.
- copied-install and second-launch smoke passed.
- DMG CRC verification passed.

Artifact:

```text
dist/qa/debrief-0.1.0-849-arm64-local-qa.dmg
SHA-256 d92bd6c679851111685a3bb38e34b7382b5cfc59ed915c0ea52923f62e3f5b4a
```
