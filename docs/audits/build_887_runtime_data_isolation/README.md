# Build 887 runtime data and diagnostic isolation gate

## Result

Importing `debrief.__main__` no longer creates a user-data directory or installs
a file logger. Logging begins only inside `main()`, after the runtime data root
has been resolved. This prevents pytest collection, helper imports, and QA fault
injection from appending synthetic stack traces to the user's diagnostic log.

`DEBRIEF_DATA_DIR` now controls the source checkout as well as the frozen App.
Config, SQLite, icon caches, agent caches, instance locks, and logs therefore
share one explicit runtime root in development, automation, and packaged QA.
The documented isolated-source launch command now matches the actual behavior.

## Verification

- Focused lifecycle, environment, and release tests: `35 passed`.
- Full repository suite: `634 passed`.
- A source launch with `DEBRIEF_DATA_DIR=build/source-isolation-887` created its
  database and logs only below that directory.
- `/Applications/debrief.app` reports Build `887`, arm64, and an isolated launch
  wrote `temp/debrief.db` plus `temp/logs/debrief_2026-07-17.log` under
  `build/installed-887-isolation`.
- Both isolated runtime roots are mode `0700`; both databases are mode `0600`.
- The pre-existing user diagnostic log kept SHA-256
  `8d13cc1125dfa734f278260db085244f7397bf1f4b4a2c6037b45f2f9f81c242`
  before and after focused tests, all 634 tests, the frozen build, QA package,
  install, product smokes, and live-model recovery gate.
- The frozen App, mounted DMG, copied install, and final `/Applications` install
  passed exercise, quest, five-page product, and live-model recovery gates.
- No new native crash report was written for `debrief` or
  `debrief-exercise-worker`.
- QA DMG SHA-256:
  `7dfb833b3c586ae263492f5e57b36c13e84e8f38b471c0848a6f228b2ea41e57`.

## Evidence

- `installed-isolated-startup.txt` records the final installed process launch.
- `installed-isolated-app.txt` proves the App-selected log root.
- `runtime-isolation.json` binds the paths, permissions, and unchanged legacy
  diagnostic hash into a machine-readable result.
- `01-course-map.png` and `07-code-replay-recovered.png` preserve the final
  installed course and replay surfaces.
- `qa-manifest.json`, both native crash reports, and `qa-dmg.sha256` bind this
  round to the final Build 887 artifact.

The historical `debrief.log` remains untouched as user data. Build 887 stops
future imports and test runs from writing to it; normal runtime diagnostics use
the date-rotated log below the selected data root's `temp/logs` directory.
