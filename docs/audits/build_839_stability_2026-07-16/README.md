# Build 839 stability audit

- Scope: chat replay status lifecycle, packaged macOS launch, course-map accessibility.
- Regression: error auto-hide now uses a widget-owned single-shot timer; destruction cancels the callback with the widget.
- Targeted stress: the real teaching-worker soak test passed 20 consecutive runs.
- Full suite: 544 tests passed.
- Package: `debrief-0.1.0-839-arm64-local-qa.dmg`.
- SHA-256: `23da57a06f1449dd52bb34e4a3c017acb04c9b1dfc0c1064278d50424dec9526`.
- Architecture: the app and exercise worker are both arm64.
- Package checks: DMG verification, installed-app relaunch, and exercise sandbox smoke passed.
- Real Mac acceptance: the restored course map exposed 31 actionable accessibility buttons and remained responsive.

`01-real-mac-course-map.jpeg` is the final packaged-app acceptance capture.

## Observed automation boundary

Computer Use emits three AppKit negative-geometry warning pairs only when one call both launches the app and immediately captures its first accessibility frame. Normal packaged launches, isolated-data launches, and accessibility reads after a stable launch did not emit the warning or terminate the app. No speculative layout patch is included in this build.
