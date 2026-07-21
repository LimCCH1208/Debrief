# Build 1092 Replay Trail Gate

This audit records the installed macOS application completing the deterministic
local-model journey end to end.

## Artifact

- App: `/Applications/debrief.app`
- DMG: `dist/qa/debrief-0.1.0-1092-arm64-local-qa.dmg`
- SHA-256: `50d98ddd779e92287a362a04cc7d3424dfc6897c961c7c0dde94c70f2daa23be`

## Acceptance Results

- Course route generation, retry recovery, repair route, and settlement passed.
- Code replay recovered after an injected network failure.
- The successful replay was persisted as one replay segment with two evidence
  messages and appeared on the selected calendar day.
- A separate process restart preserved the route and opened the next quest and
  lesson.
- Final state: 55 XP; replay trail verified on 2026-07-21.

The relay used for this gate was loopback-only and deterministic. No user
project data or external model traffic was involved.

Key screenshots:

- `screenshots/07-code-replay-recovered.png`
- `screenshots/07b-replay-trail.png`
- `screenshots/10-process-restarted-next-lesson.png`
