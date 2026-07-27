# Build 1437 Keychain Recovery And Model Lifecycle

## Scope

- Retry a transient macOS Keychain read before asking the learner to re-enter an API Key.
- Keep a real provider `401` on the explicit model revalidation route.
- Retire model-catalog workers before their dialog is destroyed.
- Bind live-model QA timers to the window that owns them.
- Keep runtime soak tests isolated from the user's real Keychain.

## Build

- Commit: `3fde701759cf0709d370359f75441efb10303f17`
- App: `/Applications/debrief.app`
- Version: `0.1.0`
- Build: `1437`
- Artifact: `dist/qa/debrief-0.1.0-1437-arm64-local-qa.dmg`

## Verification

- Clean worktree test suite: `1229 passed`
- Targeted Keychain, model picker, shell, and live-model tests: `150 passed`
- Installed real-state audit: passed
- Agent discovery on isolated real state: 9 providers / 15 projects / 0.693 seconds
- Source and copied database data: unchanged
- Source and copied curriculum cache: unchanged
- Network during real-state audit: denied
- Native crash gate: passed
- Residual processes: none
- Installed live-model journey: passed
- Full course: 5 quests completed
- Course XP: 255
- Mastery concepts: 7
- Spaced review and course-refresh history restart: passed
- Official protocol routes: OpenAI, Anthropic, Gemini, and DeepSeek passed

## Evidence

- `real-state/report.json`
- `real-state/native-crash-gate.json`
- `live-model/journey.json`
- `live-model/backend-journey.json`
- `live-model/screenshots/02d-model-key-revalidated.png`
- `live-model/screenshots/14a-complete-course-map.png`
- `live-model/screenshots/21-course-refresh-history-detail.png`

The Mac was locked during this round, so no new Computer Use mouse trace was
recorded. All listed screenshots and reports were produced by the installed
Build 1437 executable through its packaged acceptance routes.
