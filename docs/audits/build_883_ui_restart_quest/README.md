# Build 883 quest UI restart gate

## Result

The packaged live-model flow now proves course continuity through a real UI
restart. After completing the first quest, the smoke test closes the original
window and database, creates a fresh `ConfigManager`, `DB`, and `MainWindow`,
then reopens the same project from persisted state.

The restarted course map must show the first quest archived, the second quest
available and clickable, later quests still locked, restored XP, and no repeat
onboarding. The test then opens the second quest and waits for its first
blocking teaching beat. This replaces the previous database-only restart check
with the same behavior a learner sees after reopening debrief.

## Verification

- Focused live-model smoke tests: `2 passed`.
- Full repository suite: `628 passed`.
- QA packaging reran the same `628` tests and all packaged product smokes.
- `/Applications/debrief.app` reports Build `883` and passed normal startup,
  exercise sandbox, quest flow, product flow, and live-model relay checks.
- QA and installed-app checks found no new native crash report for either
  `debrief` or `debrief-exercise-worker`.
- QA DMG SHA-256:
  `768bb2fceaf86a3fa5dd971dfa3466d6d1cc19ead62d346a12d6065b0e4c8e9d`.

## Evidence

- `01-course-map.png` shows the generated five-quest route.
- `02-repair-route.png` shows the wrong-answer repair branch.
- `03-settlement.png` shows the completed first-quest settlement.
- `04-restarted-course-map.png` shows the freshly recreated app state with
  quest 01 archived, quest 02 open, and restored XP.
- `qa-manifest.json`, `qa-native-crash-gate.json`, and
  `installed-native-crash-gate.json` record package and installed-app checks.

The model relay is a deterministic local OpenAI-compatible service used to
exercise the real network and parsing path. It does not claim a paid provider
request or Apple notarization.
