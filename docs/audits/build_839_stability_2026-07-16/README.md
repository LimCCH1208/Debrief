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
- Installed app: `/Applications/debrief.app`, Build 839; its main executable matches the packaged executable SHA-256.
- Teacher motion: two installed-app frames changed 6,264 pixels inside the portrait region; transparent cutouts and low-power motion are active.

`01-real-mac-course-map.jpeg` is the final packaged-app acceptance capture.
`02-teacher-mira-motion.gif` and `03-teacher-rowan-motion.gif` show the event pose settling into the shared low-power idle motion.

## Observed automation boundary

Computer Use emits three AppKit negative-geometry warning pairs only when one call both launches the app and immediately captures its first accessibility frame. Normal packaged launches, isolated-data launches, and accessibility reads after a stable launch did not emit the warning or terminate the app. No speculative layout patch is included in this build.
