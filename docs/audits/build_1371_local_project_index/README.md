# Build 1371 local project index acceptance

Date: 2026-07-27

## Scope

- Keep startup Agent discovery shallow and responsive.
- Enrich project memory from bounded local metadata only after an Agent is opened.
- Preserve existing model-enriched project memory.
- Expose a memorable purpose, entry cues, and detected stack for generic local projects.
- Keep course generation and navigation clickable after the asynchronous refresh.

## Automated evidence

- Focused project-index and Agent UI tests: 115 passed.
- Full source suite: 1187 passed.
- Packaged live-model flow: passed, including course generation, failure recovery,
  project switching, restart resume, spaced review, and crash gates.
- macOS Keychain and exercise sandbox gates: passed.
- QA DMG checksum and mounted-app flow: passed.
- Foreground motion idle gate: 4.505% of one CPU core, 0.016 MB RSS growth.

## Installed app evidence

- Installed: `/Applications/debrief.app`
- Build: 1371
- Previous Build 1368 retained under `build/app-backups/`.
- Real local discovery: 9 Agent families and 15 project associations.
- Hermes and Cursor Agent entries were opened through the native UI.
- The application closed normally after the walkthrough.

Screenshots:

- `01-hermes-detailed-project-memory.png`
- `02-hermes-project-index-list.png`
- `03-cursor-detailed-project-memory.png`
- `04-cursor-project-index-list.png`

The Cursor walkthrough confirms that previously generic projects now expose
reader-facing memory such as the current research goal, acceptance route,
technology stack, and local entry files without sending project files to a model.
