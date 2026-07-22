# Build 1132 Agent record-state audit

## Scope

- Distinguish an installed Agent with no local development records from an Agent whose records exist but no longer resolve to a valid project.
- Keep the recovery action local: select the moved or existing project folder.
- Preserve the Agent overview/detail/back navigation and the course-first project entry.

## Evidence

- Source commit: `a63cb0eebd4ce81372740ef9b8a0ae3936854bf6`
- Full suite: `913 passed`
- Installed app: `/Applications/debrief.app`, build `1132`
- Installed-app product flow smoke: passed
- QA DMG: `dist/qa/debrief-0.1.0-1132-arm64-local-qa.dmg`
- SHA-256: `6337c47cdeaed26ab2739e093253579811ef5c911f50ce3de779a33456b0ac2f`
- Frozen gates: product flow, model interruption recovery, separate-process resume, curriculum cache recovery, exercise sandbox, Keychain, DMG checksum, native crash, and idle power passed.
- Foreground ambient motion: `2.736%` of one CPU core; RSS growth `0.031 MB`.

## Screenshots

- `01-no-local-records.png`: Gemini CLI has no importable local development records.
- `02-unlinked-local-records.png`: Hermes records exist, but the original project cannot be resolved; folder relinking is offered.
