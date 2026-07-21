# Build 1074 project course status audit

## Scope

- Show truthful project-entry states before opening a course: not generated, ready, active, waiting for model, due for review, and completed.
- Ignore stale learning rows that no longer belong to the current cached course route.
- Refresh local course status when returning to Project Memory without rescanning files or calling a model.

## Automated gates

- `870 passed`
- `scripts/package-mac-qa.sh` passed product-flow, live-model recovery, relay evidence, native crash, exercise sandbox, quest-flow, DMG verification, and idle-power gates.
- Packaged artifact: `debrief-0.1.0-1074-arm64-local-qa.dmg`

## Real installed-app acceptance

Tested `/Applications/debrief.app` against a copy of the user's real local data and then through the installed UI.

- Build reported `1074`.
- Discovery found 9 providers and 15 projects.
- Source and copied databases remained unchanged during compatibility audit.
- Network was denied during the isolated compatibility run.
- No new native crash report was created.
- Codex -> debrief displayed `等待模型`, `第 1/5 关 · 答案已保存`, and `继续第 1 关` before entry.
- Clicking `继续第 1 关` restored the same waiting-for-model lesson state.
- Projects without a cached route displayed `尚未生成` and `生成课程`.

## Evidence

- `codex-project-status.png`: truthful state shown at the project-memory entry.
- `restored-waiting-model.png`: persisted lesson state after clicking the entry.
- `real-state/report.json`: isolated real-data compatibility result.
