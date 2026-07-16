# Build 876 native macOS crash gate

## Scope

Build 876 turns macOS `DiagnosticReports` into a release-blocking signal. A
green Python test run or normal process exit is no longer enough: the build,
mounted DMG, isolated install, reinstall, and installed course walkthrough must
also produce no new `debrief-*.ips` or `debrief-*.crash` report.

The scanner records a marker before runtime validation, checks both the active
and `Retired` report directories, reads only each matching report's first-line
metadata, and leaves every existing report untouched. Reports older than the
marker are ignored; any newer matching report fails the gate even when its
build metadata is missing or belongs to another debrief build.

## Historical crash classification

The only active report found before this round was
`debrief-2026-07-16-130456.ips`, from Build 847. Its parent process was `codex`,
its lifetime was about half a second, and the main thread aborted while AppKit
was registering `NSApplication`, before Debrief opened its database, scanned a
project, or entered a review. It was an old non-interactive automation launch,
not evidence of a Build 876 review crash. It remains on disk and is correctly
excluded by the new time baseline.

## Release integration

- `scripts/build-mac.sh` emits `build/native-crash-gate.json` after frozen-App
  product and live-model flows.
- `scripts/package-mac-qa.sh` spans the full build, mounted DMG, isolated
  launches, and reinstall; its manifest now requires `native_crash_gate: true`.
- `scripts/release-mac.sh` spans the signed build through the final App extracted
  from the stapled DMG.
- The signed manifest independently parses the crash report JSON and refuses to
  exist unless it proves the same build has zero new reports.
- Both macOS GitHub workflows retain the crash-gate JSON beside their App or
  signed release artifacts.

## Installed evidence

The installed `/Applications/debrief.app` Build 876 completed the real Qt course
path with an isolated loopback model and then passed a separate native-crash
scan. The machine-readable result is
[`installed-native-crash-gate.json`](installed-native-crash-gate.json).

- [Course map from zero progress](01-course-map.png)
- [Wrong-answer repair route](02-repair-route.png)
- [Settlement and next-quest unlock](03-settlement.png)

## Verification

- Focused crash, packaging, release, and manifest tests: 33 passed.
- Full suite: 620 passed.
- Frozen source App native crash gate: passed.
- Mounted-DMG and isolated install/reinstall native crash gate: passed.
- Installed Build 876 quest, product-flow, unified live-model UI quest, and
  native crash gate: passed.
- QA DMG: `dist/qa/debrief-0.1.0-876-arm64-local-qa.dmg`.
- SHA-256: `09cc3364b6237ea9cfa377d85640c5dcf6300849a2afd1df582426ed01f4eb10`.

This is still an ad-hoc local QA build. Developer ID signing and Apple
notarization remain the external credential boundary; the release workflow is
prepared to enforce the same native-crash evidence when those credentials are
available.
