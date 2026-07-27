# Build 1338 course sidebar readability

- Source commit: `cd194682c23ea00007f3a2a8403b5d7224b61dcb`
- Installed build: `1338`
- Scope: raise the course sidebar's functional metadata, progress, next-step, and status labels from 11px to 12px.
- Preserved: homepage, course body typography, pixel indices, navigation, colors, and interaction behavior.

## Verification

- Focused route-row tests: 3 passed.
- Curriculum and main-flow regression suite: 373 passed.
- Full package suite: 1173 passed.
- Packaged live-model, resume, spaced-review, course-refresh, sandbox, Keychain, product-flow, idle-power, and native-crash gates passed.
- Installed app opened the saved `debrief` course and rendered the course route without losing local progress.

## Evidence

![Installed Build 1338 course route](01-course-route-readable.jpeg)
