# Build 1072 workspace resume audit

## Scope

Verify that the installed macOS app remembers the last active indexed project and
main workspace across a full process restart without rescanning the project or
discarding its cached course.

## Result

- A fresh install still opens on Project Memory.
- Opening an indexed project records its project path and active main view.
- Restarting from Course Quest restores the cached course map directly.
- Restarting from Code Evidence restores the same project and opens its source.
- A launch with an explicit `--import` target skips previous-workspace restore.
- A missing or unindexed remembered path falls back to Project Memory.

## Evidence

- `restored-course.png`: installed Build 1072 after restarting with no import
  argument; Course Quest is active and the cached five-node route is visible.
- `restored-code-evidence.png`: installed Build 1072 after switching to Code
  Evidence and restarting again; `app.py` is readable immediately.

The project and model traffic used only the repository QA fixture and a
loopback-only deterministic relay. No user API key or remote model was used.

## Gates

- Targeted: `71 passed`
- Full suite: `866 passed`
- Packaged QA suite: `866 passed`
- Quest flow, product flow, live model flow, separate-process resume, exercise
  sandbox, native crash gate, and idle power gate passed.
- Idle foreground motion: `2.576%` of one core, `0.016 MB` RSS growth.
- Installed artifact: `debrief 0.1.0 (1072)`
