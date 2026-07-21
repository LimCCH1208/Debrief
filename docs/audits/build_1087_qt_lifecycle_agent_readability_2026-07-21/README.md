# Build 1087 Qt lifecycle and Agent detail audit

## Scope

- Replaced unowned UI `QTimer.singleShot` callbacks with timers parented to the owning Qt object.
- Added per-test Qt deferred-delete cleanup so combined suites catch callbacks that outlive their widgets.
- Increased the selected project index and archived project rows by one readability step.
- Increased row height only enough for the larger Chinese text; the existing restrained layout remains unchanged.

## Verification

- Full test suite: `880 passed in 23.80s`.
- Previously crashing combined Qt suite: `66 passed`, clean process exit.
- Product flow smoke, live-model recovery/resume smoke, exercise sandbox smoke, quest flow smoke: passed.
- Native crash gate: no new reports for `debrief` or `debrief-exercise-worker`.
- Foreground motion idle gate: 2.304% of one core, 280.328 MB peak RSS, 1.562 MB growth.
- Installed app: `/Applications/debrief.app`, build `1087`.

## Installed screenshots

- `01-installed-hermes-overview.jpeg`: selected Hermes project index at the top of the page.
- `02-installed-hermes-projects.jpeg`: native outer-page scrolling with two enlarged archived project rows.

## Artifact

- DMG: `dist/qa/debrief-0.1.0-1087-arm64-local-qa.dmg`
- SHA-256: `6af0f6517114d36e52f6ccd9140e20483b558ae8f8b060c0325feb626e7866e3`
