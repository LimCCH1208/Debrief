# Build 1097 project index lifecycle audit

Date: 2026-07-21

## Scope

- Upgrade active project-memory indexes to schema 3 without deleting offline projects.
- Treat local startup indexes as placeholders that can be enriched later.
- Refresh legacy model indexes once, then reuse the completed cache.
- Limit automatic index enrichment to three projects per application launch.
- Remove the invalid historical cache entry whose project path was empty.

## Automated evidence

- `886 passed` in the full pytest suite.
- Mac QA package gates passed: product flow, model outage recovery, separate-process resume, exercise sandbox, quest flow, native crash reports, and foreground-motion idle power.
- Native foreground-motion idle gate: 2.362% of one core, 0 MB RSS growth.
- DMG: `dist/qa/debrief-0.1.0-1097-arm64-local-qa.dmg`
- SHA-256: `9e6642ce9ef4d6bbc670011d960912b03fb50e3a8fbcee75f45a5a800dfd4d7a`

## Installed-app evidence

- Installed `/Applications/debrief.app` reports Build 1097.
- The real Hermes project-memory page retained its detailed memory cues and technology stack.
- The existing debrief project opened its saved five-stage course route successfully.
- Startup removed only the empty-path cache record; 34 historical records remain.
- No configured model credential was available, so startup performed no external enrichment calls.

Screenshots:

- `hermes-project-memory.jpeg`
- `course-resume.jpeg`
