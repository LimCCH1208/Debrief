# Gameful course slice acceptance

Date: 2026-07-17

Build: 901

Branch: `codex/review-crash-and-navigation`

## Accepted behavior

- The application shell remains restrained while the course route uses a brighter game-world layer.
- Importing the debrief repository produces a complete 14-level course route before the first lesson opens.
- An unlocked level uses a state-bound beacon and animated route signal; locked levels remain visibly unavailable.
- Opening level 1 presents a mission scene before entering the lesson.
- With no model configured, the level keeps its place and offers model selection instead of failing or losing the route.
- QA-only frozen launches explicitly skip the user's macOS Keychain. Normal installed launches keep Keychain storage enabled.

## Evidence

- `build-901-live-course-map.png`: installed Build 901 after importing the repository.
- `build-901-live-mission-opening.png`: installed Build 901 mission opening.
- `animation-frame-a.png` and `animation-frame-b.png`: live route frames captured 900 ms apart.
- Pixel comparison: 12,605 changed pixels of 890,112 total pixels (1.4161%).
- Runtime log scan: no `QPainter`, `Traceback`, `CRITICAL`, or `ERROR` entries.

## Verification

- Focused configuration, packaging, release, curriculum, and gameful-learning tests: 84 passed.
- Full suite during packaging: 655 passed.
- Product-flow, quest-flow, exercise sandbox, live-model relay, mounted-DMG, install, and reinstall smoke checks passed.
- Native crash gate passed for `debrief` and `debrief-exercise-worker`.
- Local QA artifact: `dist/qa/debrief-0.1.0-901-arm64-local-qa.dmg`.
