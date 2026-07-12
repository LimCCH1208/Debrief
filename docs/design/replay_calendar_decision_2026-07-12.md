# Replay Calendar Decision

## Decision

The golden-tree and neural-field experiments were removed from the active product UI. Their Git history remains available on `codex/erdtree-visual-rebuild` at commit `b529126`.

The active replay-history surface returns to the restrained yearly calendar from `fa52220` because it is clearer, easier to scan, and more consistent with the rest of debrief.

## Current Completion Pass

- The existing year heatmap, replay metrics, recent-day ledger, and empty state remain intact.
- `CalendarPanel.set_activity` accepts the current project, concept, and evidence payload from `MainWindow`.
- A selected-day rail shows the real project name, evidence count, replay segments, related concepts, and summary state.
- Heatmap, selected-day rail, and recent ledger share one selected date.
- Empty dates do not open an empty replay dialog.
- When the current streak is zero, the header shows the most recent replay date instead of `连续 0 天`.
- The page has no continuous animation or background timer cost.

## Validation

- Screenshot set: `tools/test_reports/ui_audit/2026-07-12-replay-calendar-polish/`
- Tests: `QT_QPA_PLATFORM=offscreen .venv/bin/pytest -q`
- Mac build: `scripts/build-mac.sh`
