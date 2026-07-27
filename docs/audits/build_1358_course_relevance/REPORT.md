# Build 1358 Course Relevance Verification

Date: 2026-07-27

## Scope

Verify that a regenerated local course keeps beginner-facing core quests on
production code, migrates the installed app from the previous curriculum
prompt, and preserves an actionable recovery path when the saved model
credential cannot be read.

## Result

- Build 1358 installed at `/Applications/debrief.app`.
- Curriculum prompt upgraded to version 9 and the real `debrief` project route
  regenerated automatically.
- Core part-two quests now reference production files under `src/` instead of
  tests, installer code, release scripts, or QA tools.
- The first lesson opens without a crash. When the legacy API key cannot be
  read, the lesson explains the credential boundary and offers a single
  `重新验证 API Key` action.
- Restarting the installed app preserves the route and returns to the pending
  first lesson from the home resume entry.

## Evidence

1. `01-production-course-route.jpeg` — regenerated production-code course map.
2. `02-credential-recovery-lesson.jpeg` — truthful in-lesson API key recovery.
3. `03-restart-resume-entry.jpeg` — route and current lesson preserved after
   restart.

## Automated Gates

- Targeted curriculum and controller tests: 228 passed.
- Full packaged test suite: 1178 passed.
- Live model flow, wrong-answer repair, settlement, restart, spaced review, and
  course refresh: passed.
- Cross-platform live model flow: passed.
- Keychain cross-build recovery: passed.
- Exercise sandbox smoke: passed.
- Native crash gate: passed.
- Idle performance: 2.511% of one core, 0 MB RSS growth.

## Artifact

`dist/qa/debrief-0.1.0-1358-arm64-local-qa.dmg`

The remaining API key entry is intentionally not automated: credentials must
be supplied by the user and are not stored in the repository or audit output.
