# Build 1151 installed product audit

Date: 2026-07-22

## Scope

- Source commit: `043d4464` (`Discard stale model background results`)
- Packaged app: `/Applications/debrief.app`
- Bundle build: `1151`
- Package: `dist/qa/debrief-0.1.0-1151-arm64-local-qa.dmg`

## Result

- Full test suite: `927 passed`
- Packaged product-flow smoke: passed
- Installed product-flow smoke: passed
- Installed cross-platform live-model flow: passed
- Separate-process course resume: passed
- Injected model failure and recovery flow: passed
- Native crash gate: passed
- Idle power gate: passed (`3.344%` of one core during the forced foreground-motion sample)
- DMG checksum verification: passed

The installed course surface uses the restrained black/graphite two-column route. The large cyan/blue course world shown by the older running process is not present in Build 1151. `screenshots/01-course-map.png` and `screenshots/05-restarted-course-map.png` are direct renders from the installed application.

## Model-switch isolation

Project background workers are stamped with the active model epoch. Switching models now retires knowledge-debt and daily-summary workers, and late callbacks from the previous model cannot write stale results into the active project or UI.

## Remaining runtime note

A pre-existing debrief process (`PID 22795`) remained protected while macOS was locked. The application bundle was successfully replaced with Build 1151, but that already-running window will continue displaying its in-memory older UI until it exits. The next normal launch will load Build 1151.
